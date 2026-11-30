"""chat-api 시험(chat_feature_spec AC-32·33·38) — 실제 HTTP 서버를 띄워 왕복한다."""
import datetime as dt
import json
import sys
import threading
import time
import urllib.request

from _helpers import ROOT

sys.path.insert(0, str(ROOT))
from services.api import server  # noqa: E402

TODAY = dt.date(2026, 11, 30)


def _serve():
    httpd = server.build_server("127.0.0.1", 0, today=TODAY)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def _sse(base, message):
    req = urllib.request.Request(base + "/v1/chat/stream", method="POST",
                                 data=json.dumps({"session_id": "s1", "message": message}).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    start = time.perf_counter()
    events, first_token = [], None
    with urllib.request.urlopen(req, timeout=10) as resp:
        assert resp.headers["Content-Type"].startswith("text/event-stream")
        name = None
        for raw in resp:
            line = raw.decode("utf-8").rstrip("\n")
            if line.startswith("event: "):
                name = line[7:]
            elif line.startswith("data: "):
                events.append((name, json.loads(line[6:])))
                if name == "token" and first_token is None:
                    first_token = time.perf_counter() - start
    return events, first_token


def test_ac32_first_token_within_2_seconds():
    httpd, base = _serve()
    try:
        events, first_token = _sse(base, "개포동 30평대 요즘 매매가 알려줘")
        assert first_token is not None and first_token < 2.0, first_token
    finally:
        httpd.shutdown()


def test_ac33_sse_order_and_done_citation():
    httpd, base = _serve()
    try:
        events, _ = _sse(base, "개포동 30평대 요즘 매매가 알려줘")
        names = [n for n, _ in events]
        # (tool_start tool_result)* token* (done | error) — 정확히 1개의 종료 이벤트
        i = 0
        while i + 1 < len(names) and names[i] == "tool_start" and names[i + 1] == "tool_result":
            i += 2
        while i < len(names) and names[i] == "token":
            i += 1
        assert names[i:] in (["done"], ["error"]), names
        assert names[-1] == "done", events[-1]
        done = events[-1][1]
        assert len(done["citations"]) >= 1 and done["citations"][0]["source"]
        assert set(done["versions"]) >= {"spec", "agent", "prompt", "model", "build"}
        text = "".join(d["text"] for n, d in events if n == "token")
        assert "25억 원" in text and "출처:" in text
    finally:
        httpd.shutdown()


def test_ac33_numbers_require_citation_and_no_number_answers_may_have_none():
    """개정 AC-33: 금액·건수가 있는 done 은 근거 ≥ 1, 숫자가 없는 답(되묻기·안내)은 근거 0개 허용."""
    sys.path.insert(0, str(ROOT))
    from services.facts.verify import has_numbers  # noqa: E402
    httpd, base = _serve()
    try:
        questions = ["개포동 30평대 요즘 매매가 알려줘", "은평구 신사동 요즘 매매가 알려줘",
                     "신사동 요즘 매매가 알려줘", "오늘 서울 날씨 어때?"]
        seen_zero = False
        for q in questions:
            events, _ = _sse(base, q)
            name, data = events[-1]
            assert name == "done", (q, events[-1])
            text = "".join(d["text"] for n, d in events if n == "token")
            if has_numbers(text):
                assert len(data["citations"]) >= 1, (q, text)
            else:
                assert data["citations"] == [], (q, data["citations"])
                seen_zero = True
        assert seen_zero, "숫자 없는 답 사례가 시험에 없습니다"
    finally:
        httpd.shutdown()


def test_ac33_blocked_answer_ends_with_single_error_event():
    httpd, base = _serve()
    try:
        events, _ = _sse(base, "")
        assert [n for n, _ in events] == ["error"] and events[0][1]["code"] == "invalid_request"
    finally:
        httpd.shutdown()


def test_ac38_healthz_200_within_1_second():
    httpd, base = _serve()
    try:
        start = time.perf_counter()
        with urllib.request.urlopen(base + "/v1/healthz", timeout=2) as resp:
            assert resp.status == 200 and json.loads(resp.read())["status"] == "ok"
        assert time.perf_counter() - start < 1.0
    finally:
        httpd.shutdown()


def test_chat_page_is_served():
    httpd, base = _serve()
    try:
        with urllib.request.urlopen(base + "/", timeout=2) as resp:
            html = resp.read().decode("utf-8")
        assert "RealField Copilot" in html and "/v1/chat/stream" in html
    finally:
        httpd.shutdown()
