"""구별 법정동 질문 가이드 시험(chat_feature_spec AC-49~51) — 가이드는 저장소에 실제 거래가 있는 법정동만 보여 준다."""
import datetime as dt
import json
import re
import sys
import threading
import urllib.request

from _helpers import ROOT

sys.path.insert(0, str(ROOT))
from services.agent import guide, loop  # noqa: E402
from services.agent.decompose import decompose  # noqa: E402
from services.agent.fake_model import FakeModel  # noqa: E402
from services.api import server  # noqa: E402
from services.facts.store import DealStore, load_fixtures  # noqa: E402

FIX = ROOT / "evals" / "fixtures" / "molit"
TODAY = dt.date(2026, 11, 30)


def _store():
    s = DealStore(":memory:")
    load_fixtures(s, FIX)
    return s


def test_ac49_guide_lists_dongs_per_district_with_one_example():
    g = guide.build_guide(_store(), TODAY)
    by_sgg = {d["lawd_cd"]: d for d in g["districts"]}
    assert set(by_sgg) == {"11680", "11380"}
    assert by_sgg["11680"]["label"] == "서울 강남구" and by_sgg["11380"]["label"] == "서울 은평구"
    assert [x["name"] for x in by_sgg["11680"]["dongs"]] == ["개포동", "대치동", "신사동"]  # 거래 많은 순, 같으면 이름순
    assert [x["name"] for x in by_sgg["11380"]["dongs"]] == ["신사동"]
    for d in g["districts"]:
        assert isinstance(d["example"], str) and d["example"]            # 구마다 예시 정확히 1개
    assert g["based_on"] == "stored_deals"


def test_ac50_every_example_returns_at_least_one_deal():
    store = _store()
    g = guide.build_guide(store, TODAY)
    index = store.dong_index()
    for d in g["districts"]:
        q = decompose(d["example"], TODAY, index)
        assert q is not None, d["example"]
        facts = store.deal_facts(**q.args())
        assert facts["count"] >= 1, (d["example"], facts)


def test_ac51_ambiguous_dong_without_district_asks_and_has_no_numbers():
    store = _store()
    tb = loop.Toolbox(store=store, today=TODAY)
    r = loop.run_turn("신사동 요즘 매매가 알려줘", FakeModel(today=TODAY, dong_index=store.dong_index()), tb)
    assert r.status == "done"
    assert "강남구" in r.text and "은평구" in r.text and "구 이름" in r.text
    assert not re.search(r"\d+\s*(억|만 원|건)", r.text), r.text
    # 구를 함께 적으면 그 구의 데이터로 답한다
    r2 = loop.run_turn("은평구 신사동 요즘 매매가 알려줘", FakeModel(today=TODAY, dong_index=store.dong_index()), tb)
    assert r2.status == "done" and "2건" in r2.text and "서울 은평구 신사동" in r2.text


def test_guide_endpoint_and_page_section():
    httpd = server.build_server("127.0.0.1", 0, today=TODAY)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        with urllib.request.urlopen(base + "/v1/guide", timeout=3) as resp:
            g = json.loads(resp.read())
        assert {d["lawd_cd"] for d in g["districts"]} == {"11680", "11380"}
        with urllib.request.urlopen(base + "/", timeout=3) as resp:
            html = resp.read().decode("utf-8")
        assert 'data-testid="guide"' in html and "/v1/guide" in html
    finally:
        httpd.shutdown()
