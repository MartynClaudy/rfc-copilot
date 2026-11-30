"""결정적 모델 — 시험·로컬 시연용(CLAUDE.md: 시험은 FakeModel). 실제 LLM 은 같은 인터페이스로 바꿔 끼운다.

인터페이스: complete(messages, tools) -> ModelReply(stop_reason="tool_use"|"end_turn", text, tool_calls)
- FakeModel: 시세 질문이면 1턴째 deal_facts 를 요청하고, 도구 결과가 오면 그 결과로만 답을 만든다.
- ScriptedModel: 미리 정한 응답을 순서대로 돌려준다(루프 한도·가드 시험용).
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from services.agent.decompose import AmbiguousDong, PriceQuery, decompose
from services.facts.policy import compose_price_answer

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

    def __init__(self, today: dt.date, dong_index: dict[str, list[str]] | None = None) -> None:
        """기준일과 법정동 색인(저장소의 실제 법정동 → 시군구 코드)을 주입받는다."""
        self.today = today
        self.dong_index = dong_index or {}

    def complete(self, messages: list[dict], tools: list[dict] | None = None,
                 sensitivity: str = "normal") -> ModelReply:
        """마지막 메시지가 도구 결과면 답을 쓰고, 사용자 질문이면 deal_facts 를 요청한다."""
        question = next(m["content"] for m in messages if m["role"] == "user")
        q = decompose(question, self.today, self.dong_index)
        if isinstance(q, AmbiguousDong):     # 동명이동: 추측하지 않고 되묻는다(AC-51) — 숫자 0개
            return ModelReply("end_turn", kind="clarify", text=(
                f"'{q.name}'은(는) {', '.join(q.district_labels)}에 모두 있습니다. "
                f"어느 구인지 구 이름을 함께 적어 주세요. 예: '{q.district_labels[0].split(' ', 1)[-1]} {q.name} 요즘 매매가 알려줘'"))
        last = messages[-1]
        if last["role"] == "tool" and isinstance(q, PriceQuery):
            text = compose_price_answer(last["content"], region_label=q.region_label, area_label=q.area_label,
                                        kind_label=q.kind_label, fetched=self.today)
            return ModelReply("end_turn", text=text)
        if q is None:
            return ModelReply("end_turn", text=UNSUPPORTED_TEXT, kind="notice")
        return ModelReply("tool_use", tool_calls=[ToolCall("call-1", "deal_facts", q.args())])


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
