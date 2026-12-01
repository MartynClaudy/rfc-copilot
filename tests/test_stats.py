"""R-ONE 아파트 가격 지수 정형 조회·답변(stats_feature_spec AC-54~63) — 수집기·지역 매핑·stat_facts·답변·검증.

네트워크는 쓰지 않는다(가짜 fetch). 픽스처 evals/fixtures/rone/ 는 실제 응답과 같은 구조의 시험용 가상 데이터다.
"""
import csv
import datetime as dt
import json

from _helpers import ROOT

from services.agent import loop
from services.agent.fake_model import FakeModel, ModelReply, ScriptedModel
from services.common import regions
from services.facts import stats as st
from services.facts import verify
from services.facts.store import DealStore, load_fixtures
from services.ingest import rone

FIX = ROOT / "evals" / "fixtures" / "rone"
MOLIT = ROOT / "evals" / "fixtures" / "molit"
TODAY = dt.date(2026, 11, 30)
SECRET = "TESTSECRETKEYVALUE0000"   # 가짜 키 — 실제 키와 무관한 값


def _fixture_body() -> str:
    return (FIX / "apt_trade_index_202606_202610.json").read_text(encoding="utf-8")


def _rows_for(cls_id: int, change: float = 0.0) -> str:
    """픽스처에서 한 분류의 행만 남긴 응답 본문(실제 API 의 CLS_ID 필터와 같은 모양)."""
    d = json.loads(_fixture_body())
    rows = [dict(r, DTA_VAL=r["DTA_VAL"] + change) for r in d["SttsApiTblData"][1]["row"] if r["CLS_ID"] == cls_id]
    return json.dumps({"SttsApiTblData": [{"head": [{"list_total_count": len(rows)},
                                                    {"RESULT": {"CODE": "INFO-000", "MESSAGE": "정상"}}]},
                                          {"row": rows}]}, ensure_ascii=False)


def _err(code: str) -> str:
    return json.dumps({"RESULT": {"CODE": code, "MESSAGE": "m"}})


def _stores(enabled: bool = True):
    deals = DealStore(":memory:")
    load_fixtures(deals, MOLIT)
    stats = st.StatStore(deals)
    if enabled:
        stats.load_fixtures(FIX, fetched=TODAY)
    return deals, stats


def _turn(question: str, enabled: bool = True, today: dt.date = TODAY):
    deals, stats = _stores(enabled)
    events = []
    tb = loop.Toolbox(store=deals, today=today, stats=stats)
    res = loop.run_turn(question, FakeModel(today, deals.dong_index()), tb, on_event=events.append)
    return res, events


# ── AC-54 적재: 자연키 1행 · 재수집 덮어쓰기 · 개정 이력 ──────────────────────────────
def test_ac54_sync_keeps_one_row_per_natural_key_and_records_revisions(tmp_path):
    deals, stats = _stores(enabled=False)
    bodies = iter([_rows_for(530038), _rows_for(530038), _rows_for(530038, change=0.5)])
    c = rone.RoneCollector(fetch=lambda ep, p, t: next(bodies), key=SECRET, sleep=lambda s: None, raw_dir=tmp_path)
    r1 = c.sync(stats, "apt_trade_index", "202606", "202610", [530038], fetched=TODAY)
    r2 = c.sync(stats, "apt_trade_index", "202606", "202610", [530038], fetched=TODAY)
    assert r1.rows == r2.rows == 5 and stats.count() == 5                    # 같은 응답을 두 번 넣어도 5행
    r3 = c.sync(stats, "apt_trade_index", "202606", "202610", [530038], fetched=TODAY)
    assert stats.count() == 5 and stats.revision_count() == 5 and r3.rows == 5   # 값이 바뀌면 덮어쓰고 이력 5건
    keys = stats.natural_keys()
    assert len(keys) == len(set(keys)) == 5 and all(k[0] == "A_2024_00045" for k in keys)


# ── AC-55 INFO-200 은 빈 결과(접근 실패 아님) ──────────────────────────────────────
def test_ac55_info200_is_no_data_not_access_failure():
    _, stats = _stores(enabled=False)
    c = rone.RoneCollector(fetch=lambda ep, p, t: _err("INFO-200"), key=SECRET, sleep=lambda s: None)
    rep = c.sync(stats, "apt_trade_index", "209901", "209912", [530038], fetched=TODAY)
    assert rep.no_data == [(530038, "INFO-200")] and rep.failed == [] and not rep.stopped and rep.rows == 0


