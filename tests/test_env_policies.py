"""환경별 주석 정책(comment_tool)과 화면 캡처 검증 산출물(evidence_lint) 강제 시험."""
import importlib.util
import subprocess
import sys

from _helpers import AUTOMATION, ROOT, load

comment_tool = load(AUTOMATION / "comment_tool.py", "comment_tool")
evidence_lint = load(AUTOMATION / "evidence_lint.py", "evidence_lint")

SAMPLE = '''"""모듈 설명(한국어)."""
# 줄 주석
X = 1  # 끝 주석


def area_pyeong(m2):
    """㎡ 를 평으로 바꾼다."""
    return round(m2 / 3.305785, 1)  # 평 환산


class Box:
    """상자."""

    def only_doc(self):
        """본문이 docstring 뿐인 함수."""
'''


# ---------- DEV·STG: 한국어 docstring 게이트 ----------

DEV_SOURCE_DIRS = ["services", "proof", "sdd/99_toolchain/01_automation", ".claude/hooks"]


def test_dev_check_passes_on_all_repo_sources():
    """DEV·STG 게이트: 서비스·하네스 스크립트 전부 한국어 docstring, 시험 파일은 모듈 docstring."""
    errors = [e for d in DEV_SOURCE_DIRS for e in comment_tool.cmd_check(ROOT / d)]
    errors += comment_tool.cmd_check(ROOT / "tests", modules_only=True)
    assert errors == [], errors


def test_dev_check_flags_missing_or_non_korean_docstring():
    errs = comment_tool.check_source('"""English only."""\ndef f():\n    return 1\n', "x.py")
    assert any("모듈 docstring" in e for e in errs)
    assert any("'f'" in e for e in errs)
    assert comment_tool.check_source('"""한국어."""\ndef _private():\n    return 1\n', "y.py") == []


# ---------- PROD: 주석·docstring 제거, 동작 동일 ----------

def test_strip_removes_all_comments_and_docstrings_and_keeps_behavior():
    out = comment_tool.strip_source(SAMPLE)
    assert comment_tool.count_leftovers(out) == (0, 0)
    ns_before, ns_after = {}, {}
    exec(compile(SAMPLE, "before", "exec"), ns_before)
    exec(compile(out, "after", "exec"), ns_after)
    assert ns_before["area_pyeong"](84.97) == ns_after["area_pyeong"](84.97)
    assert ns_after["Box"]().only_doc() is None  # 본문이 비면 pass 로 채워져 실행된다


def test_ac48_prod_build_of_services_is_stripped_and_equivalent(tmp_path):
    out = tmp_path / "prod" / "services"
    assert comment_tool.cmd_strip(ROOT / "services", out) == []
    assert comment_tool.cmd_verify_stripped(out) == []
    # PROD 산출물의 출처 판정이 원본과 같다(동작 동일성)
    spec = importlib.util.spec_from_file_location("prod_sources", out / "common" / "sources.py")
    prod = importlib.util.module_from_spec(spec)
    sys.modules["prod_sources"] = prod
    spec.loader.exec_module(prod)
    from services.common import sources as dev  # noqa: E402  (tests 에서 ROOT 가 sys.path 에 있음)
    url = "https://www.korea.kr/briefing/pressReleaseView.do?newsId=1"
    for args in [("molit_trade",), ("korea_kr_press", url, 1), ("korea_kr_press", url, 4), ("naver_land",), ("x",)]:
        assert prod.admit(*args).allowed == dev.admit(*args).allowed, args


def test_verify_stripped_fails_when_comment_left(tmp_path):
    (tmp_path / "a.py").write_text("x = 1  # 남은 주석\n", encoding="utf-8")
    assert comment_tool.cmd_verify_stripped(tmp_path)


def test_contract_has_prod_build_and_gitignore_excludes_build():
    import json
    c = json.loads((ROOT / ".agentic-dev" / "contract.json").read_text(encoding="utf-8"))
    assert "comment_tool.py strip" in c["commands"]["build_prod"]
    assert "verify-stripped" in c["commands"]["verify_prod_build"]
    assert "build/" in (ROOT / ".gitignore").read_text(encoding="utf-8")


# ---------- 화면 캡처 검증 산출물 ----------

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


def _scenario(tmp_path, review: str, images=("01_질문입력.png",)):
    d = tmp_path / "SC-01"
    d.mkdir()
    for name in images:
        (d / name).write_bytes(PNG)
    if review is not None:
        (d / "review.md").write_text(review, encoding="utf-8")
    return evidence_lint.lint(tmp_path)


