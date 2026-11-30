"""모델 라우터 시험(chat_feature_spec AC-41·43, ADR-102) — 가짜 백엔드로 호출을 기록한다(실제 모델 호출 없음)."""
import sys

from _helpers import ROOT

sys.path.insert(0, str(ROOT))
from services.router import router  # noqa: E402


class FakeBackend:
    """호출을 기록하고 정해 둔 결과(문자열 또는 예외)를 차례로 돌려주는 가짜 모델 백엔드."""

    def __init__(self, name, results=None):
        self.name, self.results, self.calls = name, list(results or []), []

    def __call__(self, deployment, messages, tools):
        self.calls.append(deployment)
        r = self.results.pop(0) if self.results else "ok"
        if isinstance(r, Exception):
            raise r
        return {"stop_reason": "end_turn", "text": f"{self.name}:{r}"}


def _router(managed=None, self_hosted=None, budget_state="ok", self_hosted_healthy=True):
    m = managed or FakeBackend("managed")
    s = self_hosted or FakeBackend("self")
    return router.ModelRouter(backends={"managed": m, "self_hosted": s}, sleep=lambda x: None,
                              budget_state=lambda: budget_state,
                              health=lambda path: self_hosted_healthy if path == "self_hosted" else True), m, s


def test_rules_file_is_v3_and_tier_table_matches_adr102():
    rules = router.load_rules()
    assert rules["version"] == "v3"
    assert router.decide("reasoning", "normal", "ok", rules).tier == "large"
    assert router.decide("verify", "normal", "ok", rules).tier == "mid"
    assert router.decide("classify", "normal", "ok", rules).path == "self_hosted"


def test_ac41_sensitive_uses_only_self_hosted():
    r, m, s = _router()
    out = r.complete("reasoning", "sensitive", [{"role": "user", "content": "x"}], [])
    assert out["meta"]["path"] == "self_hosted" and m.calls == [] and len(s.calls) == 1


def test_ac41_sensitive_with_self_hosted_down_errors_without_external_fallback():
    s = FakeBackend("self", [router.BackendError("down", status=503)] * 5)
    r, m, _ = _router(self_hosted=s)
    try:
        r.complete("reasoning", "sensitive", [{"role": "user", "content": "x"}], [])
    except router.RouterError as exc:
        assert exc.code == "self_hosted_unavailable" and "외부" in exc.hint
    else:
        raise AssertionError("민감 요청이 자체 호스팅 장애에도 성공했습니다")
    assert m.calls == []                                           # 외부 폴백 0회


def test_ac43_budget_cap_downgrades_reasoning_to_mid():
    r, m, _ = _router(budget_state="cap")
    out = r.complete("reasoning", "normal", [], [])
    assert out["meta"]["tier"] == "mid" and m.calls[0].startswith("mid")
    r2, m2, _ = _router(budget_state="ok")
    assert r2.complete("reasoning", "normal", [], [])["meta"]["tier"] == "large"


def test_managed_failover_429_5xx_at_most_3_attempts_and_retry_after():
    waits = []
    m = FakeBackend("managed", [router.BackendError("rate", status=429, retry_after=2.0),
                                router.BackendError("err", status=502), "ok"])
    r = router.ModelRouter(backends={"managed": m, "self_hosted": FakeBackend("self")}, sleep=waits.append,
                           budget_state=lambda: "ok", health=lambda p: True)
    out = r.complete("reasoning", "normal", [], [])
    assert out["meta"]["attempts"] == 3 and len(set(m.calls[:2])) == 2   # 다른 배포로 넘어감
    assert waits[0] >= 2.0                                                # Retry-After 존중
    m2 = FakeBackend("managed", [router.BackendError("rate", status=429)] * 9)
    r2 = router.ModelRouter(backends={"managed": m2, "self_hosted": FakeBackend("self")}, sleep=lambda x: None,
                            budget_state=lambda: "ok", health=lambda p: True)
    try:
        r2.complete("reasoning", "normal", [], [])
    except router.RouterError as exc:
        assert exc.code == "upstream_rate_limited" and len(m2.calls) == 3
    else:
        raise AssertionError("3회 실패 후에도 성공했습니다")


def test_summarize_prefers_self_hosted_and_falls_back_to_managed_mini():
    r, m, s = _router(self_hosted_healthy=False)
    out = r.complete("summarize", "normal", [], [])
    assert out["meta"]["path"] == "managed" and out["meta"]["tier"] == "mini" and s.calls == []


def test_ac41_pii_question_routes_only_to_self_hosted_end_to_end():
    """개인정보가 든 질문 → 입력 가드가 민감 표시(GR-18) → RoutedModel → 자체 호스팅만(매니지드 호출 0회)."""
    import datetime as dt
    from services.agent import loop
    from services.facts.store import DealStore
    m, s = FakeBackend("managed"), FakeBackend("self")
    r = router.ModelRouter(backends={"managed": m, "self_hosted": s}, sleep=lambda x: None)
    model = router.RoutedModel(r)
    tb = loop.Toolbox(store=DealStore(":memory:"), today=dt.date(2026, 11, 30))
    loop.run_turn("제 연락처 010-1234-5678 로 개포동 시세 알려줘", model, tb)
    assert m.calls == [] and s.calls == ["small-vm"]
    assert "근거가 있을 때만 답한다" in model.system                     # L0 정책 프롬프트를 시스템 메시지로
