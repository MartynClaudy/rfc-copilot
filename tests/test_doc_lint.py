"""doc_lint 시험: 템플릿 구조 게이트, EARS·NFR lint 동작, RFC 정본 lint.

doc_lint: templates satisfy their own structure gates; EARS / nfr lint behave."""
import unittest

from _helpers import AUTOMATION, ROOT, load

lint = load(AUTOMATION / "doc_lint.py").lint
T = ROOT / "sdd" / "99_toolchain" / "03_templates"
KINDS = {"ADR.md": "adr", "runbook.md": "runbook", "verify.md": "verify", "todos.md": "todos",
         "ai_impact_assessment.md": "impact", "model_card.md": "modelcard",
         "origin_lineage.md": "lineage", "data_contract.md": "datacontract"}


def test_every_template_passes_its_structure_lint():
    for name, kind in KINDS.items():
        assert lint(kind, [T / name]) == [], name


def test_templates_fail_strict_mode_until_filled():
    for name, kind in KINDS.items():
        assert any("placeholder" in e for e in lint(kind, [T / name], strict=True)), name


def test_adr_missing_rejected_alternatives_fails(tmp_path):
    p = tmp_path / "ADR-001.md"
    p.write_text("# ADR\n## 결정\nx\n## 근거\ny\n## 결과\nz\n", encoding="utf-8")
    errors = lint("adr", [p])
    assert errors == ["missing section: Rejected Alternatives"]


def test_rfc_feature_specs_pass_ears_lint():
    """RG-01: 정본의 모든 feature spec 이 EARS lint 를 통과한다(P1-S3 에서 생성)."""
    specs = sorted((ROOT / "sdd" / "01_planning" / "01_feature").glob("*_feature_spec.md"))
    if not specs:
        raise unittest.SkipTest("feature spec 없음 — P1-S3 전")
    for spec in specs:
        assert lint("ears", [spec], minimum=5) == [], spec.name
    assert lint("ears", specs, minimum=40, all_patterns=True) == []


def test_ears_lint_flags_vague_and_missing_patterns(tmp_path):
    p = tmp_path / "spec.md"
    p.write_text("- **AC-1** The system shall respond quickly.\n"
                 "- **AC-2** When a user logs in, the system shall respond within 2 seconds.\n",
                 encoding="utf-8")
    errors = lint("ears", [p], minimum=2, all_patterns=True)
    assert "AC-1: no measurable number" in errors
    assert "EARS pattern not used: state" in errors and "EARS pattern not used: unwanted" in errors


def test_nfr_lint_counts_measurable_items(tmp_path):
    p = tmp_path / "nfr.md"
    p.write_text("- p95 3s\n- 200 users\n- fast\n- 99.9% uptime\n", encoding="utf-8")
    assert lint("nfr", [p], minimum=3) == []
    assert lint("nfr", [p], minimum=5) != []


def test_rfc_todos_pass():
    """todos 5섹션 검사(P3-S1 에서 생성)."""
    todos = sorted((ROOT / "sdd" / "02_plan" / "01_feature").glob("*_todos.md"))
    if not todos:
        raise unittest.SkipTest("todos 없음 — P3-S1 전")
    for t in todos:
        assert lint("todos", [t], strict=True) == [], t.name