# ── AC-56 ERROR-290 은 전체 중단 · 재시도 0 ───────────────────────────────────────
def test_ac56_invalid_key_stops_whole_sync_without_retry():
    _, stats = _stores(enabled=False)
    calls = []
    c = rone.RoneCollector(fetch=lambda ep, p, t: (calls.append(p), _err("ERROR-290"))[1], key=SECRET,
                           sleep=lambda s: None)
    rep = c.sync(stats, "apt_trade_index", "202606", "202610", [530038, 500008, 500001], fetched=TODAY)
    assert rep.stopped and rep.stop_code == "ERROR-290" and len(calls) == 1      # 다음 분류도 부르지 않는다
    assert SECRET not in json.dumps(rep.__dict__, ensure_ascii=False) and "TEST****" in " ".join(rep.errors)


def test_ac56_request_error_fails_that_request_only_and_transient_retries_twice():
    _, stats = _stores(enabled=False)
    seq = iter([_err("ERROR-300"), ConnectionError("x"), ConnectionError("x"), _rows_for(500008)])

    def fetch(ep, p, t):
        v = next(seq)
        if isinstance(v, Exception):
            raise v
        return v
    sleeps = []
    c = rone.RoneCollector(fetch=fetch, key=SECRET, sleep=sleeps.append)
    rep = c.sync(stats, "apt_trade_index", "202606", "202610", [530038, 500008], fetched=TODAY)
    assert rep.failed == [(530038, "ERROR-300")] and rep.rows == 5 and sleeps == [1.0, 2.0]   # 300 재시도 0, 일시 오류 ≤ 2


# ── AC-57 본문을 JSON 으로 해석 · 키·URL 비노출 ──────────────────────────────────────
def test_ac57_body_parsed_as_json_and_key_never_written(tmp_path):
    _, stats = _stores(enabled=False)

    def fetch(ep, p, t):
        if p.get("CLS_ID") == 500001:
            raise ConnectionError(f"https://www.reb.or.kr/r-one/openapi/{ep}.do?KEY={p['KEY']}&Type=json 실패")
        return _rows_for(p["CLS_ID"])          # 실제 서버는 Content-Type text/html 로 JSON 을 보낸다 — 본문만 본다
    c = rone.RoneCollector(fetch=fetch, key=SECRET, sleep=lambda s: None, raw_dir=tmp_path)
    rep = c.sync(stats, "apt_trade_index", "202606", "202610", [530038, 500001], fetched=TODAY)
    assert rep.rows == 5 and rep.failed == [(500001, "access")]
    dumped = json.dumps(rep.__dict__, ensure_ascii=False)
    assert SECRET not in dumped and "KEY=" not in dumped.replace("KEY=****", "")
    for f in tmp_path.rglob("*"):
        if f.is_file():
            assert SECRET not in f.read_text(encoding="utf-8")
    assert rone.parse_body("SttsApiTblData", _rows_for(530038))["code"] == "INFO-000"


# ── AC-58 지역 매핑: 서울 25개 구 100% · 모호·미매핑 격리 ─────────────────────────────
def test_ac58_seoul_districts_map_fully_and_ambiguous_classes_are_quarantined():
    with (ROOT / "sdd" / "00_sources" / "reference" / "lawd_sgg.csv").open(encoding="utf-8-sig") as f:
        seoul = [(r["lawd_cd"], r["시군구명"]) for r in csv.DictReader(f) if r["lawd_cd"].startswith("11")]
    assert len(seoul) == 25
    for code, name in seoul:
        m = regions.map_class(f"서울>어느지역>어느권>{name}")
        assert (m.level, m.region_code, m.status) == ("sgg", code, "ok"), name
    assert regions.map_class("전국")[:2] == ("nation", "nation")
    assert regions.map_class("서울")[:2] == ("sido", "11")
    assert regions.map_class("부산>중구").region_code == "26110"
    assert regions.map_class("서울>강남지역>동남권").level == "zone"
    for agg in ("수도권", "지방권", "5대광역시", "4대광역시", "8개도"):        # 집계 분류는 격리 아님(실측 2026-12-01)
        assert regions.map_class(agg)[:3] == ("zone", None, "zone"), agg
    assert regions.map_class("중구").status == "quarantine"                   # 시도 없는 동명 시군구
    assert regions.map_class("경기>어딘가>없는구").status == "quarantine"
    assert regions.map_class("경기>경부1권>수원시>장안구").region_code == "41111"   # 일반구(붙여 쓴 이름)
    _, stats = _stores()
    assert stats.quarantined() == 1 and stats.zone_rows() == 2               # 픽스처의 '중구'·'동남권'


