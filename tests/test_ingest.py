"""수집·정규화 시험(ingest_feature_spec AC-1~5) — 시험용 가상 XML 픽스처 사용."""
import sys

from _helpers import ROOT

sys.path.insert(0, str(ROOT))
from services.common import units  # noqa: E402
from services.facts.store import DealStore  # noqa: E402
from services.ingest import parser  # noqa: E402

FIX = ROOT / "evals" / "fixtures" / "molit"


def _items(name):
    return parser.parse_trade_xml((FIX / name).read_text(encoding="utf-8"))


def test_ac1_amount_manwon_string_to_integer_won():
    assert units.amount_won("82,500") == 825000000
    assert units.amount_won(" 253,000 ") == 2530000000
    rows = [parser.normalize_trade(i) for i in _items("trade_11680_202609.xml")]
    assert rows[0]["amount_won"] == 2530000000 and isinstance(rows[0]["amount_won"], int)


def test_ac1_rejects_non_positive_amount():
    for bad in ("0", "-1", "", "abc"):
        try:
            units.amount_won(bad)
        except ValueError:
            continue
        raise AssertionError(f"허용되면 안 되는 금액: {bad!r}")


def test_ac2_area_m2_and_pyeong():
    assert units.pyeong(114.92) == 34.8
    assert units.pyeong(84.97) == 25.7
    row = parser.normalize_trade(_items("trade_11680_202609.xml")[0])
    assert row["area_m2"] == 114.92 and row["area_pyeong"] == 34.8


def test_ac3_cancelled_deal_marked():
    rows = [parser.normalize_trade(i) for i in _items("trade_11680_202610.xml")]
    cancelled = [r for r in rows if r["is_cancelled"]]
    assert len(cancelled) == 1 and cancelled[0]["amount_won"] == 2600000000
    assert cancelled[0]["cancel_day"] == "26.10.20"


def test_ac3_land_leasehold_marked():
    rows = [parser.normalize_trade(i) for i in _items("trade_11680_202611.xml")]
    assert sum(r["land_leasehold"] for r in rows) == 1


def test_ac4_doctype_or_entity_rejected_and_nothing_stored():
    evil = '<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x "y">]><response><body><items><item/></items></body></response>'
    store = DealStore(":memory:")
    try:
        store.ingest_xml(evil, batch_id="b-evil")
    except parser.UnsafeXmlError:
        pass
    else:
        raise AssertionError("DOCTYPE 가 있는 응답을 받아들였습니다")
    assert store.count() == 0


def test_ac5_reingest_same_response_is_idempotent_and_keeps_same_content_rows():
    store = DealStore(":memory:")
    xml = (FIX / "trade_11680_202609.xml").read_text(encoding="utf-8")
    first = store.ingest_xml(xml, batch_id="b1")
    second = store.ingest_xml(xml, batch_id="b2")
    assert first == 3 and store.count() == 3, (first, store.count())
    assert second == 3 and store.count() == 3   # 다시 넣어도 행 수 동일(upsert)
    hashes = store.row_hashes()
    assert len(set(hashes)) == 3 and all(len(h.split("-")[0]) == 24 for h in hashes)


def test_api_error_codes_are_classified():
    ok = '<response><header><resultCode>03</resultCode><resultMsg>NO_DATA</resultMsg></header></response>'
    assert parser.parse_trade_xml(ok) == []
    stop = '<response><header><resultCode>22</resultCode><resultMsg>LIMITED</resultMsg></header></response>'
    try:
        parser.parse_trade_xml(stop)
    except parser.OfficialApiError as exc:
        assert exc.code == "22" and exc.stop_sync and not exc.retryable
    else:
        raise AssertionError("오류 22 를 통과시켰습니다")
