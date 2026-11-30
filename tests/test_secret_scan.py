"""secret_scan 시험: 탐지 규칙·${ENV} 오탐 없음·저장소 무시크릿.

secret_scan: detects planted secrets (built at runtime, never stored) and the repo is clean."""
from _helpers import AUTOMATION, ROOT, load

scanner = load(AUTOMATION / "secret_scan.py")


def test_detects_planted_secrets(tmp_path):
    fake_key = "AKIA" + "Z" * 16
    fake_url = "postgresql://reader:" + "s3cr3tpw" + "@db.example.com:5432/realfield"
    (tmp_path / "config.py").write_text(f'KEY = "{fake_key}"\nURL = "{fake_url}"\n', encoding="utf-8")
    rules = {f["rule"] for f in scanner.scan(tmp_path)}
    assert {"aws-access-key", "url-with-password"} <= rules


def test_env_expansion_is_not_a_secret(tmp_path):
    (tmp_path / ".mcp.json").write_text('{"args": ["${PG_URL}"], "url": "postgresql://${PG_USER}:${PG_PASS}@h/db"}',
                                        encoding="utf-8")
    assert scanner.scan(tmp_path) == []


def test_repo_has_no_secrets():
    assert scanner.scan(ROOT) == []
