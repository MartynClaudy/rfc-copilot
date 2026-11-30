"""에이전트 루프(RC-03) — stop_reason 분기, 런타임 한도(L5), 툴 결과 = 데이터(L2), 출력 가드(L4 GR-12).

PPT 13·19·20장의 요청 1건 흐름 중 슬라이스 S1 범위를 구현한다.
- L5: 반복 8회(GR-14 loop_limit), 같은 도구·인자 3회 연속(GR-15 spinning)
- L3: 레지스트리 허용목록 밖 도구 차단(GR-07)
- L4: 숫자가 있는 답은 이번 턴에 deal_facts 를 불렀어야 하고(GR-12), verify_answer 를 통과해야 한다
막을 때는 구조화 에러 {code, message, retryable, hint, trace_id, rule, layer} 를 돌려준다(PPT 57장).
"""
from __future__ import annotations

import datetime as dt
import json
import uuid
from dataclasses import dataclass, field
from typing import Callable

from services.facts import verify
from services.facts.store import DealStore

MAX_ITERS = 8      # GR-14
SPIN_LIMIT = 3     # GR-15

TOOL_SPECS = [{
    "name": "deal_facts",
    "description": "실거래 정형 저장소에서 건수·중위·최저·최고·해제 건수를 SQL 로 계산한다(답변 숫자의 유일한 원천).",
    "input_schema": {"type": "object", "required": ["lawd_cd", "ym_from", "ym_to", "kind"],
                     "properties": {"lawd_cd": {"type": "string"}, "umd": {"type": "string"},
                                    "ym_from": {"type": "string"}, "ym_to": {"type": "string"},
                                    "kind": {"enum": ["trade", "rent"]},
                                    "area_min": {"type": "number"}, "area_max": {"type": "number"}}},
}, {
    "name": "rag_search",
    "description": "BM25·벡터 하이브리드 검색으로 근거 카드 최대 8건(출처·기준월·카드 ID)을 찾는다. 카드의 숫자는 답변에 쓰지 않는다.",
    "input_schema": {"type": "object", "required": ["query"],
                     "properties": {"query": {"type": "string"}, "region": {"type": "string"},
                                    "period": {"type": "array", "items": {"type": "string"}},
                                    "type": {"type": "string"}}},
}]


@dataclass
class Toolbox:
    """에이전트가 쓸 수 있는 도구 모음(허용목록). 슬라이스 S1 은 deal_facts 하나."""

    store: DealStore
    today: dt.date
    retriever: object | None = None   # services.rag.retriever.Retriever — 없으면 rag_search 는 허용목록에서 빠진다

    def names(self) -> set[str]:
        """허용된 도구 이름(검색기가 없으면 deal_facts 만)."""
        return {spec["name"] for spec in TOOL_SPECS if spec["name"] != "rag_search" or self.retriever is not None}

    def call(self, name: str, args: dict) -> dict:
        """도구를 실행한다. 허용목록 검사는 루프가 먼저 한다."""
        if name == "deal_facts":
            return self.store.deal_facts(**args)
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


def structured_error(code: str, message: str, hint: str, trace_id: str, rule: str | None = None,
                     layer: str | None = None, retryable: bool = False) -> dict:
    """구조화 에러 본문을 만든다(PPT 57·64장 계약)."""
    return {"code": code, "message": message, "retryable": retryable, "hint": hint, "trace_id": trace_id,
            "rule": rule, "layer": layer}


def run_turn(question: str, model, toolbox: Toolbox, on_event: Callable[[dict], None] | None = None,
             trace_id: str | None = None) -> TurnResult:
    """질문 1건을 처리한다. 도구 이벤트는 on_event 로 즉시 내보낸다(SSE tool_start·tool_result)."""
    emit = on_event or (lambda e: None)
    trace_id = trace_id or uuid.uuid4().hex[:16]
    messages: list[dict] = [{"role": "user", "content": question}]
    last_key, repeat = None, 0
    facts: dict | None = None

    def fail(code, message, hint, rule=None, layer=None, i=0):
        """구조화 에러로 턴을 끝낸다."""
        return TurnResult("error", error=structured_error(code, message, hint, trace_id, rule, layer), iterations=i)

    for i in range(1, MAX_ITERS + 1):
        reply = model.complete(messages, TOOL_SPECS)
        if reply.stop_reason == "tool_use":
            for call in reply.tool_calls:
                if call.name not in toolbox.names():
                    return fail("guardrail_blocked", f"허용되지 않은 도구입니다: {call.name}",
                                "허용된 도구(deal_facts)만 쓸 수 있습니다", "GR-07", "L3", i)
                key = (call.name, json.dumps(call.args, sort_keys=True, ensure_ascii=False))
                repeat = repeat + 1 if key == last_key else 1
                last_key = key
                if repeat >= SPIN_LIMIT:
                    return fail("spinning", "같은 도구를 같은 인자로 반복 호출해 멈췄습니다",
                                "질문 조건을 바꿔 다시 물어봐 주세요", "GR-15", "L5", i)
                emit({"event": "tool_start", "tool": call.name, "call_id": call.id, "input": call.args})
                result = toolbox.call(call.name, call.args)
                facts = result
                emit({"event": "tool_result", "call_id": call.id, "status": "ok",
                      "summary": f"{result['count']}건 조회", "partial": False})
                # 툴 결과는 지시가 아니라 데이터로만 넣는다(L2 GR-05)
                messages.append({"role": "tool", "name": call.name, "call_id": call.id, "content": result})
            continue
        text = reply.text or ""
        if verify.has_numbers(text):
            if facts is None:
                return fail("guardrail_blocked", "근거 조회 없이 숫자가 든 답을 만들어 차단했습니다",
                            "숫자는 deal_facts 조회 결과로만 답해야 합니다", "GR-12", "L4", i)
            check = verify.verify_answer(text, facts)
            if not check.ok:
                return fail("guardrail_blocked", "답변 숫자·출처가 조회 결과와 맞지 않아 차단했습니다: "
                            + "; ".join(check.mismatches + check.missing),
                            "조회 결과의 값만 그대로 인용해야 합니다", "GR-12", "L4", i)
        citations = []
        if facts is not None:
            citations.append({"source": facts["source"], "base_month": facts["base_month"],
                              "fetched_at": toolbox.today.isoformat(), "kind": "official",
                              "batch_ids": facts.get("batch_ids", []),
                              "ref": "deal_facts:" + json.dumps(facts["query"], sort_keys=True, ensure_ascii=False)})
        return TurnResult("done", text=text, citations=citations, iterations=i, facts=facts)
    return fail("loop_limit", f"반복 한도 {MAX_ITERS}회에 도달해 멈췄습니다", "질문을 나눠 다시 물어봐 주세요",
                "GR-14", "L5", MAX_ITERS)