# ── AC-59 stat_facts: 값·최신·기준시점·전월 대비(SQL 값만) ───────────────────────────
def test_ac59_stat_facts_returns_series_latest_base_and_mom_change():
    _, stats = _stores()
    r = stats.stat_facts("11680", "apt_trade_index", "202606", "202611")
    assert [v["ym"] for v in r["values"]] == ["202606", "202607", "202608", "202609", "202610"]
    assert r["latest"] == {"ym": "202610", "value": 101.05} and r["previous"] == {"ym": "202609", "value": 101.3}
    assert r["mom_change_pct"] == -0.25 and r["base_note"] == "2026년 6월=100" and r["unit"] == "지수"
    assert r["base_month"] == "2026년 6월~2026년 10월" and r["no_data"] is False and r["batch_ids"]
    assert stats.stat_facts("nation", "apt_trade_index", "202606", "202611")["latest"]["value"] == 99.97
    assert stats.stat_facts("11", "apt_trade_index", "202606", "202611")["latest"]["value"] == 100.31
    for sql in st.StatStore.queries():
        assert sql.lstrip().upper().startswith("SELECT") and "LIMIT" in sql.upper()
    assert stats.stat_facts("11740", "apt_trade_index", "202606", "202611")["no_data"] is True   # 강동구 — 데이터 없음


# ── AC-60 지수 숫자 검증 ─────────────────────────────────────────────────────────
def test_ac60_verify_rejects_index_numbers_not_in_stat_facts():
    _, stats = _stores()
    r = stats.stat_facts("11680", "apt_trade_index", "202606", "202611")
    good = ("서울 강남구 아파트 매매가격지수는 2026년 10월 101.05로 전월(101.30)보다 0.25% 내렸습니다(기준 2026년 6월=100).\n"
            "출처: 한국부동산원 R-ONE 부동산통계(아파트 매매가격지수), 기준월 2026년 6월~2026년 10월, 조회일 2026-11-30")
    assert verify.verify_stat_answer(good, r).ok
    assert not verify.verify_stat_answer(good.replace("101.05", "101.06"), r).ok
    assert not verify.verify_stat_answer(good.replace("0.25%", "0.30%"), r).ok
    assert not verify.verify_stat_answer(good + "\n약 25억 원 수준입니다.", r).ok          # 원 환산 금지(AC-61)
    tb = loop.Toolbox(store=_stores()[0], today=TODAY, stats=stats)
    res = loop.run_turn("강남구 지수 알려줘", ScriptedModel([ModelReply("end_turn", text="지수는 101.05입니다.")]), tb)
    assert res.status == "error" and res.error["rule"] == "GR-12"             # stat_facts 없이 지수 숫자 → 차단


# ── AC-61 답변 표기: 기준시점·출처·기준월·조회일, 원 환산 0 ───────────────────────────
def test_ac61_index_answer_is_labelled_and_never_in_won():
    res, events = _turn("강남구 아파트 매매가격지수 요즘 어때?")
    assert res.status == "done", res.error
    assert [e["tool"] for e in events if e["event"] == "tool_start"] == ["stat_facts"]
    t = res.text
    assert "101.05로 전월(101.30)보다 0.25% 내렸습니다" in t                   # 숫자 끝자리 5 → '로'
    from services.common.units import josa_ro
    assert [josa_ro(x) for x in ("96.73", "101.05", "100.00", "98.50", "99.97", "100.31", "99.16")] ==         ["으로", "로", "으로", "으로", "로", "로", "으로"]
    assert "기준 2026년 6월=100" in t and "한국부동산원 R-ONE" in t
    assert "기준월 2026년 6월~2026년 10월" in t and "조회일 2026-11-30" in t
    assert not verify.extract_amounts(t)                                      # 지수를 원 가격으로 바꾸지 않는다
    cite = res.citations[0]
    assert cite["kind"] == "official" and "R-ONE" in cite["source"] and cite["ref"].startswith("stat_facts:")


