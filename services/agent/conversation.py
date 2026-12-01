"""대화(세션) 계층 — 기억 조립 → 루프 실행 → 사실 기록 → 이관 판정을 한 곳에서 한다(RC-02~RC-04·RC-12).

chat-api 는 이 계층만 부른다. 이관 규칙(GR-19): 근거 없음(no_evidence) 2회 연속 또는 사용자의 상담원 요청.
"""
from __future__ import annotations

import datetime as dt
import uuid

from services.agent import loop
from services.agent.escalation import NO_EVIDENCE_LIMIT, EscalationDesk, escalated_error, wants_human
from services.agent.fake_model import FakeModel
from services.agent.memory import SessionStore, build_context
from services.guard.guard import mask_pii
from services.registry import registry


class Conversation:
    """세션별 대화 처리기. 모델·검색기는 주입할 수 있다(기본: 결정적 FakeModel)."""

    def __init__(self, store, today: dt.date, retriever=None, model=None, reporter=None, stats=None,
                 lookback=None) -> None:
        """저장소·기준일·검색기·모델·지수 저장소(stats)·마지막 거래 역산(lookback) — 없으면 그 도구를 쓰지 않는다."""
        self.store, self.today = store, today
        self.toolbox = loop.Toolbox(store=store, today=today, retriever=retriever, reporter=reporter, stats=stats,
                                    lookback=lookback,
                                    allowed=registry.allowed_tools("AGT-01"))   # GR-07: 레지스트리 허용목록
        self.model = model or FakeModel(today=today, dong_index=store.dong_index)   # 함수로 — 실데이터 모드에서 수집 뒤 법정동도 보이게
        self.sessions = SessionStore()
        self.desk = EscalationDesk()

    def ask(self, session_id: str, question: str, on_event=None) -> loop.TurnResult:
        """질문 1건. 결과는 세션에 남기고, 이관 조건이면 escalated 오류로 바꾼다."""
        session = self.sessions.get(session_id)
        trace_id = uuid.uuid4().hex[:16]
        if wants_human(question):
            ticket = self.desk.open(session, "user_request", None)
            session.no_evidence_streak = 0
            self._remember(session, question, "(상담원 연결)")
            return loop.TurnResult("error", error=escalated_error(ticket, trace_id))
        context = build_context(session, question)[:-1]          # 마지막(현재 질문)은 루프가 가드 후 넣는다
        result = loop.run_turn(question, self.model, self.toolbox, on_event=on_event, trace_id=trace_id,
                               context=context)
        if result.status == "error" and result.error.get("code") == "no_evidence":
            session.no_evidence_streak += 1
            if session.no_evidence_streak >= NO_EVIDENCE_LIMIT:
                ticket = self.desk.open(session, "no_evidence_x2", result.error)
                session.no_evidence_streak = 0
                self._remember(session, question, "(근거 없음 — 상담원 이관)")
                return loop.TurnResult("error", error=escalated_error(ticket, trace_id), iterations=result.iterations)
        elif result.status == "done":
            session.no_evidence_streak = 0
        for f in result.facts_list or ([result.facts] if result.facts else []):
            session.facts.add(f, turn=len(session.turns) + 1)
        self._remember(session, question, result.text if result.status == "done" else f"({result.error['code']})")
        return result

    @staticmethod
    def _remember(session, question: str, answer: str) -> None:
        """턴 기록(질문은 PII 를 가려 저장)."""
        session.turns.append({"q": mask_pii(question)[0], "a": answer})