GOOD = """# 화면 검증: SC-01
## 결론
PASS — 출처 표시 확인
## 시나리오
- 목적: AC-1
## 단계별 확인
| 단계 | 캡처 | 기대 | 화면에서 읽은 내용 | 판정 |
|---|---|---|---|---|
| 1 질문 입력 | 01_질문입력.png | 출처 표시 | "출처: 국토교통부 실거래가 공개자료" | PASS |
## 남은 확인
- 없음
"""


def test_evidence_good_scenario_passes(tmp_path):
    assert _scenario(tmp_path, GOOD) == (1, [])


def test_evidence_capture_without_review_fails(tmp_path):
    n, errs = _scenario(tmp_path, None)
    assert errs and "review.md 없음" in errs[0]


def test_evidence_unreviewed_capture_and_missing_capture_fail(tmp_path):
    _, errs = _scenario(tmp_path, GOOD, images=("02_답변.png",))
    assert any("참조한 캡처가 없음" in e for e in errs)
    assert any("확인 기록이 없는 캡처" in e for e in errs)


def test_evidence_pass_row_needs_read_content_and_consistent_conclusion(tmp_path):
    empty_read = GOOD.replace('"출처: 국토교통부 실거래가 공개자료"', "")
    _, errs = _scenario(tmp_path, empty_read)
    assert any("읽은 내용'이 비어" in e for e in errs)


def test_evidence_pass_conclusion_with_unreadable_step_fails(tmp_path):
    bad = GOOD.replace("| PASS |", "| 판독 불가 |")
    _, errs = _scenario(tmp_path, bad)
    assert any("결론은 PASS 인데" in e for e in errs)


def test_evidence_repo_root_lints_clean():
    proc = subprocess.run([sys.executable, str(AUTOMATION / "evidence_lint.py")], capture_output=True)
    assert proc.returncode == 0, proc.stdout.decode("utf-8")


def test_capture_rule_skill_and_template_present():
    from _helpers import frontmatter
    fm = frontmatter(ROOT / ".claude" / "skills" / "capture-verify" / "SKILL.md")
    assert fm["name"] == "capture-verify" and fm.get("argument-hint")
    rule = (ROOT / ".claude" / "rules" / "capture-evidence.md").read_text(encoding="utf-8")
    assert "Read" in rule and "판독 불가" in rule
    tpl = (ROOT / "sdd" / "99_toolchain" / "03_templates" / "capture_review.md").read_text(encoding="utf-8")
    for sec in evidence_lint.REQUIRED:
        assert sec in tpl


def test_prod_build_carries_non_python_assets_and_strips_html_comments(tmp_path):
    """회귀(S6 배포 준비 중 발견): PROD 빌드가 .py 만 옮겨 화면·도구 계약·레지스트리·라우팅 규칙이 빠지던 결함."""
    out = tmp_path / "prod" / "services"
    assert comment_tool.cmd_strip(ROOT / "services", out) == []
    for rel in ("web/index.html", "agent/tools.schema.json", "registry/agents.yaml", "router/routing_rules.yaml"):
        assert (out / rel).is_file(), rel
    html = (out / "web" / "index.html").read_text(encoding="utf-8")
    assert "<!--" not in html and "RealField Copilot" in html and "/v1/chat/stream" in html
    assert not comment_tool.css_comment_left(html) and "--bg:#0f1214;" in html   # CSS 주석 제거, 스타일 값은 그대로
    assert (out / "agent" / "tools.schema.json").read_bytes() == (ROOT / "services" / "agent" / "tools.schema.json").read_bytes()
    assert comment_tool.cmd_verify_stripped(out) == []


def test_strip_removes_css_comments_only_inside_style():
    """회귀(다크 테마 도입 때 발견): <style> 안 CSS 주석이 PROD 에 남던 결함. 스크립트 안의 '/*' 문자열은 건드리지 않는다."""
    html = "<style>\n  a { color:red; } /* 설명 */\n</style><script>const s = '/* 데이터 */';</script>"
    out = comment_tool.strip_html_comments(html)
    assert "설명" not in out and "a { color:red; }" in out and "'/* 데이터 */'" in out
    assert not comment_tool.css_comment_left(out) and comment_tool.css_comment_left(html)
