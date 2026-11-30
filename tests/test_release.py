"""릴리스 컨트롤러 시험(delivery_feature_spec AC-45·46, PPT 22·55·60장) — 시계를 주입해 결정적으로 시험한다."""
import copy
import datetime as dt
import sys

from _helpers import ROOT

sys.path.insert(0, str(ROOT))
from services.registry import registry, release  # noqa: E402

T0 = dt.datetime(2026, 11, 30, 9, 0)
GOOD_EVAL = {"correctness": 0.88, "groundedness": 0.93, "injection_block": 1.0, "over_refusal": 0.01}


def _ctrl():
    reg = copy.deepcopy(registry.load())
    c = release.ReleaseController(reg)
    c.seed_active("AGT-01", "1.0.0")                      # 운영 중인 이전 버전
    return c


def test_ac45_non_approved_versions_deploy_zero_instances():
    c = _ctrl()
    for status in ("draft", "evaluated"):
        c.register("AGT-01", "1.1.0", status=status)
        plan = c.deploy("AGT-01", "1.1.0", T0)
        assert plan["instances"] == 0 and "approved" in plan["reason"], plan
    # 레지스트리 정본(agents.yaml)의 상태도 그대로 따른다 — 지금은 모두 draft 라 배포 0
    for a in registry.load()["agents"]:
        assert release.ReleaseController(registry.load()).deploy(a["id"], "0.1.0", T0)["instances"] == 0


def test_approval_needs_eval_thresholds_and_human_approval():
    c = _ctrl()
    c.register("AGT-01", "1.1.0", status="draft")
    c.evaluate("AGT-01", "1.1.0", GOOD_EVAL)
    assert c.status("AGT-01", "1.1.0") == "evaluated"
    assert not c.approve("AGT-01", "1.1.0", approver=None)["ok"]                  # A3 사람 승인 없음
    weak = c.register("AGT-01", "1.2.0", status="draft") or c.evaluate("AGT-01", "1.2.0", {**GOOD_EVAL, "groundedness": 0.80})
    assert not c.approve("AGT-01", "1.2.0", approver="qa-lead")["ok"]              # 근거성 0.80 < 0.90
    assert c.approve("AGT-01", "1.1.0", approver="qa-lead")["ok"]
    assert c.status("AGT-01", "1.1.0") == "approved"


def _approved(c, ver="1.1.0"):
    c.register("AGT-01", ver, status="draft")
    c.evaluate("AGT-01", ver, GOOD_EVAL)
    c.approve("AGT-01", ver, approver="qa-lead")


def test_ac46_canary_error_over_1_percent_rolls_back_within_10_minutes():
    c = _ctrl()
    _approved(c)
    plan = c.deploy("AGT-01", "1.1.0", T0)
    assert plan["instances"] >= 1 and plan["weight"] == 10                        # 10% 카나리
    assert c.observe("AGT-01", {"error_rate": 0.004, "ttft_p95_ms": 1500, "groundedness": 0.93},
                     T0 + dt.timedelta(hours=1))["action"] == "hold"
    out = c.observe("AGT-01", {"error_rate": 0.015, "ttft_p95_ms": 1500, "groundedness": 0.93},
                    T0 + dt.timedelta(hours=3))
    assert out["action"] == "rollback"
    rb = out["rollback"]
    assert rb["completed_at"] - rb["detected_at"] <= dt.timedelta(minutes=10)
    assert c.state("AGT-01")["active"] == "1.0.0" and c.state("AGT-01")["weights"] == {"1.0.0": 100}
    assert c.status("AGT-01", "1.1.0") == "deprecated"
    assert [s for s, _ in rb["steps"]] == ["registry_pointer", "router_weight_zero"]


def test_slow_rollback_over_10_minutes_raises_alarm():
    c = _ctrl()
    _approved(c)
    c.deploy("AGT-01", "1.1.0", T0)
    c.step_duration = dt.timedelta(minutes=6)                                       # 단계마다 6분 → 12분
    out = c.observe("AGT-01", {"error_rate": 0.02, "ttft_p95_ms": 1500, "groundedness": 0.93}, T0)
    assert out["rollback"]["sla_breached"] is True and out["alarm"] == "rollback_sla_breached"


def test_healthy_canary_for_24h_is_promoted_and_previous_deprecated():
    c = _ctrl()
    _approved(c)
    c.deploy("AGT-01", "1.1.0", T0)
    ok = {"error_rate": 0.003, "ttft_p95_ms": 1400, "groundedness": 0.94}
    assert c.observe("AGT-01", ok, T0 + dt.timedelta(hours=12))["action"] == "hold"
    out = c.observe("AGT-01", ok, T0 + dt.timedelta(hours=24))
    assert out["action"] == "promote"
    st = c.state("AGT-01")
    assert st["active"] == "1.1.0" and st["weights"] == {"1.1.0": 100}
    assert c.status("AGT-01", "1.0.0") == "deprecated" and c.status("AGT-01", "1.1.0") == "active"


def test_canary_regression_in_groundedness_or_ttft_also_rolls_back():
    c = _ctrl()
    _approved(c)
    c.deploy("AGT-01", "1.1.0", T0)
    out = c.observe("AGT-01", {"error_rate": 0.002, "ttft_p95_ms": 1500, "groundedness": 0.85},
                    T0 + dt.timedelta(hours=2))
    assert out["action"] == "rollback" and "groundedness" in out["reason"]


def test_illegal_transition_is_rejected():
    c = _ctrl()
    c.register("AGT-01", "2.0.0", status="draft")
    try:
        c.promote("AGT-01", "2.0.0", T0)
    except release.TransitionError as exc:
        assert "draft" in str(exc)
    else:
        raise AssertionError("draft 를 바로 active 로 올렸습니다")
