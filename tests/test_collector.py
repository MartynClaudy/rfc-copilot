"""실거래가 수집기 시험(ingest_feature_spec AC-6·7·10) — 네트워크는 가짜 fetch 로 주입한다(실제 API 호출 없음)."""
import datetime as dt
import logging
import sys

from _helpers import ROOT

sys.path.insert(0, str(ROOT))
from services.agent import loop  # noqa: E402
from services.agent.fake_model import FakeModel  # noqa: E402
from services.facts.store import DealStore  # noqa: E402
from services.ingest import collector  # noqa: E402

FIX = ROOT / "evals" / "fixtures" / "molit"
KEY = "TESTKEY-abcdef0123456789-SECRET"   # 시험용 가짜 키(실제 키 아님)


def _header(code, msg="X"):
    return f'<response><header><resultCode>{code}</resultCode><resultMsg>{msg}</resultMsg></header></response>'


class FakeApi:
    """요청을 기록하고 정해 둔 응답을 차례로 돌려주는 가짜 실거래가 API."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, host, path, params, timeout):
        self.calls.append({"host": host, "path": path, "params": dict(params)})
        r = self.responses.pop(0) if self.responses else _header("03", "NO_DATA")
        if isinstance(r, Exception):
            raise r
        return r


def _collector(api, budget=5000, raw_dir=None):
    return collector.Collector(fetch=api, service_key=KEY, sleep=lambda s: None, daily_budget=budget,
                               raw_dir=raw_dir)


def test_ac6_stop_codes_halt_sync_and_make_no_further_calls():
    for code in ("22", "20", "30", "31", "32"):
        api = FakeApi([_header(code, "LIMITED")])
        c = _collector(api)
        report = c.sync(DealStore(":memory:"), [("11680", "202611"), ("11650", "202611"), ("11710", "202611")])
        assert report.stopped and report.stop_code == code, (code, report)
        assert len(api.calls) == 1, (code, len(api.calls))      # 중단 후 추가 호출 0회


def test_ac6_transient_codes_retry_at_most_twice_then_fail_that_request():
    api = FakeApi([_header("04", "HTTP_ERROR")] * 5)
    c = _collector(api)
    report = c.sync(DealStore(":memory:"), [("11680", "202611")])
    assert len(api.calls) == 3 and not report.stopped            # 최초 1 + 재시도 2
    assert report.failed == [("11680", "202611", "04")]


def test_ac6_no_data_code_is_empty_not_error():
    api = FakeApi([_header("03", "NO_DATA")])
    report = _collector(api).sync(DealStore(":memory:"), [("11680", "202501")])
    assert report.rows == 0 and report.failed == [] and not report.stopped


def test_daily_budget_counts_retries_and_stops():
    api = FakeApi([_header("04")] * 10)
    report = _collector(api, budget=2).sync(DealStore(":memory:"), [("11680", "202611"), ("11650", "202611")])
    assert len(api.calls) == 2 and report.stopped and report.stop_code == "budget"


def test_host_is_pinned_and_pagination_follows_total_count():
    page = (FIX / "trade_11680_202610.xml").read_text(encoding="utf-8").replace("<totalCount>4</totalCount>",
                                                                                 "<totalCount>1004</totalCount>")
    api = FakeApi([page, (FIX / "trade_11680_202611.xml").read_text(encoding="utf-8")])
    store = DealStore(":memory:")
    report = _collector(api).sync(store, [("11680", "202610")])
    assert [c["params"]["pageNo"] for c in api.calls] == ["1", "2"]
    assert all(c["host"] == "apis.data.go.kr" for c in api.calls)
    assert api.calls[0]["path"].endswith("/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade")
    assert report.rows == 6 and store.count() == 6


def test_ac7_service_key_never_appears_in_errors_or_logs(tmp_path):
    records = []
    handler = logging.Handler()
    handler.emit = lambda rec: records.append(rec.getMessage())
    log = logging.getLogger("rfc.ingest")
    log.addHandler(handler)
    log.setLevel(logging.DEBUG)
    try:
        boom = OSError(f"connection reset while GET https://apis.data.go.kr/x?serviceKey={KEY}&LAWD_CD=11680")
        api = FakeApi([boom, boom, boom, _header("22", "LIMITED")])
        c = _collector(api, raw_dir=tmp_path)
        report = c.sync(DealStore(":memory:"), [("11680", "202611"), ("11650", "202611")])
        texts = records + [str(x) for x in report.failed] + [repr(report)] + [repr(e) for e in report.errors]
        assert texts, "로그·오류 기록이 하나도 없습니다"
        assert all(KEY not in t for t in texts), [t for t in texts if KEY in t]
        assert any("TEST****" in t for t in records), records   # 키는 앞 4자 + **** 로만
        for p in tmp_path.rglob("*"):
            if p.is_file():
                assert KEY not in p.read_text(encoding="utf-8")
    finally:
        log.removeHandler(handler)


def test_ac10_batch_id_flows_from_raw_to_row_to_facts_to_citation(tmp_path):
    xml = (FIX / "trade_11680_202610.xml").read_text(encoding="utf-8")
    api = FakeApi([xml])
    store = DealStore(":memory:")
    report = _collector(api, raw_dir=tmp_path).sync(store, [("11680", "202610")])
    (batch_id,) = report.batch_ids
    raw = list((tmp_path / batch_id).glob("page-*.xml"))
    assert len(raw) == 1 and raw[0].read_text(encoding="utf-8") == xml            # 원본 보관(불변)
    assert set(store.batch_ids_for("11680", "202610")) == {batch_id}              # 정규화 행
    facts = store.deal_facts(lawd_cd="11680", ym_from="202610", ym_to="202610", kind="trade", umd="개포동")
    assert facts["batch_ids"] == [batch_id]                                       # 집계
    tb = loop.Toolbox(store=store, today=dt.date(2026, 10, 31))
    r = loop.run_turn("개포동 요즘 매매가 알려줘", FakeModel(today=dt.date(2026, 10, 31),
                                                       dong_index=store.dong_index()), tb)
    assert r.status == "done" and batch_id in r.citations[0]["batch_ids"]          # 답변 인용
