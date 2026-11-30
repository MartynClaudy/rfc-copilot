"""PreToolUse hook - deterministic guard for destructive commands and SQL.

Claude Code hook protocol (code.claude.com/docs/en/hooks):
  * stdin  : JSON with tool_name and tool_input (Bash -> tool_input.command)
  * exit 0 : allow (normal permission flow continues)
  * exit 2 : BLOCK - stderr is fed back to the model as the reason
  * exit 0 + JSON {"hookSpecificOutput": {"permissionDecision": "ask"}} : force a user prompt
  NOTE: exit 1 is a *non-blocking* error in Claude Code. Never use exit 1 to enforce policy.

"보장하려면 hooks/deny, 권하려면 CLAUDE.md" - this file is the "보장" part.
"""
from __future__ import annotations

import json
import re
import sys

BLOCK_RULES = [
    (r"\brm\s+-(?:[a-zA-Z]*r[a-zA-Z]*f|[a-zA-Z]*f[a-zA-Z]*r)\b", "rm -rf 는 차단됩니다. 지울 파일을 하나씩 지정하세요"),
    (r"\bdrop\s+(?:table|database|schema|index|view)\b", "DROP 은 차단됩니다. 리뷰를 거친 마이그레이션 파일로 작성하세요"),
    (r"\btruncate\b", "TRUNCATE 는 차단됩니다"),
    (r"\balter\s+table\b[^;]*\bdrop\b", "ALTER TABLE ... DROP 은 차단됩니다"),
    (r"\bdelete\s+from\s+[\w.\"]+\s*(?:;|$|\"|')", "WHERE 없는 DELETE 는 차단됩니다"),
    (r"\bgit\s+push\b[^;&|]*(?:--force\b|\s-f\b)", "강제 push 는 차단됩니다"),
]
ASK_RULES = [
    (r"\bgit\s+push\b", "git push 는 공유 원격 저장소를 바꿉니다"),
    (r"\b(?:az\s+group\s+delete|azd\s+down)\b", "클라우드 리소스를 삭제합니다"),
    (r"\bkubectl\s+delete\b", "클러스터 리소스를 삭제합니다"),
    (r"\bterraform\s+destroy\b", "인프라를 삭제합니다"),
]


def use_utf8_console() -> None:
    """표준 출력·오류를 UTF-8로 고정한다(한글 출력 기본, cp949 콘솔에서도 깨지지 않게)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def extract_text(payload: dict) -> str:
    """훅 입력에서 검사할 텍스트(Bash 명령 또는 MCP 도구의 문자열 인자)를 뽑는다."""
    tool_input = payload.get("tool_input") or {}
    if payload.get("tool_name") == "Bash":
        return str(tool_input.get("command", ""))
    # MCP tools (e.g. mcp__postgres__query): inspect every string argument
    return " ".join(str(v) for v in tool_input.values() if isinstance(v, str))


def decide(payload: dict) -> tuple[str, str]:
    """차단(block)·확인(ask)·허용(allow) 중 하나와 사유를 돌려준다."""
    text = extract_text(payload)
    low = text.lower()
    for pattern, reason in BLOCK_RULES:
        if re.search(pattern, low, re.MULTILINE):
            return "block", reason
    for pattern, reason in ASK_RULES:
        if re.search(pattern, low):
            return "ask", reason
    return "allow", ""


def main() -> int:
    """훅 진입점: 차단이면 exit 2(사유는 stderr 로 모델에 전달), 확인이면 ask JSON 을 출력한다."""
    use_utf8_console()
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        print("BLOCKED guard_destructive: 훅 입력(JSON)을 읽을 수 없어 차단합니다", file=sys.stderr)
        return 2  # fail closed
    decision, reason = decide(payload)
    if decision == "block":
        print(f"BLOCKED guard_destructive(차단): {reason}", file=sys.stderr)
        return 2
    if decision == "ask":
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": f"guard_destructive: {reason}",
        }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
