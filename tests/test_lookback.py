"""0건 시 마지막 거래 역산(AC-17 개정·AC-64~66)과 구 단위 시세 질문(AC-67) — 결정 X13.

네트워크는 쓰지 않는다. 수집기는 sync(store, targets, kind) 만 흉내 내는 가짜로, 정한 달에만 가상 XML 을 적재한다.
"""
import datetime as dt

from _helpers import ROOT

from services.agent import loop
from services.agent.decompose import AmbiguousDong, PriceQuery, decompose
from services.agent.fake_model import FakeModel
from services.facts import verify
from services.facts.lookback import Lookback
from services.facts.store import DealStore, load_fixtures
from services.ingest.collector import SyncReport

MOLIT = ROOT / "evals" / "fixtures" / "molit"
LATE = dt.date(2027, 3, 15)          # 최근 3개월 2027-01~03 에는 가상 거래가 없다


def _xml(lawd: str, ym: str, umd: str, area: float, manwon: int, n: int = 1) -> str:
    """가상 실거래 응답 XML(실제 응답과 같은 구조)."""
    items = "".join(
        f"<item><aptNm>가상단지{i}</aptNm><buildYear>2010</buildYear><cdealDay></cdealDay><cdealType></cdealType>"
        f"<dealAmount>{manwon + i * 1000:,}</dealAmount><dealDay>{10 + i}</dealDay><dealMonth>{int(ym[4:])}</dealMonth>"
        f"<dealYear>{ym[:4]}</dealYear><excluUseAr>{area}</excluUseAr><floor>{5 + i}</floor><jibun>{100 + i}</jibun>"
        f"<landLeaseholdGbn>N</landLeaseholdGbn><sggCd>{lawd}</sggCd><umdNm>{umd}</umdNm></item>" for i in range(n))
    return (f"<?xml version=\"1.0\" encoding=\"UTF-8\"?><response><header><resultCode>000</resultCode><resultMsg>OK</resultMsg>"
            f"</header><body><items>{items}</items><numOfRows>1000</numOfRows><pageNo>1</pageNo><totalCount>{n}</totalCount></body></response>")


class FakeCollector:
    """정한 (시군구, 월)에만 거래를 적재하는 가짜 수집기. 불린 달을 기록한다."""

    def __init__(self, data: dict | None = None, stop_at: str | None = None):
        self.data = data or {}
        self.asked: list[tuple[str, str]] = []
        self.stop_at = stop_at
        self.calls = 0

    def sync(self, store, targets, kind="trade"):
        rep = SyncReport()
        for lawd, ym in targets:
            self.calls += 1
            self.asked.append((lawd, ym))
            if ym == self.stop_at:
                rep.stopped, rep.stop_code = True, "22"
                break
            if (lawd, ym) in self.data:
                rep.rows += store.ingest_xml(self.data[(lawd, ym)], batch_id=f"fake-{lawd}-{ym}")
        rep.calls = self.calls
        return rep


def _store():
    s = DealStore(":memory:")
    load_fixtures(s, MOLIT)
    return s


def _turn(question, store, collector, today=LATE):
    events = []
    tb = loop.Toolbox(store=store, today=today, lookback=Lookback(store, collector))
    res = loop.run_turn(question, FakeModel(today, store.dong_index()), tb, on_event=events.append)
    return res, [e["tool"] for e in events if e["event"] == "tool_start"], events


# ── AC-64 최근 순 역산: 같은 조건으로 거래가 있는 가장 최근 달 ─────────────────────────────
def test_ac64_lookback_returns_latest_month_with_deals_for_same_conditions():
    store = _store()
    col = FakeCollector({("11680", "202606"): _xml("11680", "202606", "개포동", 114.9, 230000, n=2)})
    lb = Lookback(store, col)
    r = lb.deal_lookback(lawd_cd="11680", umd="개포동", kind="trade", area_min=99, area_max=132, before_ym="202701")
    assert r["found"] and r["facts"]["base_month"] == "2026년 11월"      # 가상 픽스처의 11월이 6월보다 최근
    assert r["facts"]["count"] == 1 and r["facts"]["median_won"] == 2_500_000_000
    assert ("11680", "202612") in col.asked and ("11680", "202606") not in col.asked   # 찾으면 더 거슬러 가지 않는다
    r2 = lb.deal_lookback(lawd_cd="11680", umd="개포동", kind="trade", area_min=20, area_max=40, before_ym="202701")
    assert r2["found"] is False                                                     # 면적 조건이 다르면 그 조건으로 찾는다


# ── AC-65 API 는 미수집 달만 1회 · 24개월 상한 · 중단 코드에서 멈춤 ───────────────────────
def test_ac65_api_called_once_per_uncollected_month_capped_at_24_and_stops_on_stop_code():
    store = _store()
    col = FakeCollector()
    lb = Lookback(store, col)
    r = lb.deal_lookback(lawd_cd="11545", umd="", kind="trade", area_min=0, area_max=10000, before_ym="202701")
    assert r["found"] is False and r["months_searched"] == 24 and r["api_calls"] == 24
    assert r["searched_from"] == "202612" and r["searched_to"] == "202501"
    again = lb.deal_lookback(lawd_cd="11545", umd="", kind="trade", area_min=0, area_max=10000, before_ym="202701")
    assert again["api_calls"] == 0 and again["months_searched"] == 24              # 수집 기록 — 같은 달은 다시 안 부른다
    col2 = FakeCollector(stop_at="202610")
    r3 = Lookback(_store(), col2).deal_lookback(lawd_cd="11545", umd="", kind="trade", area_min=0, area_max=10000,
                                                 before_ym="202701")
    assert r3["stopped"] == "22" and r3["api_calls"] == 3 and r3["found"] is False  # 22(일 한도)면 그 자리에서 멈춤
    store_only = Lookback(_store(), None).deal_lookback(lawd_cd="11545", umd="", kind="trade", area_min=0,
                                                        area_max=10000, before_ym="202701")
    assert store_only["api_calls"] == 0 and store_only["found"] is False            # 수집기 없으면 저장소만


