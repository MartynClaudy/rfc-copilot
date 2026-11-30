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
    (r"\brm\s+-(?:[a-zA-Z]*r[a-zA-Z]*f|[a-zA-Z]*f[a-zA-Z]*r)\b", "rm -rf is blocked; delete specific files explicitly"),
    (r"\bdrop\s+(?:table|database|schema|index|view)\b", "DROP is blocked; write a reviewed migration instead"),
    (r"\btruncate\b", "TRUNCATE is blocked"),
    (r"\balter\s+table\b[^;]*\bdrop\b", "ALTER TABLE ... DROP is blocked"),
    (r"\bdelete\s+from\s+[\w.\"]+\s*(?:;|$|\"|')", "DELETE without WHERE is blocked"),
    (r"\bgit\s+push\b[^;&|]*(?:--force\b|\s-f\b)", "force push is blocked"),
]
ASK_RULES = [
    (r"\bgit\s+push\b", "git push changes the shared remote"),
    (r"\b(?:az\s+group\s+delete|azd\s+down)\b", "deletes cloud resources"),
    (r"\bkubectl\s+delete\b", "deletes cluster resources"),
    (r"\bterraform\s+destroy\b", "destroys infrastructure"),
]


def extract_text(payload: dict) -> str:
    tool_input = payload.get("tool_input") or {}
    if payload.get("tool_name") == "Bash":
        return str(tool_input.get("command", ""))
    # MCP tools (e.g. mcp__postgres__query): inspect every string argument
    return " ".join(str(v) for v in tool_input.values() if isinstance(v, str))


def decide(payload: dict) -> tuple[str, str]:
    """Return ("block" | "ask" | "allow", reason)."""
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
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        print("guard_destructive: invalid hook input", file=sys.stderr)
        return 2  # fail closed
    decision, reason = decide(payload)
    if decision == "block":
        print(f"BLOCKED by guard_destructive: {reason}", file=sys.stderr)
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
