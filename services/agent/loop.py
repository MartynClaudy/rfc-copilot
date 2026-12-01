"""에이전트 루프(RC-03) — stop_reason 분기, 런타임 한도(L5), 툴 결과 = 데이터(L2), 출력 가드(L4 GR-12).

PPT 13·19·20장의 요청 1건 흐름 중 슬라이스 S1 범위를 구현한다.
- L5: 반복 8회(GR-14 loop_limit), 같은 도구·인자 3회 연속(GR-15 spinning)
- L3: 레지스트리 허용목록 밖 도구 차단(GR-07)
- L1: 모델 호출 전 입력 가드(GR-01·02·04 차단, GR-03 마스킹, GR-18 민감 표시) — services/guard
- L3: 인자 스키마(GR-08)·SQL 흔적(GR-09)
- L4: 사실을 말하는 답(kind=answer)은 deal_facts 결과나 명시적 카드 인용(cites)이 있어야 한다. 없으면 재검색 1회 후 기권(GR-11).
  숫자가 있는 답은 이번 턴에 deal_facts 를 불렀어야 하고(GR-12), verify_answer 를 통과해야 한다. 출력 PII 는 다시 가린다(GR-13)
막을 때는 구조화 에러 {code, message, retryable, hint, trace_id, rule, layer} 를 돌려준다(PPT 57장).
"""
from __future__ import annotations

import datetime as dt
import json
import uuid
from pathlib import Path
from dataclasses import dataclass, field
from typing import Callable

from services.facts import verify
from services.guard import guard
from services.rag.region import RegionIndex
from services.facts.store import DealStore

MAX_ITERS = 8      # GR-14
SPIN_LIMIT = 3     # GR-15

TOOL_SPECS = json.loads((Path(__file__).with_name("tools.schema.json")).read_text(encoding="utf-8"))["tools"]


@dataclass
class Toolbox:
    """에이전트가 쓸 수 있는 도구 모음(허용목록). 슬라이스 S1 은 deal_facts 하나."""

    store: DealStore
    today: dt.date
    retriever: object | None = None   # services.rag.retriever.Retriever — 없으면 rag_search 는 허용목록에서 빠진다
    allowed: set[str] | None = None   # 레지스트리의 에이전트 tools(GR-07). None 이면 계약된 도구 전체
    reporter: object | None = None    # 지역 비교 보고서 실행기(services.report) — 없으면 region_report 는 빠진다
    stats: object | None = None       # R-ONE 지수 저장소(services.facts.stats) — 없으면 stat_facts 는 빠진다
    lookback: object | None = None    # 마지막 거래 역산(services.facts.lookback) — 없으면 deal_lookback 은 빠진다

    def names(self) -> set[str]:
        """허용된 도구 이름 = 계약된 도구 ∩ 준비된 도구 ∩ 레지스트리 허용목록."""
        ready = {s["name"] for s in TOOL_SPECS}
        if self.retriever is None:
            ready.discard("rag_search")
        if self.reporter is None:
            ready.discard("region_report")
        if self.stats is None:
            ready.discard("stat_facts")
        if self.lookback is None:
            ready.discard("deal_lookback")
        return ready if self.allowed is None else ready & set(self.allowed)

    def call(self, name: str, args: dict) -> dict:
        """도구를 실행한다. 허용목록 검사는 루프가 먼저 한다."""
        if name == "deal_facts":
            return self.store.deal_facts(**args)
        if name == "deal_lookback" and self.lookback is not None:
            return self.lookback.deal_lookback(**args)
        if name == "stat_facts" and self.stats is not None:
            return self.stats.stat_facts(**args)
        if name == "region_report" and self.reporter is not None:
            return self.reporter.run(args["query"])
        if name == "rag_search" and self.retriever is not None:
            period = tuple(args["period"]) if args.get("period") else None
            return self.retriever.rag_search(args["query"], region=args.get("region"), period=period,
                                             type=args.get("type"))
        raise KeyError(name)


@dataclass
class TurnResult:
    """한 턴의 결과. status 는 done 또는 error."""

    status: str
    text: str = ""
    citations: list[dict] = field(default_factory=list)
    error: dict | None = None
    iterations: int = 0
    facts: dict | None = None
    facts_list: list[dict] = field(default_factory=list)   # 지역 비교 보고서처럼 deal_facts 가 여러 건일 때


def structured_error(code: str, message: str, hint: str, trace_id: str, rule: str | None = None,
                     layer: str | None = None, retryable: bool = False) -> dict:
    """구조화 에러 본문을 만든다(PPT 57·64장 계약)."""
    return {"code": code, "message": message, "retryable": retryable, "hint": hint, "trace_id": trace_id,
            "rule": rule, "layer": layer}


