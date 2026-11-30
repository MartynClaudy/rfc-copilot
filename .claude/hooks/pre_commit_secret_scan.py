"""PreToolUse hook - run secret_scan before any `git commit` (safety rule 4).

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
        print(f"BLOCKED: possible secrets found ({where}). Move them to env vars / Key Vault.",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
