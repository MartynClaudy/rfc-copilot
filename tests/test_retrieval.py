"""하이브리드 검색 시험(retrieval_feature_spec AC-20~24) — 결정적 말뭉치, 외부 전송 없음."""
import datetime as dt
import socket
import sys

from _helpers import ROOT

sys.path.insert(0, str(ROOT))
from services.facts.store import DealStore, load_fixtures  # noqa: E402
from services.rag import embedding, fusion, region  # noqa: E402
from services.rag.cards import Card, cards_from_store  # noqa: E402
from services.rag.retriever import Retriever  # noqa: E402

FIX = ROOT / "evals" / "fixtures" / "molit"


def card(cid, text, code, doc_type="stat", complex_name="", period="202610", source="molit_trade"):
    return Card(card_id=cid, text=text, source=source, doc_type=doc_type, region_code=code,
                complex_name=complex_name, period=period, fetched_at="2026-11-30",
                license="이용허락범위 제한 없음")


# 지역 섞임 재현 말뭉치: 전국 카드는 질문 단어(아파트·매매·동향)를 더 많이 담고 있다(참조 구현이 겪은 결함)
REGION_CORPUS = [
    card("nat", "전국 아파트 매매 동향 2026년 10월. 전국 아파트 매매 동향은 거래 증가, 아파트 매매 동향 요약", "00"),
    card("capital", "수도권 아파트 매매 동향 2026년 10월 요약", "A:수도권"),
    card("gangwon", "강원 아파트 매매 동향 2026년 10월 요약", "51"),
    card("chuncheon", "강원 춘천시 아파트 매매 2026년 10월 거래 32건 요약", "51110"),
    card("wonju", "강원 원주시 아파트 매매 동향 2026년 10월 거래 41건 요약", "51130"),
    card("gyeongbuk", "경북 아파트 매매 동향 2026년 10월 요약", "47"),
    card("pohang_s", "경북 포항시 남구 아파트 매매 2026년 10월 거래 18건", "47111"),
    card("pohang_n", "경북 포항시 북구 아파트 매매 2026년 10월 거래 22건", "47113"),
    card("seoul", "서울 아파트 매매 동향 2026년 10월 요약", "11"),
    card("jongno", "서울 종로구 아파트 매매 2026년 10월 거래 7건", "11110"),
]


def test_ac20_complex_name_spacing_variants_hit_same_top1():
    corpus = [
        card("daechi_palace", "서울 강남구 대치동 래미안 대치팰리스 전용 84㎡ 2026년 10월 매매 3건", "11680",
             "trade", complex_name="래미안 대치팰리스"),
        card("first_tige", "서울 서초구 반포동 래미안 퍼스티지 전용 84㎡ 2026년 10월 매매 2건", "11650",
             "trade", complex_name="래미안 퍼스티지"),
        card("daechi_ipark", "서울 강남구 대치동 대치 아이파크 전용 84㎡ 2026년 10월 매매 1건", "11680",
             "trade", complex_name="대치 아이파크"),
    ]
    r = Retriever(corpus)
    a = r.rag_search("래미안 대치팰리스 시세")["cards"]
    b = r.rag_search("래미안대치팰리스 시세")["cards"]
    assert a and b and a[0]["card_id"] == b[0]["card_id"] == "daechi_palace", (a[:2], b[:2])


def test_ac21_fusion_parameters_50_50_k60_30_to_8():
    corpus = [card(f"c{i:03d}", f"서울 강남구 개포동 가상단지{i} 아파트 매매 2026년 10월 거래 {i % 7 + 1}건",
                   "11680", "trade", complex_name=f"가상단지{i}") for i in range(120)]
    r = Retriever(corpus)
    out = r.rag_search("개포동 아파트 매매")
    assert len(out["cards"]) == 8 and not out["no_evidence"]
    s = r.last
    assert s["k"] == 60 and s["bm25_in"] == 50 and s["vector_in"] == 50, s
    assert s["rerank_in"] == 30 and s["out"] == 8, s


def test_rrf_is_rank_based_and_deterministic():
    fused = fusion.rrf({"a": ["x", "y", "z"], "b": ["y", "x"]}, k=60)
    assert [f.key for f in fused] == ["x", "y", "z"]           # x·y 동점 → 최고 순위 같음 → key 순
    assert abs(fused[0].score - (1 / 61 + 1 / 62)) < 1e-12
    assert fused == fusion.rrf({"b": ["y", "x"], "a": ["x", "y", "z"]}, k=60)


