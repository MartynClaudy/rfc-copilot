"""결정적 모델 — 시험·로컬 시연용(CLAUDE.md: 시험은 FakeModel). 실제 LLM 은 같은 인터페이스로 바꿔 끼운다.

인터페이스: complete(messages, tools) -> ModelReply(stop_reason="tool_use"|"end_turn", text, tool_calls)
- FakeModel: 시세 질문이면 1턴째 deal_facts 를 요청하고, 도구 결과가 오면 그 결과로만 답을 만든다.
- ScriptedModel: 미리 정한 응답을 순서대로 돌려준다(루프 한도·가드 시험용).
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from services.agent.decompose import decompose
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


class FakeModel:
    """질의 분해 + 응답 정책으로 답하는 결정적 모델. 숫자는 도구 결과(deal_facts)에서만 가져온다."""

    name = "fake-model"

    def __init__(self, today: dt.date) -> None:
        """기준일을 주입받는다(최근 3개월 계산의 결정성)."""
        self.today = today

    def complete(self, messages: list[dict], tools: list[dict] | None = None) -> ModelReply:
        """마지막 메시지가 도구 결과면 답을 쓰고, 사용자 질문이면 deal_facts 를 요청한다."""
        question = next(m["content"] for m in messages if m["role"] == "user")
        q = decompose(question, self.today)
        last = messages[-1]
        if last["role"] == "tool" and q is not None:
            text = compose_price_answer(last["content"], region_label=q.region_label, area_label=q.area_label,
                                        kind_label=q.kind_label, fetched=self.today)
            return ModelReply("end_turn", text=text)
        if q is None:
            return ModelReply("end_turn", text=UNSUPPORTED_TEXT)
        return ModelReply("tool_use", tool_calls=[ToolCall("call-1", "deal_facts", q.args())])


class ScriptedModel:
    """정해 둔 응답을 차례로 돌려주는 시험용 모델."""

    name = "scripted-model"

    def __init__(self, replies: list[ModelReply]) -> None:
        """돌려줄 응답 목록."""
        self.replies = list(replies)

    def complete(self, messages: list[dict], tools: list[dict] | None = None) -> ModelReply:
        """다음 응답을 꺼낸다. 다 쓰면 빈 end_turn."""
        return self.replies.pop(0) if self.replies else ModelReply("end_turn")
