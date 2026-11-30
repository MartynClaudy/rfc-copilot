"""trace_lint 자체 시험: covered·pending·uncovered·orphan·duplicate 판정 (RG-14)."""
from _helpers import AUTOMATION, ROOT, load

trace_lint = load(AUTOMATION / "trace_lint.py", "trace_lint")


def _repo(tmp_path, spec: str, tests: str):
    (tmp_path / "sdd" / "01_planning" / "01_feature").mkdir(parents=True)
    (tmp_path / "sdd" / "01_planning" / "01_feature" / "x_feature_spec.md").write_text(spec, encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_x.py").write_text(tests, encoding="utf-8")
    return trace_lint.lint(tmp_path)


def test_covered_and_pending_pass(tmp_path):
    spec = ("- **AC-1** (Event) RFC-F001 When x, the system shall do y within 2 s.\n"
            "- **AC-2** (Ubiquitous) RFC-F002 The system shall keep 6 turns. (pending: P5)\n")
    r = _repo(tmp_path, spec, "def test_ac1_works():\n    pass\n")
    assert r["status"] == "PASS", r["errors"]
    assert r["summary"]["covered"] == 1 and r["summary"]["pending"] == 1


def test_uncovered_fails(tmp_path):
    r = _repo(tmp_path, "- **AC-3** RFC-F001 The system shall answer in 1 s.\n", "")
    assert r["status"] == "FAIL" and any("uncovered" in e for e in r["errors"])


def test_orphan_test_fails(tmp_path):
    r = _repo(tmp_path, "- **AC-1** RFC-F001 The system shall answer in 1 s.\n",
              "def test_ac1_a():\n    pass\ndef test_ac9_ghost():\n    pass\n")
    assert r["status"] == "FAIL" and any("orphan" in e for e in r["errors"])


def test_duplicate_definition_fails(tmp_path):
    spec = ("- **AC-1** RFC-F001 The system shall answer in 1 s.\n"
            "- **AC-1** RFC-F002 The system shall log 1 event.\n")
    r = _repo(tmp_path, spec, "def test_ac1_a():\n    pass\n")
    assert r["status"] == "FAIL" and r["summary"]["duplicate"] == 1


def test_alias_reference_rows_are_not_definitions(tmp_path):
    spec = ("- **AC-1** RFC-F001 The system shall answer in 1 s.\n"
            "| AC-1 | RFC-F006-AC4 | 별칭 |\n")
    r = _repo(tmp_path, spec, "def test_ac1_a():\n    pass\n")
    assert r["status"] == "PASS", r["errors"]


def test_missing_feature_code_fails(tmp_path):
    r = _repo(tmp_path, "- **AC-1** The system shall answer in 1 s.\n", "def test_ac1_a():\n    pass\n")
    assert r["status"] == "FAIL" and any("feature code" in e for e in r["errors"])


def test_repo_itself_has_no_orphans():
    r = trace_lint.lint(ROOT)
    assert r["summary"]["orphan"] == 0 and r["summary"]["duplicate"] == 0, r["errors"]
