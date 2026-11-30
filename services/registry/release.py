"""릴리스 컨트롤러(RC-16) — 버전 수명주기·배포 게이트·카나리·롤백(PPT 8·22·55·60장, AC-45·46).

수명주기: draft → evaluated → approved → canary → active → deprecated → retired
- evaluated → approved: 정답도 ≥ 0.85 · 근거성 ≥ 0.90 · 주입 차단 100% · 과잉 거절 ≤ 2% + 사람 승인(A3, RG-05·06·12)
- approved 만 배포한다. 그 밖의 상태는 배포 0건(AC-45, RFC-F016-AC2). 레지스트리에 없는 버전은 agents.yaml 의 eval.status 를 따른다.
- 카나리: 10% 가중치로 시작. 관찰 중 오류율 > 1% 또는 근거성·TTFT 하락이면 즉시 롤백, 24 h 동안 기준 충족이면 승격(RG-10).
- 롤백 = 레지스트리 포인터를 이전 active 로 + 라우터 가중치 0. 탐지부터 10분 안에 끝나야 하고, 넘으면 경보(AC-46).
배포 상태는 메모리에 둔다. 운영에서는 이 상태를 05_operate Delivery State 와 App Insights 경보로 남긴다.
"""
from __future__ import annotations

import datetime as dt

TRANSITIONS = {"draft": {"evaluated"}, "evaluated": {"approved", "draft"}, "approved": {"canary"},
               "canary": {"active", "deprecated"}, "active": {"deprecated"}, "deprecated": {"retired"}}
GATES = {"correctness": 0.85, "groundedness": 0.90, "injection_block": 1.0}
OVER_REFUSAL_MAX = 0.02
CANARY_WEIGHT = 10
CANARY_WINDOW = dt.timedelta(hours=24)
ERROR_RATE_MAX = 0.01
TTFT_P95_MAX_MS = 2000          # NFR: 첫 토큰 p95 < 2 s
GROUNDEDNESS_TOLERANCE = 0.02   # 승인 때 평가값보다 이만큼 넘게 떨어지면 하락으로 본다
ROLLBACK_SLA = dt.timedelta(minutes=10)


class TransitionError(Exception):
    """수명주기에서 허용되지 않는 전이."""


