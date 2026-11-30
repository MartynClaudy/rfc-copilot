"""PreToolUse 훅 시험: 차단 = exit 2(stderr 를 모델에 전달), 확인 = ask JSON.

PreToolUse hooks: block = exit 2 (stderr to model), confirm = JSON permissionDecision "ask"."""
import json

from _helpers import HOOKS, run_hook

GUARD = HOOKS / "guard_destructive.py"
SECRET = HOOKS / "pre_commit_secret_scan.py"


def bash(cmd):
    return {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": cmd}}


def test_blocks_rm_rf_with_exit_2():
    proc = run_hook(GUARD, bash("rm -rf ./data"))
    assert proc.returncode == 2
    assert "BLOCKED" in proc.stderr


def test_blocks_destructive_sql_in_bash_and_mcp():
    for cmd in ['psql "$PG_URL" -c "DROP TABLE silver_transactions"',
                'sqlite3 lab.db "TRUNCATE trades"',
                'psql -c "ALTER TABLE t DROP COLUMN x"',
                'sqlite3 lab.db "DELETE FROM trades"']:
        assert run_hook(GUARD, bash(cmd)).returncode == 2, cmd
    mcp = {"tool_name": "mcp__postgres__query", "tool_input": {"sql": "drop table gold_market_stats"}}
    assert run_hook(GUARD, mcp).returncode == 2


def test_allows_safe_commands():
    for cmd in ["python proof/run_proof.py", "git status",
                'sqlite3 lab.db "DELETE FROM trades WHERE id = 3"',
                'psql -c "SELECT * FROM silver_transactions LIMIT 5"']:
        proc = run_hook(GUARD, bash(cmd))
        assert proc.returncode == 0 and proc.stdout.strip() == "", cmd


def test_git_push_requires_user_confirmation():
    proc = run_hook(GUARD, bash("git push origin main"))
    assert proc.returncode == 0
    out = json.loads(proc.stdout)["hookSpecificOutput"]
    assert out["hookEventName"] == "PreToolUse" and out["permissionDecision"] == "ask"


def test_force_push_is_blocked_not_asked():
    assert run_hook(GUARD, bash("git push --force origin main")).returncode == 2


def test_invalid_hook_input_fails_closed():
    import subprocess, sys
    proc = subprocess.run([sys.executable, str(GUARD)], input="not json", capture_output=True, text=True)
    assert proc.returncode == 2


def test_secret_hook_ignores_non_commit_and_passes_clean_repo():
    assert run_hook(SECRET, bash("ls")).returncode == 0
    assert run_hook(SECRET, bash('git commit -m "x"')).returncode == 0  # repo is clean