def test_ac22_region_query_ranks_that_region_first_3_of_3():
    r = Retriever(REGION_CORPUS)
    hits = 0
    for query, ok in [("춘천 아파트 매매 동향", {"51110"}), ("포항 아파트 매매 동향", {"47110", "47111", "47113"}),
                      ("종로구 아파트 매매 동향", {"11110"})]:
        cards = r.rag_search(query)["cards"]
        assert cards, query
        hits += cards[0]["region_code"] in ok
        assert "wonju" not in [c["card_id"] for c in cards] or query.startswith("원주")   # 다른 지역 섞임 0
    assert hits == 3


def test_ac22_without_region_specificity_national_card_would_win():
    """대조: 지역 필터·구체성 목록을 끄면 전국 카드가 1위가 된다 — 시험 말뭉치가 결함을 실제로 재현함을 확인."""
    r = Retriever(REGION_CORPUS, use_region=False)
    assert r.rag_search("춘천 아파트 매매 동향")["cards"][0]["card_id"] == "nat"


def test_region_index_specificity_levels():
    idx = region.RegionIndex.load()
    assert idx.find("춘천 아파트") == "51110" and idx.find("포항 아파트") == "47110"
    assert idx.specificity("51110", "51110") == 0 and idx.specificity("47111", "47110") == 0
    assert idx.specificity("47110", "47111") == 1 and idx.specificity("51", "51110") == 3
    assert idx.specificity("A:수도권", "11110") == 4 and idx.specificity("00", "51110") == 5
    assert idx.specificity("51130", "51110") == 99


def test_ac23_embedder_sends_zero_bytes_outside(monkeypatch=None):
    calls = []
    real = socket.socket

    class Blocked(real):
        def __init__(self, *a, **k):
            calls.append(a)
            raise AssertionError("임베딩 중 네트워크 소켓을 열었습니다")

    socket.socket = Blocked
    try:
        e = embedding.HashingEmbedder()
        v1 = e.embed(["개포동 30평대 매매"])[0]
        v2 = e.embed(["개포동 30평대 매매"])[0]
    finally:
        socket.socket = real
    assert calls == [] and v1 == v2 and len(v1) == 256
    assert e.model_id == "hash-ngram-256"
    src = (ROOT / "services" / "rag" / "embedding.py").read_text(encoding="utf-8")
    for mod in ("urllib", "http", "socket", "requests"):
        assert f"import {mod}" not in src and f"from {mod}" not in src


def test_ac24_all_below_floor_returns_no_evidence():
    r = Retriever(REGION_CORPUS)
    out = r.rag_search("zzqx qwvb 무관한낱말")
    assert out["cards"] == [] and out["no_evidence"] is True


def test_index_name_records_model_version_and_rejects_disallowed_source():
    r = Retriever(REGION_CORPUS)
    assert r.index_name == "cards-v1__hash-ngram-256"
    try:
        Retriever([card("bad", "네이버 부동산 매물", "11680", source="naver_land")])
    except ValueError as exc:
        assert "naver_land" in str(exc)
    else:
        raise AssertionError("금지 출처 카드를 색인했습니다")


def test_cards_from_store_follow_card_format():
    s = DealStore(":memory:")
    load_fixtures(s, FIX)
    cards = cards_from_store(s, fetched=dt.date(2026, 11, 30))
    c = next(c for c in cards if c.complex_name == "가상개포2단지" and c.period == "202610")
    assert c.region_code == "11680" and c.doc_type == "trade" and c.source == "molit_trade"
    assert "서울 강남구 개포동 가상개포2단지" in c.text and "출처: 국토교통부 실거래가 공개자료(공공데이터포털)" in c.text
    assert "조회일 2026-11-30" in c.text
    assert not any("가상개포4단지" in x.text for x in cards)   # 토지임대부만 있는 단지는 카드 없음(집계 제외)


def test_rag_search_is_registered_as_agent_tool_only_with_retriever():
    from services.agent import loop
    s = DealStore(":memory:")
    load_fixtures(s, FIX)
    today = dt.date(2026, 11, 30)
    assert loop.Toolbox(store=s, today=today).names() == {"deal_facts"}
    tb = loop.Toolbox(store=s, today=today, retriever=Retriever(cards_from_store(s, today)))
    assert tb.names() == {"deal_facts", "rag_search"}
    out = tb.call("rag_search", {"query": "개포동 가상개포2단지 매매"})
    assert out["cards"] and out["cards"][0]["region_code"] == "11680" and not out["no_evidence"]
