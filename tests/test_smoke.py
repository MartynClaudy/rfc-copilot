"""스모크(verify_dev, RG-09) 시험 — 로컬 서버를 대상으로 리허설하고, URL 이 없으면 NOT RUN(exit 2)인지 확인한다."""
import datetime as dt
import subprocess
import sys
import threading

from _helpers import ROOT, load

sys.path.insert(0, str(ROOT))
from services.api import server  # noqa: E402

smoke = load(ROOT / "proof" / "smoke_dev.py", "smoke_dev")


def test_smoke_rehearsal_against_local_server_passes_rg09():
    httpd = server.build_server("127.0.0.1", 0, today=dt.date(2026, 11, 30))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        r = smoke.check(f"http://127.0.0.1:{httpd.server_address[1]}")
        assert r["status"] == "PASS", r
        assert [c["name"] for c in r["checks"]] == ["healthz", "first_event", "terminal_event"]
    finally:
        httpd.shutdown()


def test_smoke_unreachable_target_fails_not_skips():
    r = smoke.check("http://127.0.0.1:9", timeout=1.0)            # 닫힌 포트
    assert r["status"] == "FAIL"


def test_smoke_without_url_is_not_run_exit_2():
    env = {"PATH": "", "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", "")}
    proc = subprocess.run([sys.executable, str(ROOT / "proof" / "smoke_dev.py"), "--url", ""],
                          capture_output=True, env=env)
    assert proc.returncode == 2 and "NOT RUN" in proc.stdout.decode("utf-8")
