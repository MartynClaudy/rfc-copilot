"""지역 비교 보고서 시험(delivery_feature_spec AC-47, PPT 16장) — 허브앤스포크, 위임 봉투 4요소, 동시 20 한도, 검증자."""
import datetime as dt
import re
import sys
import threading
import time

from _helpers import ROOT

sys.path.insert(0, str(ROOT))
from services.agent.conversation import Conversation  # noqa: E402
from services.agent.decompose import PriceQuery, decompose_many  # noqa: E402
from services.facts.store import DealStore, load_fixtures  # noqa: E402
from services.report.orchestrator import ReportOrchestrator  # noqa: E402

TODAY = dt.date(2026, 11, 30)


def _store():
    s = DealStore(":memory:")
    load_fixtures(s, ROOT / "evals" / "fixtures" / "molit")
    return s


def test_decompose_many_finds_each_region_with_district_qualifier():
    s = _store()
    qs = decompose_many("개포동, 대치동, 은평구 신사동 30평대 비교해줘", TODAY, s.dong_index())
    assert [(q.lawd_cd, q.umd) for q in qs] == [("11680", "개포동"), ("11680", "대치동"), ("11380", "신사동")]
    assert all(isinstance(q, PriceQuery) and q.area_min == 99.0 for q in qs)


def test_ac47_each_delegation_uses_4_element_envelope():
    rep = ReportOrchestrator(_store(), TODAY)
    out = rep.run("개포동이랑 대치동 30평대 비교해줘")
    assert len(out["envelopes"]) == 2
    for env in out["envelopes"]:
        assert set(env) == {"task", "context", "output", "constraints"}
        assert {"region", "period", "metrics"} <= set(env["task"])
        assert env["context"]["unit"] == "원" and env["context"]["base_date"] == "2026-11-30"
        assert "read_only" in env["constraints"] and "no_guess" in env["constraints"]


def test_ac47_runs_at_most_20_region_analysts_concurrently():
    active, peak, lock = [0], [0], threading.Lock()

    def slow_analyst(env, store):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.05)
        with lock:
            active[0] -= 1
        return {"region": env["task"]["region"], "no_data": True, "metrics": {}, "evidence": {}, "facts": None}

    queries = [PriceQuery("11680", f"가상동{i}", "202609", "202611", "trade", 0.0, 10000.0, f"지역{i}", "전체", "매매")
               for i in range(25)]
    rep = ReportOrchestrator(_store(), TODAY, analyst=slow_analyst)
    out = rep.run_queries(queries)
    assert len(out["rows"]) == 25
    assert 1 < peak[0] <= 20, peak[0]                    # 병렬로 돌지만 20개를 넘지 않는다
    assert out["max_parallel"] == 20


def test_verifier_marks_no_data_region_unsupported_and_checks_numbers():
    out = ReportOrchestrator(_store(), TODAY).run("개포동, 대치동, 은평구 신사동 30평대 비교해줘")
    by = {r["region"]: r for r in out["rows"]}
    assert by["서울 강남구 개포동"]["metrics"]["count"] == 4 and by["서울 강남구 개포동"]["supported"]
    assert by["서울 강남구 대치동"]["metrics"]["median_won"] == 3000000000
    assert not by["서울 은평구 신사동"]["supported"] and by["서울 은평구 신사동"]["reason"] == "데이터 없음"


def test_chat_comparison_question_end_to_end_numbers_verified():
    s = _store()
    conv = Conversation(store=s, today=TODAY, reporter=ReportOrchestrator(s, TODAY))
    r = conv.ask("s-rep", "개포동, 대치동, 은평구 신사동 30평대 비교해줘")
    assert r.status == "done", r.error
    assert "개포동" in r.text and "4건" in r.text and "25억 원" in r.text and "30억 원" in r.text
    assert "미지지" in r.text and "출처:" in r.text and "기준월" in r.text
    assert len(r.citations) == 3 and all(c["kind"] == "official" for c in r.citations)
    assert [c["region"] for c in r.citations] == ["서울 강남구 개포동", "서울 강남구 대치동", "서울 은평구 신사동"]
    assert not re.search(r"신사동[^\n]*\d+\s*억", r.text)          # 데이터 없는 지역에 숫자를 붙이지 않는다
