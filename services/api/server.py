"""chat-api 로컬 서버(RC-02) — 표준 라이브러리 HTTP 서버로 SSE 를 낸다(05_api 계약, PPT 65장).

엔드포인트: GET / (채팅 화면) · GET /v1/healthz · GET /v1/readyz · GET /v1/guide(구별 법정동 가이드) · POST /v1/chat/stream
· POST /v1/alerts/subscriptions(201) · GET /v1/alerts(알림 워커 실행 결과 — 로컬은 요청 시 계산)
채팅은 대화 계층(services/agent/conversation.py)을 거친다: 세션 기억·상담원 이관(GR-19)·지역 비교 보고서.
SSE 순서: (tool_start tool_result)* token* (done | error). done 에 citations ≥ 1 · usage · versions.
핸들러 로직(handle_chat)은 프레임워크와 무관한 함수로 두어, 운영 이식 때 FastAPI 어댑터만 붙인다.

실행: python -m services.api.server --port 8787 [--today 2026-11-30]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

from services.agent import guide, loop
from services.agent.conversation import Conversation
from services.alert import alerts
from services.agent.fake_model import FakeModel
from services.facts.lookback import Lookback
from services.facts.stats import StatStore
from services.facts.store import DealStore, load_fixtures
from services.ingest import press, rone
from services.ingest.collector import Collector
from services.rag.cards import cards_from_stats, cards_from_store
from services.report.orchestrator import ReportOrchestrator
from services.rag.region import RegionIndex
from services.rag.retriever import Retriever

ROOT = Path(__file__).resolve().parents[2]
WEB_INDEX = ROOT / "services" / "web" / "index.html"
FIXTURES = ROOT / "evals" / "fixtures" / "molit"
PRESS_FIXTURES = ROOT / "evals" / "fixtures" / "press"
RONE_FIXTURES = ROOT / "evals" / "fixtures" / "rone"


def _build_version() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True, timeout=5).stdout.strip() or "dev"
    except (OSError, subprocess.SubprocessError):
        return "dev"


VERSIONS = {"spec": "rfc-spec@P1-S3", "agent": "AGT-01@0.1.0", "prompt": "chat-agent@0.1.0",
            "model": FakeModel.name, "build": _build_version()}


def _chunks(text: str, size: int = 24) -> list[str]:
    """답변을 토큰 이벤트 단위로 나눈다(줄바꿈은 보존)."""
    return [text[i:i + size] for i in range(0, len(text), size)]


def handle_chat(body: dict, conv: Conversation, send: Callable[[str, dict], None]) -> None:
    """채팅 요청 1건을 처리하며 SSE 이벤트를 send(event, data) 로 순서대로 보낸다. 종료 이벤트는 정확히 1개."""
    start = time.perf_counter()
    trace_id = uuid.uuid4().hex[:16]
    message = str(body.get("message", "")).strip()
    if not message:
        send("error", loop.structured_error("invalid_request", "질문이 비어 있습니다", "질문을 입력해 주세요", trace_id))
        return

    def on_event(e: dict) -> None:
        """루프의 도구 이벤트를 SSE 로 그대로 내보낸다."""
        name = e.pop("event")
        send(name, e)

    session_id = str(body.get("session_id") or "anonymous")[:64]
    result = conv.ask(session_id, message, on_event=on_event)
    if result.status != "done":
        send("error", result.error)
        return
    ttft_ms = None
    for piece in _chunks(result.text):
        if ttft_ms is None:
            ttft_ms = round((time.perf_counter() - start) * 1000, 1)
        send("token", {"text": piece})
    send("done", {"citations": result.citations, "trace_id": trace_id,
                  "usage": {"ttft_ms": ttft_ms, "iterations": result.iterations}, "versions": VERSIONS})


def start_live_trades(store: DealStore, today: dt.date, collector=None) -> tuple[threading.Thread, dict]:
    """실거래 실데이터를 백그라운드로 수집한다(서울 25개 구 × 최근 3개월, 결정 X13). 상태는 건수·코드만(키·URL 없음)."""
    from services.agent.decompose import recent_window, sgg_table
    ym_from, ym_to = recent_window(today)
    months, ym = [], ym_from
    while ym <= ym_to:
        months.append(ym)
        y, m = int(ym[:4]), int(ym[4:]) + 1
        ym = f"{y + (m > 12):04d}{(m - 1) % 12 + 1:02d}"
    targets = [(cd, m) for cd in sorted(sgg_table()) if cd.startswith("11") for m in months]
    state = {"mode": "live", "sync_state": "syncing", "summary": {}}
    col = collector or Collector()

    def run():
        """수집 1회 — 끝난 (구, 월)은 수집 기록에 남겨 역산 조회가 다시 부르지 않게 한다."""
        rep = col.sync(store, targets, kind="trade")
        failed = {(a, b) for a, b, *_ in rep.failed}
        for t in targets:
            if t not in failed and not rep.stopped:
                store.mark_collected(*t)
        state["summary"] = {"rows": rep.rows, "calls": rep.calls, "targets": len(targets), "failed": len(rep.failed),
                            "stopped": rep.stopped, "stop_code": rep.stop_code, "period": f"{ym_from}~{ym_to}"}
        state["sync_state"] = "ready" if rep.rows and not rep.stopped else "failed"

    t = threading.Thread(target=run, name="molit-sync", daemon=True)
    t.start()
    return t, state


def start_live_stats(stats: StatStore, today: dt.date, collector=None) -> threading.Thread:
    """R-ONE 실데이터를 백그라운드로 수집한다(전국·서울·서울 25개 구, 최근 13개월). 끝나기 전에는 지수 소스가 꺼져 있다(AC-63).
    결과는 건수·코드만 남긴다(키·URL 없음). collector 는 시험에서 바꿔 끼운다."""
    stats.mode, stats.sync_state = "live", "syncing"
    y, m = today.year, today.month
    idx = y * 12 + (m - 1) - 12
    ym_from, ym_to = f"{idx // 12:04d}{idx % 12 + 1:02d}", f"{y:04d}{m:02d}"

    def run():
        """수집 1회."""
        rep = (collector or rone.RoneCollector()).sync_scope(stats, "apt_trade_index", ym_from, ym_to, fetched=today)
        stats.sync_summary = {"rows": rep.rows, "calls": rep.calls, "failed": len(rep.failed),
                              "no_data": len(rep.no_data), "stopped": rep.stopped, "stop_code": rep.stop_code,
                              "period": f"{ym_from}~{ym_to}"}
        stats.sync_state = "ready" if rep.rows and not rep.stopped else "failed"

    t = threading.Thread(target=run, name="rone-sync", daemon=True)
    t.start()
    return t


def build_server(host: str = "127.0.0.1", port: int = 8787, today: dt.date | None = None,
                 store: DealStore | None = None) -> ThreadingHTTPServer:
    """서버를 만든다(시작은 호출 측). 저장소를 주지 않으면 시험용 가상 픽스처를 메모리에 적재한다."""
    today = today or dt.date.today()
    fixture_mode = store is None
    trades_state = {"mode": "external" if store is not None else "fixture"}
    live_trades = fixture_mode and bool(os.environ.get("DATA_GO_KR_API_KEY"))
    if store is None:
        store = DealStore(":memory:")
        if live_trades:                                   # 실거래 키가 있으면 실데이터만(가상 픽스처와 섞지 않음 — X13)
            _, trades_state = start_live_trades(store, today)
        else:
            load_fixtures(store, FIXTURES)
    lookback = Lookback(store, Collector() if live_trades else None)   # 0건이면 마지막 거래 역산(AC-64)
    stats = StatStore(store)                              # R-ONE 지수(결정 X12)
    if os.environ.get("RONE_API_KEY"):                    # 키가 있으면 실데이터(DEV: Key Vault 참조 앱 설정)
        start_live_stats(stats, today)
    elif fixture_mode:                                    # 키가 없으면 로컬 시연용 가상 픽스처
        stats.load_fixtures(RONE_FIXTURES, fetched=today)
    press_index = press.PressIndex()                      # 정책브리핑 제1유형 보도자료(로컬은 시험용 가상 픽스처)
    press_index.sync(press.load_fixture_pages(PRESS_FIXTURES),
                     dt.datetime.combine(today, dt.time(6, 0)))
    conv = Conversation(store=store, today=today,
                        retriever=Retriever(cards_from_store(store, today) + press_index.cards()
                                            + cards_from_stats(stats, today)),
                        reporter=ReportOrchestrator(store, today), stats=stats, lookback=lookback)
    subs = alerts.AlertStore()
    region_index = RegionIndex.load()

    class Handler(BaseHTTPRequestHandler):
        """요청 처리기. 응답마다 X-Request-Id 를 붙인다."""

        def log_message(self, fmt, *args):  # noqa: D401 - 기본 접근 로그 끔(요청 본문·질의 로그 금지)
            """접근 로그를 남기지 않는다(질문 원문이 로그에 남지 않게)."""

        def _json(self, status: int, payload: dict) -> None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("X-Request-Id", uuid.uuid4().hex[:16])
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            """화면·헬스·준비 상태."""
            path = self.path.split("?", 1)[0]
            if path == "/v1/healthz":
                return self._json(200, {"status": "ok"})
            if path == "/v1/alerts":
                return self._json(200, {"alerts": alerts.check_alerts(store, subs, today, region_index),
                                        "subscriptions": len(subs.all())})
            if path == "/v1/guide":
                return self._json(200, guide.build_guide(store, today))
            if path == "/v1/readyz":
                return self._json(200, {"status": "ready", "trades": store.count(), "trades_state": trades_state,
                                        "stats": stats.status()})
            if path in ("/", "/index.html"):
                data = WEB_INDEX.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self._json(404, {"code": "not_found", "message": "없는 경로입니다"})

        def do_POST(self) -> None:  # noqa: N802
            """POST /v1/chat/stream — SSE 응답."""
            path = self.path.split("?", 1)[0]
            try:
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, json.JSONDecodeError):
                body = {}
            if path == "/v1/alerts/subscriptions":
                try:
                    sub = subs.subscribe(body.get("lawd_cd"), body.get("threshold_pct", 5), body.get("channel", "ui"))
                except ValueError as exc:
                    return self._json(400, loop.structured_error("invalid_request", str(exc),
                                                                 "시군구 코드 5자리와 0보다 큰 변동 기준(%)을 보내 주세요",
                                                                 uuid.uuid4().hex[:16]))
                return self._json(201, {"subscription_id": sub.subscription_id, "lawd_cd": sub.lawd_cd,
                                        "region": region_index.label(sub.lawd_cd), "threshold_pct": sub.threshold_pct})
            if path != "/v1/chat/stream":
                return self._json(404, {"code": "not_found", "message": "없는 경로입니다"})
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Request-Id", uuid.uuid4().hex[:16])
            self.end_headers()

            def send(event: str, data: dict) -> None:
                """SSE 이벤트 1건을 쓰고 바로 내보낸다(버퍼링 없이)."""
                payload = json.dumps(data, ensure_ascii=False)
                self.wfile.write(f"event: {event}\ndata: {payload}\n\n".encode("utf-8"))
                self.wfile.flush()

            handle_chat(body, conv, send)

    return ThreadingHTTPServer((host, port), Handler)


def main(argv=None) -> int:
    """명령행 진입점: 로컬 서버를 띄운다(시험용 가상 데이터)."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--today", help="기준일 YYYY-MM-DD(기본: 오늘)")
    a = ap.parse_args(argv)
    today = dt.date.fromisoformat(a.today) if a.today else None
    httpd = build_server(a.host, a.port, today=today)
    print(f"RFC chat-api 로컬 서버: http://{a.host}:{httpd.server_address[1]}  (시험용 가상 데이터)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