# ── AC-66 답: 최근 창 0건 → 마지막 거래 달 요약(숫자 = 그 달 deal_facts, 개별 거래 0) ───────────
def test_ac66_lookback_answer_states_empty_window_and_latest_month_summary():
    store = _store()
    res, tools, events = _turn("개포동 30평대 요즘 매매가 알려줘", store, FakeCollector())
    assert res.status == "done", res.error
    assert tools == ["deal_facts", "deal_lookback"]
    t = res.text
    assert "2027년 1월~2027년 3월 동안 없습니다" in t and "가장 최근 거래는 2026년 11월 1건" in t
    assert "중위 25억 원" in t and "기준월 2026년 11월" in t
    assert "마지막 거래는 4개월 전 자료" in t                                   # 오늘(2027-03) 기준 — 거슬러 본 개월 수(2)가 아님
    assert verify.verify_answer(t, res.facts).ok and res.citations[0]["base_month"] == "2026년 11월"
    assert "가상개포" not in t and "층" not in t                                  # 단지·층 같은 개별 거래 정보 없음
    summary = [e["summary"] for e in events if e["event"] == "tool_result"][1]
    assert "거슬러" in summary and "2026년 11월" in summary


# ── AC-17 개정: 24개월을 거슬러도 없으면 기존 '데이터 없음' 답 ────────────────────────────
def test_ac17_no_deal_within_24_months_keeps_no_data_answer():
    store = _store()
    res, tools, _ = _turn("서울 금천구 아파트 요즘 매매가 알려줘", store, FakeCollector())
    assert res.status == "done", res.error
    assert tools == ["deal_facts", "deal_lookback"]
    assert "해당 조건의 거래 데이터가 없습니다" in res.text and "24개월" in res.text
    assert not verify.extract_amounts(res.text)


# ── AC-67 구 단위 질문: 구 전체 조회 · 동명 구는 되묻기 ───────────────────────────────────
def test_ac67_district_only_question_queries_whole_district_and_asks_back_when_ambiguous():
    today = dt.date(2026, 11, 30)
    q = decompose("서울 금천구 아파트 요즘 매매가", today, _store().dong_index())
    assert isinstance(q, PriceQuery) and q.lawd_cd == "11545" and q.umd == "" and q.region_label == "서울 금천구"
    q2 = decompose("강남구 아파트 요즘 매매가 알려줘", today, _store().dong_index())
    assert isinstance(q2, PriceQuery) and q2.lawd_cd == "11680" and q2.umd == ""
    amb = decompose("중구 아파트 요즘 매매가 알려줘", today, _store().dong_index())
    assert isinstance(amb, AmbiguousDong) and amb.level == "sgg" and "서울 중구" in amb.district_labels
    assert isinstance(decompose("부산 중구 요즘 매매가", today, {}), PriceQuery)
    store = _store()
    res, tools, _ = _turn("강남구 아파트 요즘 매매가 알려줘", store, None, today=today)
    assert res.status == "done" and tools == ["deal_facts"]
    assert res.text.startswith("서울 강남구 아파트 전체 면적 매매 실거래는 2026년 9월~2026년 11월 동안")
    res2, _, _ = _turn("중구 아파트 요즘 매매가 알려줘", store, None, today=today)
    assert res2.status == "done" and "시도 이름을 함께" in res2.text and not verify.extract_amounts(res2.text)



def test_ac65_live_trades_collects_seoul_25_districts_for_recent_window_and_records_them():
    from services.api import server
    store = DealStore(":memory:")
    col = FakeCollector({("11545", "202610"): _xml("11545", "202610", "독산동", 84.9, 90000)})
    t, state = server.start_live_trades(store, dt.date(2026, 11, 30), collector=col)
    t.join(5)
    assert len(col.asked) == 25 * 3 and all(cd.startswith("11") for cd, _ in col.asked)   # 서울 25개 구 × 최근 3개월
    assert {ym for _, ym in col.asked} == {"202609", "202610", "202611"}
    assert state["sync_state"] == "ready" and state["summary"]["rows"] == 1
    assert store.is_collected("11545", "202609") and store.is_collected("11680", "202611")   # 0건 달도 수집 기록



def test_ac67_dong_recognised_when_store_fills_after_startup():
    """회귀(DEV staging 2026-12-01): 실데이터 모드는 시작 때 저장소가 비어 있다. 법정동 색인이 그때 굳으면
    '시흥동 40평대'가 구 전체 질문으로 바뀌었다 — 색인은 질문마다 저장소에서 다시 읽어야 한다."""
    from services.agent.conversation import Conversation
    store = DealStore(":memory:")
    conv = Conversation(store=store, today=dt.date(2026, 11, 30), lookback=Lookback(store, None))
    store.ingest_xml(_xml("11545", "202610", "시흥동", 150.7, 92000), batch_id="late-load")   # 시작 뒤에 수집된 거래
    res = conv.ask("s1", "금천구 시흥동 40평대 요즘 매매가 알려줘")
    assert res.status == "done" and res.text.startswith("서울 금천구 시흥동 아파트")