def run_turn(question: str, model, toolbox: Toolbox, on_event: Callable[[dict], None] | None = None,
             trace_id: str | None = None, context: list[dict] | None = None) -> TurnResult:
    """질문 1건을 처리한다. 도구 이벤트는 on_event 로 즉시 내보낸다(SSE tool_start·tool_result)."""
    emit = on_event or (lambda e: None)
    trace_id = trace_id or uuid.uuid4().hex[:16]
    facts: dict | None = None
    facts_list: list[dict] = []          # region_report 의 지역별 deal_facts(검증 통과 행만)
    stat: dict | None = None             # stat_facts 결과(지수 답의 숫자 원천 — AC-60)
    cards: dict[str, dict] = {}          # rag_search 로 받은 카드(card_id → 카드)
    researched = False                   # GR-11 재검색은 1회만

    def fail(code, message, hint, rule=None, layer=None, i=0):
        """구조화 에러로 턴을 끝낸다."""
        return TurnResult("error", error=structured_error(code, message, hint, trace_id, rule, layer), iterations=i)

    # L1 입력 가드(GR-01·02·04 차단, GR-03 마스킹, GR-18 민감 표시) — 모델 호출 전
    gate = guard.check_input(question, trace_id)
    if gate.blocked:
        return TurnResult("error", error=gate.error)
    # 기억(case facts·요약·최근 6턴, services/agent/memory.py) 뒤에 가드를 통과한 현재 질문을 붙인다
    messages: list[dict] = list(context or []) + [{"role": "user", "content": gate.text}]
    last_key, repeat = None, 0
    specs = {s["name"]: s["input_schema"] for s in TOOL_SPECS}

    def run_tool(call_id: str, name: str, args: dict) -> dict:
        """도구 1회 실행: 이벤트를 내보내고, 결과는 지시가 아닌 데이터로만 대화에 넣는다(L2 GR-05)."""
        nonlocal facts, stat
        emit({"event": "tool_start", "tool": name, "call_id": call_id, "input": args})
        result = toolbox.call(name, args)
        if name == "deal_facts":
            facts = result
            summary = f"{result['count']}건 조회"
        elif name == "deal_lookback":
            if result.get("found"):
                facts = result["facts"]          # 답의 숫자 원천 = 찾은 달의 deal_facts(AC-66)
                summary = f"{result['months_searched']}개월 거슬러 조회 · 마지막 거래 {facts['base_month']}"
            else:
                summary = f"{result['months_searched']}개월 거슬러 조회 · 거래 없음"
        elif name == "stat_facts":
            stat = result
            summary = "지수 데이터 없음" if result.get("no_data") else f"지수 {len(result['values'])}개월 조회"
        elif name == "region_report":
            facts_list.extend(r["facts"] for r in result.get("rows", []) if r.get("facts"))
            summary = f"지역 {len(result.get('rows', []))}곳 분석"
        else:
            cards.update({c["card_id"]: c for c in result["cards"]})
            summary = f"근거 카드 {len(result['cards'])}건"
        emit({"event": "tool_result", "call_id": call_id, "status": "ok", "summary": summary, "partial": False})
        messages.append({"role": "tool", "name": name, "call_id": call_id, "content": result})
        return result

    for i in range(1, MAX_ITERS + 1):
        allowed_specs = [s for s in TOOL_SPECS if s["name"] in toolbox.names()]   # 모델에는 쓸 수 있는 도구만 보인다
        reply = model.complete(messages, allowed_specs, sensitivity=gate.sensitivity)
        if reply.stop_reason == "tool_use":
            for call in reply.tool_calls:
                if call.name not in toolbox.names():
                    return fail("guardrail_blocked", f"허용되지 않은 도구입니다: {call.name}",
                                "허용된 도구만 쓸 수 있습니다", "GR-07", "L3", i)
                block = guard.check_tool_args(call.name, call.args, specs.get(call.name))   # L3 GR-08·09
                if block:
                    return TurnResult("error", error=block.as_error(trace_id), iterations=i)
                key = (call.name, json.dumps(call.args, sort_keys=True, ensure_ascii=False))
                repeat = repeat + 1 if key == last_key else 1
                last_key = key
                if repeat >= SPIN_LIMIT:
                    return fail("spinning", "같은 도구를 같은 인자로 반복 호출해 멈췄습니다",
                                "질문 조건을 바꿔 다시 물어봐 주세요", "GR-15", "L5", i)
                run_tool(call.id, call.name, call.args)
            continue
        text, _ = guard.mask_pii(reply.text or "")          # L4 GR-13 출력 PII 재검사
        cited = [cid for cid in getattr(reply, "cites", []) if cid in cards]
        # 지수형 숫자(소수·%)는 stat_facts 결과와만 대조한다(AC-60) — 없거나 다르면 GR-12
        if verify.has_index_numbers(text):
            if stat is None or stat.get("no_data"):
                return fail("guardrail_blocked", "지수 조회 없이 지수 숫자가 든 답을 만들어 차단했습니다",
                            "지수는 stat_facts 조회 결과로만 답해야 합니다", "GR-12", "L4", i)
            check = verify.verify_stat_answer(text, stat)
            if not check.ok:
                return fail("guardrail_blocked", "지수 숫자·출처가 조회 결과와 맞지 않아 차단했습니다: "
                            + "; ".join(check.mismatches + check.missing),
                            "stat_facts 조회 결과의 값만 그대로 인용해야 합니다", "GR-12", "L4", i)
        # 판정 순서: 숫자가 있으면 더 구체적인 GR-12 가 먼저, 숫자가 없는 사실 답은 GR-11
        if verify.has_numbers(text) and facts_list and facts is None:
            check = verify.verify_answer_many(text, facts_list)
            if not check.ok:
                return fail("guardrail_blocked", "보고서 숫자·출처가 지역별 조회 결과와 맞지 않아 차단했습니다: "
                            + "; ".join(check.mismatches + check.missing),
                            "지역별 조회 결과의 값만 그대로 인용해야 합니다", "GR-12", "L4", i)
        elif verify.has_numbers(text):
            if facts is None:
                return fail("guardrail_blocked", "근거 조회 없이 숫자가 든 답을 만들어 차단했습니다",
                            "숫자는 deal_facts 조회 결과로만 답해야 합니다", "GR-12", "L4", i)
            check = verify.verify_answer(text, facts)
            if not check.ok:
                return fail("guardrail_blocked", "답변 숫자·출처가 조회 결과와 맞지 않아 차단했습니다: "
                            + "; ".join(check.mismatches + check.missing),
                            "조회 결과의 값만 그대로 인용해야 합니다", "GR-12", "L4", i)
        elif (getattr(reply, "kind", "answer") == "answer" and facts is None and not facts_list and not cited
              and stat is None):
            # L4 GR-11: 사실을 말하는 답인데 인용이 없다 → 재검색 1회 → 그래도 없으면 기권
            if not researched and "rag_search" in toolbox.names():
                researched = True
                run_tool("research-1", "rag_search", {"query": gate.text})
                continue
            return fail("no_evidence", "근거를 찾지 못해 답하지 않았습니다",
                        "질문을 더 구체적으로(지역·기간·면적) 바꾸거나 상담원 연결을 요청해 주세요", "GR-11", "L4", i)
        citations = []
        if facts is not None:
            citations.append({"source": facts["source"], "base_month": facts["base_month"],
                              "fetched_at": toolbox.today.isoformat(), "kind": "official",
                              "batch_ids": facts.get("batch_ids", []),
                              "ref": "deal_facts:" + json.dumps(facts["query"], sort_keys=True, ensure_ascii=False)})
        if stat is not None and not stat.get("no_data"):
            citations.append({"source": stat["source"], "base_month": stat["base_month"],
                              "fetched_at": toolbox.today.isoformat(), "kind": "official",
                              "batch_ids": stat.get("batch_ids", []),
                              "ref": "stat_facts:" + json.dumps(stat["query"], sort_keys=True, ensure_ascii=False)})
        for f in facts_list:
            q = f["query"]
            citations.append({"source": f["source"], "base_month": f["base_month"],
                              "fetched_at": toolbox.today.isoformat(), "kind": "official",
                              "region": f"{RegionIndex.load().label(q['lawd_cd'])} {q.get('umd', '')}".strip(),
                              "batch_ids": f.get("batch_ids", []),
                              "ref": "deal_facts:" + json.dumps(f["query"], sort_keys=True, ensure_ascii=False)})
        for cid in cited:
            c = cards[cid]
            citations.append({"source": c["source"], "base_month": c["base_month"], "fetched_at": c["fetched_at"],
                              "kind": "card", "ref": cid, "license": c.get("license", ""),
                              "title": c.get("title", ""), "published": c.get("published", ""), "url": c.get("url", "")})
        return TurnResult("done", text=text, citations=citations, iterations=i, facts=facts, facts_list=facts_list)
    return fail("loop_limit", f"반복 한도 {MAX_ITERS}회에 도달해 멈췄습니다", "질문을 나눠 다시 물어봐 주세요",
                "GR-14", "L5", MAX_ITERS)
