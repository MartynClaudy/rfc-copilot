"""PreToolUse 훅 — git commit 직전에 secret_scan 을 실행해 시크릿이 있으면 차단한다.

PreToolUse hook - run secret_scan before any `git commit` (safety rule 4).

Blocks (exit 2) when a secret-looking value is found in the project tree.
Other Bash commands pass through untouched (exit 0).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / "sdd" / "99_toolchain" / "01_automation"))

import secret_scan  # noqa: E402


def main() -> int:
    """git commit 명령일 때만 저장소를 검사하고, 시크릿이 보이면 exit 2 로 막는다."""
    secret_scan.use_utf8_console()
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        return 0
    command = str((payload.get("tool_input") or {}).get("command", ""))
    if not re.search(r"\bgit\s+commit\b", command):
        return 0
    findings = secret_scan.scan(PROJECT)
    if findings:
        where = ", ".join(f"{f['file']}:{f['line']}" for f in findings[:5])
        print(f"BLOCKED(차단): 시크릿으로 보이는 값이 있습니다 ({where}). 환경변수나 Key Vault로 옮기세요.",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
