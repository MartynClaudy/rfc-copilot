"""verify_dev — DEV 에 배포된 환경을 대상으로 한 스모크 판정(GET /healthz 만).

verify_dev - smoke test against the deployed DEV environment.

Requires DEV_BASE_URL (e.g. https://<app>.azurewebsites.net). It only issues
GET requests (/healthz). Without DEV_BASE_URL it reports NOT RUN and exits 2,
so a missing deployment can never be mistaken for a pass.
"""
from __future__ import annotations

import os
import sys
import urllib.request


def main() -> int:
    """DEV_BASE_URL 의 /healthz 에 GET 을 보내 판정한다. URL 이 없으면 NOT RUN(exit 2)."""
    base = os.environ.get("DEV_BASE_URL", "").rstrip("/")
    if not base:
        print("NOT RUN: DEV_BASE_URL is not set (no DEV deployment to verify)")
        return 2
    url = f"{base}/healthz"
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            code = resp.status
    except Exception as exc:  # network errors are failures, not skips
        print(f"FAIL: GET {url} -> {type(exc).__name__}: {exc}")
        return 1
    print(f"{'PASS' if code == 200 else 'FAIL'}: GET {url} -> {code}")
    return 0 if code == 200 else 1


if __name__ == "__main__":
    sys.exit(main())
