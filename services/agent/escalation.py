"""상담원 이관(L6, GR-19, RC-12) — 근거 없음 2회 연속 또는 사용자 요청이면 이관 티켓을 만든다(PPT 7·19장, AC-40).

티켓(RDE-10)에는 PII 를 가린 최근 질문, case facts, 마지막 근거 상태를 담는다. 보관은 1년(운영: Blob, 마스킹).
로컬은 메모리 목록이다. 상담 큐 연동(RIF-A03)은 운영 단계에서 붙인다.
"""
from __future__ import annotations

import datetime as dt
import re
import uuid

from services.guard.guard import mask_pii

NO_EVIDENCE_LIMIT = 2
USER_REQUEST = re.compile(r"상담원|상담사|사람\s*(과|이랑|하고)?\s*(연결|통화)|담당자\s*연결")


def wants_human(question: str) -> bool:
    """사용자가 상담원 연결을 요청했는가."""
    return bool(USER_REQUEST.search(question or ""))


class EscalationDesk:
    """이관 티켓 발급처."""

    def __init__(self, clock=lambda: dt.datetime.now()) -> None:
        """시계를 주입한다."""
        self.tickets: list[dict] = []
        self.clock = clock

    def open(self, session, reason: str, last_error: dict | None) -> dict:
        """티켓을 만든다. 질문은 다시 가리고(이중 안전), 사실은 값 그대로 넘긴다."""
        ticket = {"ticket_id": "T-" + uuid.uuid4().hex[:8], "session_id": session.session_id, "reason": reason,
                  "created_at": self.clock().isoformat(timespec="seconds"),
                  "recent_questions": [mask_pii(t["q"])[0] for t in session.turns[-6:]],
                  "case_facts": list(session.facts.entries.values()),
                  "last_evidence": (last_error or {}).get("code", "")}
        self.tickets.append(ticket)
        return ticket


def escalated_error(ticket: dict, trace_id: str) -> dict:
    """이관 구조화 에러(SSE error code=escalated)."""
    return {"code": "escalated", "rule": "GR-19", "layer": "L6", "retryable": False, "trace_id": trace_id,
            "message": f"상담원에게 연결했습니다(접수 번호 {ticket['ticket_id']}).",
            "hint": "상담원이 대화 내용을 이어받아 안내합니다.", "ticket_id": ticket["ticket_id"]}
