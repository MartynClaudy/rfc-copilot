"""대화 기억(RC-04) — case facts(요약 금지) → 이전 대화 요약 → 최근 6턴 순서로 모델 입력을 조립한다(PPT 13·63장, AC-42).

- case facts: 답에 쓰인 식별자(지역 코드·법정동)·금액(중위·최저·최고)·건수·날짜(기준월)를 원문 값 그대로 보관한다.
  요약하지 않으므로 20턴이 지나도 100% 모델 입력에 남는다. 같은 조회 조건에 다른 값이 나오면 덮어쓰지 않고 충돌로 기록한다.
- 최근 6턴만 원문으로 넣고, 그보다 오래된 턴은 질문 목록 요약(결정적)으로 줄인다.
- 세션 저장소는 로컬 메모리다. 운영은 Redis(RDE-08, TTL)로 바꾼다.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

RECENT_TURNS = 6


@dataclass
class CaseFacts:
    """조회 조건별 사실(요약 금지)과 충돌 기록."""

    entries: dict[str, dict] = field(default_factory=dict)
    conflicts: list[dict] = field(default_factory=list)

    @staticmethod
    def _key(q: dict) -> str:
        return "|".join(str(q.get(k, "")) for k in ("lawd_cd", "umd", "kind", "ym_from", "ym_to", "area_min", "area_max"))

    def add(self, facts: dict, turn: int) -> None:
        """deal_facts 결과 1건을 기록한다. 같은 조건의 다른 값은 충돌로 남기고 처음 값을 지우지 않는다."""
        q = facts["query"]
        value = {"identifiers": {"lawd_cd": q["lawd_cd"], "umd": q.get("umd", "")},
                 "amounts": {k: facts[k] for k in ("median_won", "min_won", "max_won") if facts.get(k) is not None},
                 "counts": {"count": facts.get("count", 0), "cancelled_count": facts.get("cancelled_count", 0)},
                 "dates": {"base_month": facts.get("base_month", "")}, "turn": turn}
        key = self._key(q)
        old = self.entries.get(key)
        if old and (old["amounts"], old["counts"]) != (value["amounts"], value["counts"]):
            self.conflicts.append({"key": key, "turns": [old["turn"], turn], "before": old["amounts"],
                                   "after": value["amounts"]})
            return
        self.entries.setdefault(key, value)

    def values(self) -> list:
        """보존해야 하는 모든 값(식별자·금액·건수·날짜) — 시험·감사용."""
        out = []
        for e in self.entries.values():
            for group in ("identifiers", "amounts", "counts", "dates"):
                out += [v for v in e[group].values() if v not in ("", None)]
        return out

    def as_text(self) -> str:
        """모델 입력용 사실 블록(값 그대로, JSON)."""
        return json.dumps({"case_facts": list(self.entries.values()), "conflicts": self.conflicts}, ensure_ascii=False)


@dataclass
class Session:
    """세션 1개: 턴 기록·사실·근거 없음 연속 횟수."""

    session_id: str
    turns: list[dict] = field(default_factory=list)
    facts: CaseFacts = field(default_factory=CaseFacts)
    no_evidence_streak: int = 0


class SessionStore:
    """세션 저장소(로컬 메모리)."""

    def __init__(self) -> None:
        """빈 저장소."""
        self._s: dict[str, Session] = {}

    def get(self, session_id: str) -> Session:
        """세션을 가져오거나 만든다."""
        return self._s.setdefault(session_id, Session(session_id))

    def delete(self, session_id: str) -> bool:
        """세션·사실을 즉시 지운다(DELETE /sessions/{id})."""
        return self._s.pop(session_id, None) is not None


def build_context(session: Session, question: str) -> list[dict]:
    """모델 입력 조립: 사실 → 오래된 턴 요약 → 최근 6턴 원문 → 현재 질문."""
    msgs: list[dict] = [{"role": "system", "content": "[case facts — 요약 금지, 값 그대로]\n" + session.facts.as_text()}]
    old = session.turns[:-RECENT_TURNS] if len(session.turns) > RECENT_TURNS else []
    if old:
        msgs.append({"role": "system", "content": "[이전 대화 요약] 이전 질문: " + " / ".join(t["q"] for t in old)})
    for t in session.turns[-RECENT_TURNS:]:
        msgs += [{"role": "user", "content": t["q"]}, {"role": "assistant", "content": t["a"]}]
    msgs.append({"role": "user", "content": question})
    return msgs