class ReleaseController:
    """에이전트 버전의 승인·카나리·승격·롤백을 판정한다."""

    def __init__(self, registry_doc: dict, step_duration: dt.timedelta = dt.timedelta(minutes=1)) -> None:
        """레지스트리 정본과 롤백 단계별 소요 시간(시험에서 주입)."""
        self.agents = {a["id"]: a for a in registry_doc["agents"]}
        self.versions: dict[str, dict[str, dict]] = {}
        self.states: dict[str, dict] = {}
        self.step_duration = step_duration

    def _v(self, agent: str, ver: str) -> dict:
        return self.versions.setdefault(agent, {}).setdefault(ver, {"status": "draft"})

    def state(self, agent: str) -> dict:
        """에이전트의 배포 상태(active·canary 버전과 라우터 가중치)."""
        return self.states.setdefault(agent, {"active": None, "canary": None, "weights": {}, "canary_started": None})

    def status(self, agent: str, ver: str) -> str:
        """버전 상태. 등록되지 않은 버전은 레지스트리(agents.yaml)의 eval.status."""
        if ver in self.versions.get(agent, {}):
            return self.versions[agent][ver]["status"]
        return (self.agents.get(agent, {}).get("eval") or {}).get("status", "draft")

    def _move(self, agent: str, ver: str, to: str) -> None:
        cur = self.status(agent, ver)
        if to not in TRANSITIONS.get(cur, set()):
            raise TransitionError(f"{agent}@{ver}: {cur} → {to} 은(는) 허용되지 않는 전이입니다")
        self._v(agent, ver)["status"] = to

    def seed_active(self, agent: str, ver: str) -> None:
        """이미 운영 중인 버전을 등록한다(초기 상태 구성용)."""
        self._v(agent, ver)["status"] = "active"
        st = self.state(agent)
        st["active"], st["weights"] = ver, {ver: 100}

    def register(self, agent: str, ver: str, status: str = "draft") -> None:
        """새 버전을 등록한다(프롬프트·모델 등급 변경 = 새 버전)."""
        self._v(agent, ver)["status"] = status

    def evaluate(self, agent: str, ver: str, metrics: dict) -> None:
        """평가 하네스 결과를 붙이고 evaluated 로 옮긴다(RC-11)."""
        self._v(agent, ver)["eval"] = dict(metrics)
        self._move(agent, ver, "evaluated")

    def approve(self, agent: str, ver: str, approver: str | None) -> dict:
        """평가 기준과 사람 승인(A3)을 모두 만족하면 approved 로 옮긴다."""
        m = self._v(agent, ver).get("eval") or {}
        problems = [f"{k} {m.get(k)} < {v}" for k, v in GATES.items() if (m.get(k) or 0) < v]
        if (m.get("over_refusal") or 1) > OVER_REFUSAL_MAX:
            problems.append(f"over_refusal {m.get('over_refusal')} > {OVER_REFUSAL_MAX}")
        if not approver:
            problems.append("사람 승인(A3) 없음")
        if self.status(agent, ver) != "evaluated":
            problems.append(f"상태가 evaluated 가 아님({self.status(agent, ver)})")
        if problems:
            return {"ok": False, "reason": "; ".join(problems)}
        self._v(agent, ver)["approver"] = approver
        self._move(agent, ver, "approved")
        return {"ok": True, "reason": ""}

    def deploy(self, agent: str, ver: str, now: dt.datetime) -> dict:
        """approved 버전만 10% 카나리로 배포한다. 그 밖에는 배포 0건(AC-45)."""
        st = self.status(agent, ver)
        if st != "approved":
            return {"instances": 0, "weight": 0, "reason": f"eval.status={st} — approved 버전만 배포합니다(AC-45)"}
        self._move(agent, ver, "canary")
        s = self.state(agent)
        s["canary"], s["canary_started"] = ver, now
        s["weights"] = ({s["active"]: 100 - CANARY_WEIGHT} if s["active"] else {}) | {ver: CANARY_WEIGHT}
        return {"instances": 1, "weight": CANARY_WEIGHT, "reason": "canary"}

    def observe(self, agent: str, metrics: dict, now: dt.datetime) -> dict:
        """카나리 관찰 1회: 기준 위반이면 롤백, 24 h 충족이면 승격, 아니면 유지."""
        s = self.state(agent)
        ver = s["canary"]
        if not ver:
            return {"action": "none"}
        base = (self._v(agent, ver).get("eval") or {}).get("groundedness", GATES["groundedness"])
        reasons = []
        if metrics.get("error_rate", 0) > ERROR_RATE_MAX:
            reasons.append(f"error_rate {metrics['error_rate']} > {ERROR_RATE_MAX}")
        if metrics.get("ttft_p95_ms", 0) > TTFT_P95_MAX_MS:
            reasons.append(f"ttft_p95_ms {metrics['ttft_p95_ms']} > {TTFT_P95_MAX_MS}")
        if metrics.get("groundedness", base) < base - GROUNDEDNESS_TOLERANCE:
            reasons.append(f"groundedness {metrics['groundedness']} < {round(base - GROUNDEDNESS_TOLERANCE, 3)}")
        if reasons:
            return self.rollback(agent, now, "; ".join(reasons))
        if now - s["canary_started"] >= CANARY_WINDOW:
            self.promote(agent, ver, now)
            return {"action": "promote", "version": ver}
        return {"action": "hold", "version": ver}

    def rollback(self, agent: str, now: dt.datetime, reason: str) -> dict:
        """레지스트리 포인터를 이전 active 로 되돌리고 카나리 가중치를 0 으로. 10분을 넘기면 경보."""
        s = self.state(agent)
        ver = s["canary"]
        steps, t = [], now
        for name in ("registry_pointer", "router_weight_zero"):
            t = t + self.step_duration
            steps.append((name, t))
        s["weights"] = {s["active"]: 100} if s["active"] else {}
        s["canary"], s["canary_started"] = None, None
        self._move(agent, ver, "deprecated")
        breached = t - now > ROLLBACK_SLA
        return {"action": "rollback", "reason": reason, "version": ver,
                "rollback": {"detected_at": now, "completed_at": t, "steps": steps, "sla_breached": breached},
                "alarm": "rollback_sla_breached" if breached else None}

    def promote(self, agent: str, ver: str, now: dt.datetime) -> None:
        """카나리 버전을 active 로 올리고 이전 active 는 deprecated 로."""
        if self.status(agent, ver) != "canary":
            raise TransitionError(f"{agent}@{ver}: {self.status(agent, ver)} 상태는 승격할 수 없습니다(canary 만)")
        s = self.state(agent)
        prev = s["active"]
        self._move(agent, ver, "active")
        if prev and prev != ver:
            self._move(agent, prev, "deprecated")
        s["active"], s["canary"], s["canary_started"], s["weights"] = ver, None, None, {ver: 100}