# ── AC-62 최신성: 2개월 넘게 지나면 고지 · stale ───────────────────────────────────
def test_ac62_stale_index_adds_freshness_notice():
    late = dt.date(2027, 2, 15)
    _, stats = _stores()
    assert stats.health(late)["stale"] is True and stats.health(TODAY)["stale"] is False
    res, _ = _turn("서울 아파트 매매가격지수 추이 알려줘", today=late)
    fresh, _ = _turn("서울 아파트 매매가격지수 추이 알려줘")
    assert res.status == "done" and fresh.status == "done"
    assert st.STALE_MARK in res.text and st.STALE_MARK not in fresh.text


# ── AC-63 소스 비활성: no_data(source_disabled) → 실거래로만 답 ──────────────────────
def test_ac63_disabled_source_falls_back_to_deal_facts():
    _, stats = _stores(enabled=False)
    r = stats.stat_facts("11680", "apt_trade_index", "202606", "202611")
    assert r["no_data"] is True and r["reason"] == "source_disabled"
    res, events = _turn("강남구 아파트 매매가격지수 요즘 어때?", enabled=False)
    assert res.status == "done", res.error
    assert [e["tool"] for e in events if e["event"] == "tool_start"] == ["stat_facts", "deal_facts"]
    assert "지수 데이터를 지금 쓸 수 없어" in res.text and not verify.has_index_numbers(res.text)
    assert verify.extract_amounts(res.text) and res.citations[0]["ref"].startswith("deal_facts:")



# ── 운영 범위 수집(결정 X12: 전국·서울·서울 25개 구) · 서버 실데이터 모드 ──────────────────
def _items_body():
    with (ROOT / "sdd" / "00_sources" / "reference" / "lawd_sgg.csv").open(encoding="utf-8-sig") as f:
        seoul = [r["시군구명"] for r in csv.DictReader(f) if r["lawd_cd"].startswith("11")]
    rows = [{"ITM_ID": 500001, "ITM_NM": "전국", "ITM_FULLNM": "전국"},
            {"ITM_ID": 500008, "ITM_NM": "서울", "ITM_FULLNM": "서울"},
            {"ITM_ID": 520015, "ITM_NM": "동남권", "ITM_FULLNM": "서울>강남지역>동남권"},
            {"ITM_ID": 500010, "ITM_NM": "부산", "ITM_FULLNM": "부산"},
            {"ITM_ID": 531000, "ITM_NM": "중구", "ITM_FULLNM": "부산>중구"}]
    rows += [{"ITM_ID": 540000 + i, "ITM_NM": n, "ITM_FULLNM": f"서울>권역>세부권>{n}"} for i, n in enumerate(seoul)]
    return json.dumps({"SttsApiTblItm": [{"head": [{"list_total_count": len(rows)}, {"RESULT": {"CODE": "INFO-000", "MESSAGE": "정상"}}]},
                                         {"row": rows}]}, ensure_ascii=False)


def test_ac54_sync_scope_collects_nation_seoul_and_25_districts_only():
    _, stats = _stores(enabled=False)
    asked = []

    def fetch(ep, p, t):
        if ep == "SttsApiTblItm":
            return _items_body()
        asked.append(p["CLS_ID"])
        return _err("INFO-200")
    rep = rone.RoneCollector(fetch=fetch, key=SECRET, sleep=lambda s: None).sync_scope(
        stats, "apt_trade_index", "202512", "202612", fetched=TODAY)
    assert 500001 in asked and 500008 in asked and len(asked) == 27          # 전국 · 서울 · 서울 25개 구
    assert 500010 not in asked and 531000 not in asked and 520015 not in asked   # 다른 시도·권역은 범위 밖
    assert len(rep.no_data) == 27 and rep.failed == []


def test_ac63_live_mode_is_disabled_until_sync_finishes_and_reports_without_key():
    from services.api import server
    _, stats = _stores(enabled=False)
    gate = __import__("threading").Event()

    class Slow:
        def sync_scope(self, st_, *a, **k):
            gate.wait(5)
            return rone.RoneReport(rows=0, stopped=True, stop_code="ERROR-290", errors=["인증키 TEST****"], calls=1)
    t = server.start_live_stats(stats, TODAY, collector=Slow())
    assert stats.status()["mode"] == "live" and stats.status()["sync_state"] == "syncing"
    assert stats.stat_facts("11680", "apt_trade_index", "202606", "202611")["reason"] == "source_disabled"
    gate.set(); t.join(5)
    s = stats.status()
    assert s["sync_state"] == "failed" and s["summary"]["stop_code"] == "ERROR-290" and SECRET not in json.dumps(s)
