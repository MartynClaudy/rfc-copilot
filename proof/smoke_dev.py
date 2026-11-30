"""verify_dev — 배포된 환경(DEV·STG 슬롯)의 스모크 판정(RG-09, PPT 22·60장).

판정 3가지(하나라도 실패면 exit 1):
  1) GET /v1/healthz → 200, 1초 이내
  2) POST /v1/chat/stream(가이드 예시 질문) → 첫 SSE 이벤트가 2초 이내(첫 이벤트 시간 < 2 s)
  3) SSE 가 종료 이벤트(done 또는 error) 정확히 1개로 끝난다
대상 URL 은 인자 --url 또는 환경변수 DEV_BASE_URL. 둘 다 없으면 NOT RUN(exit 2) — 배포가 없는데 통과로 오인되지 않게.
결과는 JSON(--json 경로, 기본 tmp/smoke-results.json)으로도 남긴다. 표준 라이브러리만 쓴다. 키·토큰을 쓰지 않는다.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUESTION = "개포동 30평대 요즘 매매가 알려줘"


def use_utf8_console() -> None:
    """표준 출력·오류를 UTF-8로 고정한다(한글 출력 기본)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def check(base: str, question: str = QUESTION, timeout: float = 15.0) -> dict:
    """스모크 3가지를 판정해 결과 사전을 돌려준다(예외 없이 실패로 기록)."""
    out: dict = {"base_url": base, "checks": []}

    def add(name, ok, detail):
        """판정 1건을 기록한다."""
        out["checks"].append({"name": name, "status": "PASS" if ok else "FAIL", "detail": detail})

    try:
        t0 = time.perf_counter()
        with urllib.request.urlopen(base + "/v1/healthz", timeout=timeout) as r:
            code, sec = r.status, time.perf_counter() - t0
        add("healthz", code == 200 and sec < 1.0, f"HTTP {code}, {sec:.3f}s (기준 200·1초 미만)")
    except Exception as exc:  # 네트워크 오류는 건너뛰기가 아니라 실패
        add("healthz", False, f"{type(exc).__name__}: {exc}")
    try:
        req = urllib.request.Request(base + "/v1/chat/stream", method="POST",
                                     data=json.dumps({"session_id": "smoke", "message": question}).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        t0 = time.perf_counter()
        first, names = None, []
        with urllib.request.urlopen(req, timeout=timeout) as r:
            for raw in r:
                line = raw.decode("utf-8").rstrip("\n")
                if line.startswith("event: "):
                    names.append(line[7:])
                    if first is None:
                        first = time.perf_counter() - t0
        add("first_event", first is not None and first < 2.0,
            f"첫 이벤트 {first:.3f}s (기준 2초 미만)" if first is not None else "이벤트 없음")
        ends = [n for n in names if n in ("done", "error")]
        add("terminal_event", len(ends) == 1 and names[-1] in ("done", "error"), f"이벤트 순서 {names}")
    except Exception as exc:
        add("first_event", False, f"{type(exc).__name__}: {exc}")
        add("terminal_event", False, "스트림을 받지 못함")
    out["status"] = "PASS" if all(c["status"] == "PASS" for c in out["checks"]) else "FAIL"
    return out


def main(argv=None) -> int:
    """명령행 진입점: URL 이 없으면 NOT RUN(exit 2), 판정 실패면 1."""
    use_utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=os.environ.get("DEV_BASE_URL", ""))
    ap.add_argument("--json", default=str(ROOT / "tmp" / "smoke-results.json"))
    a = ap.parse_args(argv)
    base = a.url.rstrip("/")
    if not base:
        print("NOT RUN: 대상 URL 이 없습니다(--url 또는 DEV_BASE_URL) — 배포가 없으면 통과로 보지 않습니다")
        return 2
    result = check(base)
    for c in result["checks"]:
        print(f"{c['status']:<5} {c['name']:<15} {c['detail']}")
    print(f"== {result['status']}: {base}")
    Path(a.json).parent.mkdir(parents=True, exist_ok=True)
    Path(a.json).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
