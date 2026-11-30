"""출력 언어·인코딩 강제 시험 — .claude/rules/output-language.md 의 '보장' 부분.

- 모든 텍스트 파일: UTF-8 로 읽히고, BOM 이 없고, CRLF 가 없다.
- 하네스 설정: env 가 PYTHONUTF8·PYTHONIOENCODING·LANG 을 UTF-8 로 고정한다.
- 하네스 스크립트: 한글을 \\uXXXX 로 이스케이프하지 않고 UTF-8 그대로 출력한다.
"""
import json
import subprocess
import sys

from _helpers import AUTOMATION, HOOKS, ROOT, run_hook

TEXT_SUFFIXES = {".md", ".py", ".json", ".csv", ".txt", ".yml", ".yaml", ".toml", ".ps1", ".sh",
                 ".bicep", ".example", ".gitignore", ".gitattributes", ".editorconfig"}
SKIP_DIRS = {".git", "tmp", "__pycache__", ".venv", "venv", "node_modules"}


def _text_files():
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file() or any(part in SKIP_DIRS for part in p.relative_to(ROOT).parts):
            continue
        if p.suffix.lower() in TEXT_SUFFIXES or p.name in TEXT_SUFFIXES:
            yield p


def test_text_files_are_utf8_without_bom_and_lf():
    bad = []
    for p in _text_files():
        raw = p.read_bytes()
        rel = p.relative_to(ROOT).as_posix()
        if raw.startswith(b"\xef\xbb\xbf"):
            bad.append(f"{rel}: BOM")
        try:
            raw.decode("utf-8")
        except UnicodeDecodeError:
            bad.append(f"{rel}: UTF-8 아님")
        if b"\r\n" in raw:
            bad.append(f"{rel}: CRLF")
    assert not bad, bad


def test_settings_env_pins_utf8_console():
    env = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["env"]
    assert env["PYTHONUTF8"] == "1"
    assert env["PYTHONIOENCODING"].lower() == "utf-8"
    assert env["LANG"].lower().endswith("utf-8")


def test_output_language_rule_is_loaded_and_korean_default():
    rule = (ROOT / ".claude" / "rules" / "output-language.md").read_text(encoding="utf-8")
    assert "기본 출력 언어는 한국어" in rule
    assert "output-language.md" in (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    attrs = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "eol=lf" in attrs
    assert "charset = utf-8" in (ROOT / ".editorconfig").read_text(encoding="utf-8")


def test_harness_scripts_print_korean_as_utf8_not_escaped(tmp_path):
    # doc_lint 가 실패 사유에 한글 파일명을 담아 출력할 때 \\uXXXX 가 아니라 한글 그대로 나와야 한다
    missing = tmp_path / "없는파일.md"
    proc = subprocess.run([sys.executable, str(AUTOMATION / "doc_lint.py"), "adr", str(missing)],
                          capture_output=True, env={"PATH": "", "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", "")})
    out = proc.stdout.decode("utf-8")
    assert "없는파일.md" in out and "\\u" not in out, out


def test_hook_block_message_is_korean_utf8():
    proc = run_hook(HOOKS / "guard_destructive.py", {"tool_name": "Bash", "tool_input": {"command": "rm -rf build"}})
    assert proc.returncode == 2
    assert "BLOCKED" in proc.stderr and "차단" in proc.stderr and "\\u" not in proc.stderr
