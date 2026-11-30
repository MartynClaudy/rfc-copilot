"""에이전트 레지스트리 시험(delivery_feature_spec AC-44, PPT 17·54장) — lint 와 루프 허용목록 연결."""
import copy
import datetime as dt
import sys

from _helpers import ROOT

sys.path.insert(0, str(ROOT))
from services.agent import loop  # noqa: E402
from services.agent.fake_model import ModelReply, ScriptedModel, ToolCall  # noqa: E402
from services.facts.store import DealStore  # noqa: E402
from services.registry import registry  # noqa: E402

REQUIRED = ["id", "prompt_ref", "model_tier", "tools", "owner", "eval.status"]


def _without(entry, dotted):
    e = copy.deepcopy(entry)
    if dotted == "eval.status":
        e["eval"].pop("status")
    else:
        e.pop(dotted)
    return e


def test_ac44_repo_registry_has_9_agents_and_passes_lint():
    reg = registry.load()
    assert [a["id"] for a in reg["agents"]] == [f"AGT-{i:02d}" for i in range(1, 10)]
    assert registry.lint(reg) == []


def test_ac44_each_missing_required_field_fails():
    reg = registry.load()
    base = reg["agents"][0]
    for field in REQUIRED:
        bad = {**reg, "agents": [_without(base, field)] + reg["agents"][1:]}
        errs = registry.lint(bad)
        assert any(field in e for e in errs), (field, errs)


def test_tool_expansion_without_security_review_fails():
    reg = copy.deepcopy(registry.load())
    reg["agents"][6]["tools"] = reg["agents"][6]["tools"] + ["rag_search"]      # AGT-07 에 도구 추가, 리뷰 표시 없음
    assert any("보안 리뷰" in e for e in registry.lint(reg))


def test_non_draft_agent_needs_existing_prompt_and_known_tools():
    reg = copy.deepcopy(registry.load())
    reg["agents"][1]["eval"]["status"] = "approved"                             # AGT-02 프롬프트 파일 없음
    reg["agents"][2]["tools"] = ["drop_table"]
    reg["agents"][2]["tools_reviewed"] = ["drop_table"]
    errs = registry.lint(reg)
    assert any("AGT-02" in e and "prompt_ref" in e for e in errs)
    assert any("AGT-03" in e and "drop_table" in e for e in errs)


def test_eval_status_is_honest_draft_until_evaluated():
    """평가 하네스(P6)를 아직 돌리지 않았으므로 모든 에이전트는 draft 여야 한다(PPT 표기값을 그대로 옮기지 않음)."""
    assert {a["eval"]["status"] for a in registry.load()["agents"]} == {"draft"}


def test_loop_allowlist_comes_from_registry_gr07():
    tb = loop.Toolbox(store=DealStore(":memory:"), today=dt.date(2026, 11, 30),
                      allowed=registry.allowed_tools("AGT-07"))                # 지역 분석가: deal_facts 만
    model = ScriptedModel([ModelReply("tool_use", tool_calls=[ToolCall("c1", "rag_search", {"query": "x"})])])
    r = loop.run_turn("개포동 매매가", model, tb)
    assert r.status == "error" and r.error["rule"] == "GR-07"
    assert "deal_facts" in tb.names() and "rag_search" not in tb.names()
