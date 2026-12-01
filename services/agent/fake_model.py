"""결정적 모델 — 시험·로컬 시연용(CLAUDE.md: 시험은 FakeModel). 실제 LLM 은 같은 인터페이스로 바꿔 끼운다.

인터페이스: complete(messages, tools) -> ModelReply(stop_reason="tool_use"|"end_turn", text, tool_calls)
- FakeModel: 시세 질문이면 1턴째 deal_facts 를 요청하고, 도구 결과가 오면 그 결과로만 답을 만든다.
- ScriptedModel: 미리 정한 응답을 순서대로 돌려준다(루프 한도·가드 시험용).
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

import re

from services.agent.decompose import AmbiguousDong, PriceQuery, StatQuery, decompose, decompose_many, decompose_stat, recent_window
from services.common.units import format_won
from services.facts.policy import (INDEX_DISABLED_TEXT, RECENCY_NOTICE, compose_index_answer, compose_lookback_answer,
                                   compose_price_answer)
from services.facts.verify import has_numbers
from services.rag.tokenizer import tokens, words

# 정책 Q&A 로 보내는 질문 신호(정책브리핑 보도자료 근거). 일반 낱말 '전세'만으로는 정책 질문으로 보지 않는다.
POLICY_WORDS = re.compile(r"전세\s*사기|보증금\s*반환|대출|DSR|LTV|청약|취득세|양도세|보유세|종부세|임대차|확정일자|"
                          r"전입신고|등기부|규제|정책|제도|지원\s*대상|보증보험", re.IGNORECASE)
# 관련성 판단에서 빼는 낱말(질문 형식어) — 우연히 겹쳐 무관한 카드를 근거로 삼지 않게(연동 보고서 F-5 대응)
STOP_WORDS = {"뭘", "뭐", "뭐야", "알려줘", "확인", "확인해야", "해야", "해", "하려면", "어떻게", "언제까지야", "언제까지",
              "있어", "있나", "관련", "대해", "궁금해", "무엇", "어떤", "요즘"}

UNSUPPORTED_TEXT = ("지금은 아파트 실거래가(시세) 질문만 답할 수 있습니다. "
                    "예: '개포동 30평대 요즘 매매가 알려줘'")


@dataclass
class ToolCall:
    """모델이 요청한 도구 호출 1건."""

    id: str
    name: str
    args: dict


@dataclass
class ModelReply:
    """모델 응답 1턴. stop_reason 으로 루프 분기를 정한다."""

    stop_reason: str
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    kind: str = "answer"          # answer(사실을 말하는 답) · clarify(되묻기) · notice(안내) — GR-11 은 answer 에만 적용
    cites: list[str] = field(default_factory=list)   # 답이 인용한 rag_search 카드 ID(GR-11 인용 존재)


class FakeModel:
    """질의 분해 + 응답 정책으로 답하는 결정적 모델. 숫자는 도구 결과(deal_facts)에서만 가져온다."""

    name = "fake-model"

    def __init__(self, today: dt.date, dong_index=None) -> None:
        """기준일과 법정동 색인을 주입받는다. 색인은 사전 또는 사전을 돌려주는 함수(저장소가 나중에 채워지는 실데이터 모드 —
        시작 시 빈 색인으로 굳지 않게 질문마다 다시 읽는다)."""
        self.today = today
        self._dong_index = dong_index or {}

    @property
    def dong_index(self) -> dict[str, list[str]]:
        """현재 법정동 색인(함수면 호출해 최신 저장소 기준으로)."""
        return self._dong_index() if callable(self._dong_index) else self._dong_index

    def complete(self, messages: list[dict], tools: list[dict] | None = None,
                 sensitivity: str = "normal") -> ModelReply:
        """마지막 메시지가 도구 결과면 답을 쓰고, 사용자 질문이면 deal_facts 를 요청한다."""
        question = next(m["content"] for m in reversed(messages) if m["role"] == "user")   # 현재 질문 = 마지막 사용자 메시지
        if "비교" in question:
            parts = decompose_many(question, self.today, self.dong_index)
            if sum(isinstance(p, PriceQuery) for p in parts) >= 2 or any(isinstance(p, AmbiguousDong) for p in parts):
                return self._compare(question, messages, parts)
        sq = decompose_stat(question, self.today)
        if sq is not None:                    # 지수·추세 질문(AC-59) — 시세(deal_facts)와 다른 도구
            return self._stat(sq, messages)
        q = decompose(question, self.today, self.dong_index)
        if isinstance(q, AmbiguousDong) and q.level == "sgg":   # 동명 시군구: 시도를 되묻는다(AC-67) — 숫자 0개
            return ModelReply("end_turn", kind="clarify", text=(
                f"'{q.name}'은(는) {', '.join(q.district_labels)}에 모두 있습니다. "
                f"어느 지역인지 시도 이름을 함께 적어 주세요. 예: '{q.district_labels[0]} 요즘 매매가 알려줘'"))
        if isinstance(q, AmbiguousDong):     # 동명이동: 추측하지 않고 되묻는다(AC-51) — 숫자 0개
            return ModelReply("end_turn", kind="clarify", text=(
                f"'{q.name}'은(는) {', '.join(q.district_labels)}에 모두 있습니다. "
                f"어느 구인지 구 이름을 함께 적어 주세요. 예: '{q.district_labels[0].split(' ', 1)[-1]} {q.name} 요즘 매매가 알려줘'"))
        last = messages[-1]
        if last["role"] == "tool" and isinstance(q, PriceQuery) and last.get("name") == "deal_lookback":
            window = (f"{int(q.ym_from[:4])}년 {int(q.ym_from[4:])}월~{int(q.ym_to[:4])}년 {int(q.ym_to[4:])}월")
            return ModelReply("end_turn", text=compose_lookback_answer(
                last["content"], q.region_label, q.area_label, q.kind_label, window, self.today))
        if (last["role"] == "tool" and isinstance(q, PriceQuery) and last.get("name") == "deal_facts"
                and not last["content"].get("count") and any(t.get("name") == "deal_lookback" for t in tools or [])):
            # AC-64: 최근 창이 0건이면 같은 조건으로 직전 달부터 거슬러 마지막 거래를 찾는다(결정 X13)
            return ModelReply("tool_use", tool_calls=[ToolCall("call-lookback", "deal_lookback", {
                "lawd_cd": q.lawd_cd, "umd": q.umd, "kind": q.kind, "area_min": q.area_min, "area_max": q.area_max,
                "before_ym": q.ym_from})])
        if last["role"] == "tool" and isinstance(q, PriceQuery):
            text = compose_price_answer(last["content"], region_label=q.region_label, area_label=q.area_label,
                                        kind_label=q.kind_label, fetched=self.today)
            return ModelReply("end_turn", text=text)
        if q is None and POLICY_WORDS.search(question):
            return self._policy(question, messages)
        if q is None:
            return ModelReply("end_turn", text=UNSUPPORTED_TEXT, kind="notice")
        return ModelReply("tool_use", tool_calls=[ToolCall("call-1", "deal_facts", q.args())])


    def _stat(self, sq: StatQuery, messages: list[dict]) -> ModelReply:
        """지수 질의: stat_facts 를 부르고 답한다. 소스가 꺼져 있으면 실거래(deal_facts)로만 답한다(AC-63)."""
        last = messages[-1]
        if last["role"] == "tool" and last.get("name") == "deal_facts":
            text = compose_price_answer(last["content"], region_label=sq.region_label, area_label="전체 면적",
                                        kind_label="매매", fetched=self.today)
            return ModelReply("end_turn", text=INDEX_DISABLED_TEXT + "\n" + text)
        if last["role"] == "tool" and last.get("name") == "stat_facts":
            stat = last["content"]
            if stat.get("no_data") and stat.get("reason") == "source_disabled":
                if len(sq.region_code) != 5:     # 시도·전국은 실거래 도구 인자(시군구 코드)가 없다 — 숫자 없이 안내
                    return ModelReply("end_turn", kind="notice", text=(
                        "지수 데이터를 지금 쓸 수 없습니다. 구 이름과 동 이름을 넣어 시세를 물어봐 주세요. 예: '강남구 개포동 요즘 매매가'"))
                ym_from, ym_to = recent_window(self.today)
                return ModelReply("tool_use", tool_calls=[ToolCall("call-deal", "deal_facts", {
                    "lawd_cd": sq.region_code, "umd": "", "ym_from": ym_from, "ym_to": ym_to, "kind": "trade",
                    "area_min": 0, "area_max": 10000})])
            return ModelReply("end_turn", text=compose_index_answer(stat, sq.region_label, fetched=self.today))
        return ModelReply("tool_use", tool_calls=[ToolCall("call-stat", "stat_facts", sq.args())])

    def _compare(self, question: str, messages: list[dict], parts: list) -> ModelReply:
        """지역 비교: 보고서 도구(region_report)를 부르고, 검증 통과 지역만 수치를 쓴다(미지지는 숫자 없이 표시)."""
        amb = [p for p in parts if isinstance(p, AmbiguousDong)]
        if amb:
            a = amb[0]
            return ModelReply("end_turn", kind="clarify", text=(
                f"'{a.name}'은(는) {', '.join(a.district_labels)}에 모두 있습니다. 비교할 지역마다 구 이름을 함께 적어 주세요."))
        last = messages[-1]
        if last["role"] != "tool" or last.get("name") != "region_report":
            return ModelReply("tool_use", tool_calls=[ToolCall("call-report", "region_report", {"query": question})])
        rep = last["content"]
        lines = [f"{rep.get('area_label', '')} {rep.get('kind_label', '')} 지역 비교({rep.get('base_month', '')}):"]
        for row in rep.get("rows", []):
            m = row.get("metrics", {})
            if row.get("supported"):
                lines.append(f"- {row['region']}: {m['count']}건, 중위 {format_won(m['median_won'])}"
                             f"(최저 {format_won(m['min_won'])}, 최고 {format_won(m['max_won'])})")
            else:
                lines.append(f"- {row['region']}: {row.get('reason', '확인 불가')} — 미지지")
        lines.append(f"출처: 국토교통부 실거래가 공개자료(공공데이터포털), 기준월 {rep.get('base_month', '')}, "
                     f"조회일 {self.today.isoformat()}")
        lines.append(RECENCY_NOTICE)
        return ModelReply("end_turn", text="\n".join(lines))

    def _policy(self, question: str, messages: list[dict]) -> ModelReply:
        """정책 Q&A: rag_search(보도자료)로 카드를 찾고, 질문과 겹치는 숫자 없는 문장만 골라 카드 ID 로 인용한다."""
        last = messages[-1]
        if last["role"] != "tool" or last.get("name") != "rag_search":
            return ModelReply("tool_use", tool_calls=[ToolCall("call-policy", "rag_search",
                                                               {"query": question, "type": "press"})])
        q_terms = {t for w in words(question) if w not in STOP_WORDS for t in tokens(w)}
        # 질문의 정책 핵심어(청약·DSR·전세사기 …)는 카드에 **모두** 있어야 근거로 인정한다.
        # 낱말 조각 겹침만으로는 '계산해줘'↔'DSR 계산' 같은 우연 일치가 통과한다(SC-14 판독에서 발견, F-5 와 같은 유형).
        key_terms = {re.sub(r"\s+", "", m.group(0)).lower() for m in POLICY_WORDS.finditer(question)}
        picked, cites = [], []
        for card in last["content"].get("cards", []):
            chunk = card.get("chunk") or card["text"]
            flat = re.sub(r"\s+", "", f"{card.get('title', '')}{chunk}").lower()
            if not all(k in flat for k in key_terms):
                continue
            all_sents = [s for s in re.split(r"(?<=[.!?])\s+", chunk) if s]
            if not any(q_terms & set(tokens(s)) for s in all_sents):    # 관련성 판정은 카드 단위(질문 낱말 겹침)
                continue
            sents = [s for s in all_sents if not has_numbers(s)]       # 관련 카드의 숫자 없는 문장을 원문 순서대로
            if not sents:
                continue
            if not cites:
                head = card
            cites.append(card["card_id"])
            picked += [s for s in sents if s not in picked]
            if len(picked) >= 3:
                break
        if not picked:      # 질문과 겹치는 근거 문장이 없다 → 인용 없는 답 → 루프가 재검색 1회 후 기권(GR-11)
            return ModelReply("end_turn", text="관련 근거를 찾지 못했습니다.")
        bullets = "\n".join(f"- {s}" for s in picked[:3])
        text = (f"정책브리핑 보도자료 「{head.get('title', '')}」({head.get('published', '')})에 따르면 다음을 확인하세요.\n"
                f"{bullets}\n세부 기준과 금액은 원문({head.get('url', '')})에서 확인해 주세요.")
        return ModelReply("end_turn", text=text, cites=cites)


class ScriptedModel:
    """정해 둔 응답을 차례로 돌려주는 시험용 모델."""

    name = "scripted-model"

    def __init__(self, replies: list[ModelReply]) -> None:
        """돌려줄 응답 목록."""
        self.replies = list(replies)

    def complete(self, messages: list[dict], tools: list[dict] | None = None,
                 sensitivity: str = "normal") -> ModelReply:
        """다음 응답을 꺼낸다. 다 쓰면 빈 안내(notice)."""
        return self.replies.pop(0) if self.replies else ModelReply("end_turn", kind="notice")
