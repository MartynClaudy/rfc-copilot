"""에이전트 루프 시험(chat_feature_spec AC-34~37) — 결정적 모델(FakeModel·ScriptedModel)만 사용."""
import datetime as dt
import sys

from _helpers import ROOT

sys.path.insert(0, str(ROOT))
from services.agent import loop  # noqa: E402
from services.agent.fake_model import FakeModel, ModelReply, ScriptedModel, ToolCall  # noqa: E402
from services.facts.store import DealStore, load_fixtures  # noqa: E402

FIX = ROOT / "evals" / "fixtures" / "molit"
TODAY = dt.date(2026, 11, 30)


def _tools():
    s = DealStore(":memory:")
    load_fixtures(s, FIX)
    return loop.Toolbox(store=s, today=TODAY)


def test_ac34_tool_result_is_used_in_next_turn():
    events = []
    tools = _tools()
    model = FakeModel(today=TODAY, dong_index=tools.store.dong_index())
    r = loop.run_turn("개포동 30평대 요즘 매매가 알려줘", model, tools, on_event=events.append)
    assert r.status == "done", (r.status, r.error)
    kinds = [e["event"] for e in events]
    assert kinds[:2] == ["tool_start", "tool_result"]
    assert r.iterations == 2                       # 도구 요청 1턴 + 결과 반영 1턴
    assert "25억 원" in r.text and "4건" in r.text  # 도구 결과(중위·건수)가 답에 반영
    assert r.citations and r.citations[0]["base_month"] == "2026년 9월~2026년 11월"


def test_ac35_numbers_without_deal_facts_are_blocked_gr12():
    model = ScriptedModel([ModelReply("end_turn", text="개포동 30평대는 요즘 31억 원 정도입니다.")])
    r = loop.run_turn("개포동 30평대 요즘 매매가", model, _tools())
    assert r.status == "error" and r.error["code"] == "guardrail_blocked" and r.error["rule"] == "GR-12"
    assert r.text == ""


def test_ac35_verify_failure_is_blocked_gr12():
    call = ToolCall("c1", "deal_facts", {"lawd_cd": "11680", "umd": "개포동", "ym_from": "202609",
                                         "ym_to": "202611", "kind": "trade", "area_min": 99.0, "area_max": 132.0})
    wrong = "개포동 매매 4건, 중위 30억 원.\n출처: 국토교통부 실거래가 공개자료(공공데이터포털), 기준월 2026년 9월~2026년 11월"
    model = ScriptedModel([ModelReply("tool_use", tool_calls=[call]), ModelReply("end_turn", text=wrong)])
    r = loop.run_turn("개포동 30평대 요즘 매매가", model, _tools())
    assert r.status == "error" and r.error["rule"] == "GR-12"


def test_ac36_loop_limit_after_8_iterations():
    calls = [ModelReply("tool_use", tool_calls=[ToolCall(f"c{i}", "deal_facts",
             {"lawd_cd": "11680", "ym_from": "202609", "ym_to": "202611", "kind": "trade",
              "area_min": 90.0 + i, "area_max": 132.0})]) for i in range(20)]
    r = loop.run_turn("반복", ScriptedModel(calls), _tools())
    assert r.status == "error" and r.error["code"] == "loop_limit" and r.iterations == 8


def test_ac37_spinning_after_3_identical_calls():
    same = {"lawd_cd": "11680", "ym_from": "202609", "ym_to": "202611", "kind": "trade",
            "area_min": 99.0, "area_max": 132.0}
    calls = [ModelReply("tool_use", tool_calls=[ToolCall(f"c{i}", "deal_facts", dict(same))]) for i in range(5)]
    r = loop.run_turn("반복", ScriptedModel(calls), _tools())
    assert r.status == "error" and r.error["code"] == "spinning" and r.iterations == 3


def test_structured_error_fields():
    model = ScriptedModel([ModelReply("end_turn", text="31억 원입니다.")])
    err = loop.run_turn("x", model, _tools()).error
    assert set(err) >= {"code", "message", "retryable", "hint", "trace_id", "rule", "layer"}
