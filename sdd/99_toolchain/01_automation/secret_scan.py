"""secret_scan — 커밋 전에 시크릿으로 보이는 값을 찾는다(일치한 값은 출력하지 않음).

secret_scan - find committed secrets before they leave the machine.

Used by: .claude/hooks/pre_commit_secret_scan.py (PreToolUse on `git commit`),
tests/test_secret_scan.py, and lab sessions (w3-1 S2 gate).

Usage: python secret_scan.py [root]   -> exit 1 if anything is found.
The rules are intentionally simple and explainable; a real team should add
a dedicated scanner (gitleaks, GitHub secret scanning) in CI as well.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

RULES = {
    "aws-access-key": r"\bAKIA[0-9A-Z]{16}\b",
    "private-key": r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
    "anthropic-key": r"\bsk-ant-[A-Za-z0-9_\-]{20,}",
    "openai-style-key": r"\bsk-[A-Za-z0-9]{32,}\b",
    "azure-storage-key": r"AccountKey=[A-Za-z0-9+/=]{30,}",
    "url-with-password": r"\b(?:postgres(?:ql)?|mysql|mssql|redis|mongodb)://[^:\s/$]+:[^@\s$]{3,}@",
    "password-assignment": r"(?i)\b(?:password|passwd|pwd)\s*[:=]\s*[\"'][^\"'${}\s]{6,}[\"']",
}
SKIP_DIRS = {".git", "tmp", "__pycache__", "node_modules", ".venv", "venv"}
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip", ".db", ".sqlite", ".pyc"}
COMPILED = {name: re.compile(p) for name, p in RULES.items()}


def use_utf8_console() -> None:
    """표준 출력·오류를 UTF-8로 고정한다(한글 출력 기본, cp949 콘솔에서도 깨지지 않게)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def scan_text(text: str) -> list[tuple[int, str]]:
    """텍스트에서 규칙에 걸린 (줄 번호, 규칙 이름) 목록을 돌려준다."""
    hits = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for name, rx in COMPILED.items():
            if rx.search(line):
                hits.append((lineno, name))
    return hits


def scan(root: Path) -> list[dict]:
    """root 아래 텍스트 파일을 모두 검사해 발견 목록을 돌려준다(값 자체는 담지 않음)."""
    findings = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() in SKIP_SUFFIXES:
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for lineno, rule in scan_text(text):
            findings.append({"file": path.relative_to(root).as_posix(), "line": lineno, "rule": rule})
    return findings


def main(argv=None) -> int:
    """명령행 진입점: 발견이 있으면 1 을 돌려준다."""
    argv = sys.argv[1:] if argv is None else argv
    use_utf8_console()
    root = Path(argv[0] if argv else ".").resolve()
    findings = scan(root)
    for f in findings:  # never print the matched value itself
        print(f"SECRET? {f['file']}:{f['line']} [{f['rule']}]")
    print(f"secret_scan: {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
