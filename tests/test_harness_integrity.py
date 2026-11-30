"""하네스 무결성 시험: 계약·settings·훅·에이전트·스킬·규칙·.mcp.json·SDD 진입점.

Harness integrity: the team harness files exist and enforce what the course promises."""
import json
import re
import subprocess
import sys

from _helpers import ROOT, frontmatter

PLANNING_SECTIONS = ["01_feature", "02_screen", "03_architecture", "04_data", "05_api",
                     "06_iac", "07_integration", "08_nonfunctional", "09_security", "10_test"]
TEMPLATES = ["ADR.md", "runbook.md", "verify.md", "todos.md", "ai_impact_assessment.md",
             "model_card.md", "origin_lineage.md", "data_contract.md"]


def test_contract_has_five_blocks_and_four_verbs():
    c = json.loads((ROOT / ".agentic-dev" / "contract.json").read_text(encoding="utf-8"))
    assert set(c) >= {"spec", "commands", "artifacts", "integrations", "notes"}
    assert set(c["commands"]) >= {"build", "proof", "deploy_dev", "verify_dev"}
    assert c["artifacts"]["proof_output"] == "tmp/proof-results.json"
    assert c["spec"]["planning_paths"] == ["sdd/01_planning"]


def test_contract_build_command_succeeds():
    c = json.loads((ROOT / ".agentic-dev" / "contract.json").read_text(encoding="utf-8"))
    args = c["commands"]["build"].split()
    assert args[0] == "python"
    proc = subprocess.run([sys.executable] + args[1:], cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr[-500:]


def test_settings_denies_env_and_disables_bypass():
    s = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    perms = s["permissions"]
    assert "Read(./.env*)" in perms["deny"]
    assert perms.get("defaultMode") in ("default", "plan")
    assert perms.get("disableBypassPermissionsMode") == "disable"
    assert any("rm -rf" in rule for rule in perms["deny"])


def test_settings_pretooluse_hooks_point_to_existing_scripts():
    s = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    entries = s["hooks"]["PreToolUse"]
    assert any(e["matcher"] == "Bash" for e in entries)
    for entry in entries:
        for hook in entry["hooks"]:
            m = re.search(r"\.claude/hooks/([\w.]+\.py)", hook["command"])
            assert m, hook["command"]
            assert (ROOT / ".claude" / "hooks" / m.group(1)).is_file(), m.group(1)


def test_agents_have_whitelisted_tools_and_safe_permission_mode():
    agents = sorted((ROOT / ".claude" / "agents").glob("*.md"))
    assert len(agents) >= 3
    for path in agents:
        fm = frontmatter(path)
        assert fm.get("name") == path.stem, path.name
        assert fm.get("description"), path.name
        tools = [t.strip() for t in fm.get("tools", "").split(",") if t.strip()]
        assert 1 <= len(tools) <= 6 and "*" not in tools, f"{path.name}: tools={tools}"
        assert fm.get("permissionMode") in ("default", "plan"), path.name


def test_smoke_skill_frontmatter():
    fm = frontmatter(ROOT / ".claude" / "skills" / "smoke" / "SKILL.md")
    assert fm["name"] == "smoke"
    assert fm.get("argument-hint")
    allowed = fm.get("allowed-tools", "")
    assert "Bash(curl" in allowed and "Edit" not in allowed and "Write" not in allowed
    # allowed-tools only PRE-APPROVES tools; exclusion needs disallowed-tools
    disallowed = fm.get("disallowed-tools", "")
    assert "Write" in disallowed and "Edit" in disallowed


def test_serving_rule_is_path_scoped():
    fm = frontmatter(ROOT / ".claude" / "rules" / "serving.md")
    assert "**/Dockerfile" in fm["paths"]
    assert any(p.startswith("services/") for p in fm["paths"])


def test_mcp_json_uses_env_expansion_only():
    text = (ROOT / ".mcp.json").read_text(encoding="utf-8")
    cfg = json.loads(text)
    pg = cfg["mcpServers"]["postgres"]
    assert "${PG_URL}" in pg["args"]
    # the server package is configurable (instructor picks a maintained community PostgreSQL MCP server);
    # the archived reference server must not be hard-wired
    assert "${PG_MCP_PACKAGE}" in pg["args"] and "server-postgres" not in text
    assert not re.search(r"://[^:\s/$]+:[^@\s$]+@", text), "credential in URL"
    assert not re.search(r"Bearer [A-Za-z0-9]", text), "literal bearer token"


def test_sdd_stages_have_entry_points():
    sdd = ROOT / "sdd"
    for stage in ["00_sources", "01_planning", "02_plan", "03_build", "04_verify", "05_operate",
                  "99_toolchain"]:
        assert (sdd / stage / "INDEX.md").is_file(), stage
    for i, sec in enumerate(PLANNING_SECTIONS):
        entry = "INDEX.md" if i < 4 else "README.md"
        assert (sdd / "01_planning" / sec / entry).is_file(), sec
    for sub in ["01_automation", "02_policies", "03_templates"]:
        assert (sdd / "99_toolchain" / sub / "README.md").is_file(), sub


def test_templates_present():
    folder = ROOT / "sdd" / "99_toolchain" / "03_templates"
    for name in TEMPLATES:
        assert (folder / name).is_file(), name


def test_claude_md_stays_short_and_points_to_enforcement():
    text = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    assert len(text.splitlines()) <= 200
    assert "settings.json" in text


def test_no_dated_or_versioned_copies_in_sdd():
    bad = [p.name for p in (ROOT / "sdd").rglob("*.md")
           if re.search(r"(_v\d+|\d{8}|_final|_old)\.md$", p.name, re.I)]
    assert not bad, bad
