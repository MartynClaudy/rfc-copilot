"""sbom 자체 시험: 저장소 SBOM 판정 PASS, 역할 소유 MECE, 미등록 의존성·금지 구성요소·데이터 원천·라이선스 판정, CycloneDX 결정성."""
import json

from _helpers import AUTOMATION, ROOT, load

sbom = load(AUTOMATION / "sbom.py", "sbom")

SOURCES_PY = (
    '"""시험용 출처 레지스트리."""\n'
    "from dataclasses import dataclass\n\n\n"
    "@dataclass(frozen=True)\n"
    "class S:\n"
    "    license: str\n\n\n"
    "ALLOWED_SOURCES = {'ok_src': S('공개')}\n"
    "DENIED_SOURCES = {'bad_src': '금지'}\n"
)


def _inv(**over):
    inv = {
        "product": {"name": "mini", "version": "0"},
        "roles": {
            "orchestrator": {"kind": "main", "owns": ["README.md", ".claude/", "sdd/"]},
            "dev": {"kind": "agent", "owns": ["services/"]},
        },
        "components": [
            {"id": "SVC-01", "layer": "SVC", "name": "공통", "status": "present", "owner": "dev",
             "supplier": "팀", "license": "LicenseRef-internal", "stage": "P0", "paths": ["services/"]},
            {"id": "DAT-01", "layer": "DAT", "name": "허용 원천", "status": "planned", "owner": "dev",
             "supplier": "기관", "license": "공개", "stage": "P4", "source_id": "ok_src"},
            {"id": "DAT-90", "layer": "DAT", "name": "금지 원천", "status": "forbidden", "owner": "dev",
             "supplier": "기관", "license": "금지", "stage": "—", "source_id": "bad_src", "detect": r"bad\.example\.com"},
        ],
    }
    inv.update(over)
    return inv


def _repo(tmp_path, inv=None, extra=None):
    files = {
        "README.md": "# mini\n",
        ".claude/agents/dev.md": "---\nname: dev\ndescription: x\n---\n",
        "services/__init__.py": '"""패키지."""\n',
        "services/common/sources.py": SOURCES_PY,
    }
    files.update(extra or {})
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    inv = inv or _inv()
    p = tmp_path / sbom.INVENTORY
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(inv, ensure_ascii=False), encoding="utf-8")
    return inv


def _status(report, code):
    return next(c for c in report["checks"] if c["code"] == code)


def test_repo_sbom_checks_pass():
    # C10(산출물 최신)은 sbom.py check·CI 에서 판정한다. proof 는 정본 판정 C1~C9 만 본다.
    r = sbom.run_checks(ROOT, freshness=False)
    failed = {c["code"]: c["errors"][:3] for c in r["checks"] if c["status"] == "FAIL"}
    assert r["status"] == "PASS", failed


def test_mini_repo_passes(tmp_path):
    inv = _repo(tmp_path)
    r = sbom.run_checks(tmp_path, inv, freshness=False)
    assert r["status"] == "PASS", [c for c in r["checks"] if c["errors"]]


def test_unowned_file_fails_c3(tmp_path):
    inv = _repo(tmp_path, extra={"infra/main.bicep": "// x\n"})
    r = sbom.run_checks(tmp_path, inv, freshness=False)
    assert any("무소유" in e for e in _status(r, "C3")["errors"])


def test_git_worktree_pointer_file_is_not_an_unowned_file(tmp_path):
    """git worktree·submodule 에서는 .git 이 폴더가 아니라 파일이다 — 저장소 파일로 세지 않는다(깨끗한 트리 재현성)."""
    inv = _repo(tmp_path)
    (tmp_path / ".git").write_text("gitdir: /elsewhere/.git/worktrees/x\n", encoding="utf-8")
    assert ".git" not in sbom.repo_files(tmp_path)
    r = sbom.run_checks(tmp_path, inv, freshness=False)
    assert not any(".git" in e for e in _status(r, "C3")["errors"])


def test_same_prefix_two_roles_fails_c3(tmp_path):
    inv = _inv()
    inv["roles"]["orchestrator"]["owns"].append("services/")
    _repo(tmp_path, inv)
    r = sbom.run_checks(tmp_path, inv, freshness=False)
    assert any("중복 소유" in e for e in _status(r, "C3")["errors"])


def test_component_owner_must_match_path_owner_c4(tmp_path):
    inv = _inv()
    inv["components"][0]["owner"] = "orchestrator"
    _repo(tmp_path, inv)
    assert _status(sbom.run_checks(tmp_path, inv, freshness=False), "C4")["status"] == "FAIL"


def test_missing_agent_file_fails_c2(tmp_path):
    inv = _inv()
    inv["roles"]["ghost"] = {"kind": "agent", "owns": []}
    _repo(tmp_path, inv)
    assert _status(sbom.run_checks(tmp_path, inv, freshness=False), "C2")["status"] == "FAIL"


def test_planned_component_with_existing_path_fails_c5(tmp_path):
    inv = _inv()
    inv["components"][0]["status"] = "planned"
    _repo(tmp_path, inv)
    assert any("present 로 갱신" in e for e in _status(sbom.run_checks(tmp_path, inv, freshness=False), "C5")["errors"])


def test_undeclared_third_party_import_fails_c6(tmp_path):
    inv = _repo(tmp_path, extra={"services/api.py": '"""API."""\nimport requests\n'})
    r = sbom.run_checks(tmp_path, inv, freshness=False)
    assert any("requests" in e for e in _status(r, "C6")["errors"])


def test_forbidden_signature_in_code_fails_c7(tmp_path):
    inv = _repo(tmp_path, extra={"services/x.py": '"""x."""\nURL = "https://bad.example.com/a"\n'})
    assert _status(sbom.run_checks(tmp_path, inv, freshness=False), "C7")["status"] == "FAIL"


def test_registry_and_sbom_data_sources_must_match_c8(tmp_path):
    inv = _inv()
    inv["components"] = [c for c in inv["components"] if c["id"] != "DAT-01"]
    _repo(tmp_path, inv)
    r = sbom.run_checks(tmp_path, inv, freshness=False)
    assert any("ok_src" in e for e in _status(r, "C8")["errors"])


def test_copyleft_library_needs_review_c9(tmp_path):
    inv = _inv()
    inv["components"].append({"id": "LIB-01", "layer": "LIB", "name": "드라이버", "status": "planned",
                              "owner": "dev", "supplier": "x", "license": "LGPL-3.0-only", "stage": "P7",
                              "purl": "pkg:pypi/x"})
    _repo(tmp_path, inv)
    assert _status(sbom.run_checks(tmp_path, inv, freshness=False), "C9")["status"] == "FAIL"


def test_generate_is_deterministic_cyclonedx_and_fresh(tmp_path):
    inv = _repo(tmp_path)
    first = sbom.generate(tmp_path)
    text1 = (tmp_path / sbom.OUT_JSON).read_text(encoding="utf-8")
    second = sbom.generate(tmp_path)
    assert first["status"] == second["status"] == "PASS"
    assert (tmp_path / sbom.OUT_JSON).read_text(encoding="utf-8") == text1
    doc = json.loads(text1)
    assert doc["bomFormat"] == "CycloneDX" and doc["specVersion"] == "1.6"
    refs = [c["bom-ref"] for c in doc["components"]] + [s["bom-ref"] for s in doc["services"]]
    assert len(refs) == len(set(refs)) == len(inv["components"])
    assert "\\u" not in text1
