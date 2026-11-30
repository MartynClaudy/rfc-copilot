"""정형 수치 조회·답변 검증·응답 정책 시험(facts_feature_spec AC-11~18)."""
import datetime as dt
import sys

from _helpers import ROOT

sys.path.insert(0, str(ROOT))
from services.common import units  # noqa: E402
from services.facts import policy, verify  # noqa: E402
from services.facts.store import DealStore, load_fixtures  # noqa: E402

FIX = ROOT / "evals" / "fixtures" / "molit"
Q = dict(lawd_cd="11680", umd="개포동", ym_from="202609", ym_to="202611", kind="trade",
         area_min=99.0, area_max=132.0)


def _store():
    s = DealStore(":memory:")
    load_fixtures(s, FIX)
    return s


def test_ac11_deal_facts_excludes_cancelled_and_leasehold():
    f = _store().deal_facts(**Q)
    assert f["count"] == 4
    assert f["median_won"] == 2500000000          # 하위 중위값(24억·25억·25.3억·27.5억)
    assert f["min_won"] == 2400000000 and f["max_won"] == 2750000000
    assert f["cancelled_count"] == 1 and f["no_data"] is False
    assert f["source"] == "국토교통부 실거래가 공개자료(공공데이터포털)"
    assert f["base_month"] == "2026년 9월~2026년 11월"


def test_ac12_no_match_returns_count_zero_not_error():
    f = _store().deal_facts(**{**Q, "ym_from": "202501", "ym_to": "202503"})
    assert f["count"] == 0 and f["no_data"] is True and f["median_won"] is None


def test_ac13_only_parameterized_select_with_limit():
    s = _store()
    seen = []
    s.conn.set_trace_callback(seen.append)
    s.deal_facts(**Q)
    s.conn.set_trace_callback(None)
    assert seen, "실행된 SQL 이 없습니다"
    for sql in seen:
        head = sql.lstrip().upper()
        assert head.startswith("SELECT"), sql
        assert " LIMIT " in head, sql
        limit = int(head.rsplit(" LIMIT ", 1)[1].split()[0])
        assert limit <= 200, sql
    for sql in s.fact_queries():                     # 원문 SQL 에 값이 박혀 있지 않다(바인딩만)
        assert "11680" not in sql and "개포동" not in sql


def _good_draft(f):
    return policy.compose_price_answer(f, region_label="서울 강남구 개포동", area_label="전용 99~132㎡(30평대)",
                                       kind_label="매매", fetched=dt.date(2026, 11, 30))


def test_ac14_number_mismatch_fails_verification():
    f = _store().deal_facts(**Q)
    good = _good_draft(f)
    assert verify.verify_answer(good, f).ok, verify.verify_answer(good, f).mismatches
    bad = good.replace("25억 원", "26억 원", 1)
    r = verify.verify_answer(bad, f)
    assert not r.ok and r.mismatches
    bad_count = good.replace("4건", "5건", 1)
    assert not verify.verify_answer(bad_count, f).ok


def test_ac15_missing_source_or_base_month_fails():
    f = _store().deal_facts(**Q)
    good = _good_draft(f)
    no_src = "\n".join(l for l in good.splitlines() if not l.startswith("출처:"))
    assert not verify.verify_answer(no_src, f).ok
    no_month = good.replace("기준월", "기간", 1)
    assert not verify.verify_answer(no_month, f).ok


def test_ac16_format_won():
    assert units.format_won(825000000) == "8억 2,500만 원"
    assert units.format_won(2500000000) == "25억 원"
    assert units.format_won(2750000000) == "27억 5,000만 원"
    assert units.format_won(98000000) == "9,800만 원"


def test_ac17_no_data_answer_has_no_number_and_relaxation():
    f = _store().deal_facts(**{**Q, "ym_from": "202501", "ym_to": "202503"})
    text = policy.compose_price_answer(f, region_label="서울 강남구 개포동", area_label="전용 99~132㎡(30평대)",
                                       kind_label="매매", fetched=dt.date(2026, 11, 30))
    assert "해당 조건의 거래 데이터가 없습니다" in text
    assert "억" not in text and "만 원" not in text
    assert "기간" in text or "면적" in text   # 조건 완화 제안 1개 이상


def test_ac18_recency_notice_on_every_price_answer():
    f = _store().deal_facts(**Q)
    assert policy.RECENCY_NOTICE in _good_draft(f)
