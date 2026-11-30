"""알림 구독·워커 시험(chat_feature_spec AC-52·53) — 가격 변동 알림의 수치는 deal_facts 결과와 같아야 한다."""
import datetime as dt
import json
import sys
import threading
import urllib.error
import urllib.request

from _helpers import ROOT

sys.path.insert(0, str(ROOT))
from services.alert import alerts  # noqa: E402
from services.api import server  # noqa: E402
from services.facts.store import DealStore, load_fixtures  # noqa: E402

TODAY = dt.date(2026, 11, 30)


def _store():
    s = DealStore(":memory:")
    load_fixtures(s, ROOT / "evals" / "fixtures" / "molit")
    return s


def _post(base, body):
    req = urllib.request.Request(base + "/v1/alerts/subscriptions", method="POST",
                                 data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=3) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_ac52_subscription_201_and_invalid_region_400():
    httpd = server.build_server("127.0.0.1", 0, today=TODAY)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        status, body = _post(base, {"lawd_cd": "11680", "threshold_pct": 5})
        assert status == 201 and body["subscription_id"] and body["region"] == "서울 강남구"
        for bad in ({"lawd_cd": "1168", "threshold_pct": 5}, {"lawd_cd": "abcde"}, {"lawd_cd": "11680", "threshold_pct": -1}):
            status, body = _post(base, bad)
            assert status == 400 and body["code"] == "invalid_request", (bad, body)
    finally:
        httpd.shutdown()


def test_ac53_threshold_crossing_creates_exactly_one_alert_with_deal_facts_values():
    store = _store()
    subs = alerts.AlertStore()
    sub = subs.subscribe("11680", threshold_pct=5)
    found = alerts.check_alerts(store, subs, TODAY)
    assert len(found) == 1 and found[0]["subscription_id"] == sub.subscription_id
    a = found[0]
    before = store.deal_facts(lawd_cd="11680", ym_from="202610", ym_to="202610")["median_won"]
    after = store.deal_facts(lawd_cd="11680", ym_from="202611", ym_to="202611")["median_won"]
    assert (a["before_won"], a["after_won"]) == (before, after) == (2750000000, 2500000000)
    assert a["change_pct"] == -9.1 and a["months"] == ["202610", "202611"]
    assert "27억 5,000만 원" in a["message"] and "25억 원" in a["message"]


def test_ac53_below_threshold_creates_no_alert_and_no_data_month_is_skipped():
    store = _store()
    subs = alerts.AlertStore()
    subs.subscribe("11680", threshold_pct=10)            # 변동 -9.1% < 10%
    subs.subscribe("11650", threshold_pct=1)             # 서초구 — 데이터 없음
    assert alerts.check_alerts(store, subs, TODAY) == []
