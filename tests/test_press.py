"""정책 Q&A 시험(P4-S7 · AC-9·25 · SC-06 근거) — 시험용 가상 보도자료 픽스처, 네트워크 없음."""
import datetime as dt
import re
import sys

from _helpers import ROOT

sys.path.insert(0, str(ROOT))
from services.agent import loop  # noqa: E402
from services.agent.fake_model import FakeModel  # noqa: E402
from services.facts.store import DealStore  # noqa: E402
from services.ingest import press  # noqa: E402
from services.rag.retriever import Retriever  # noqa: E402

FIX = ROOT / "evals" / "fixtures" / "press"
BASE = "https://www.korea.kr/briefing/pressReleaseView.do?newsId="
DOCS = [(BASE + "900000001", "press_kogl1_jeonse.html"), (BASE + "900000002", "press_kogl1_dsr.html"),
        (BASE + "900000003", "press_kogl4_sample.html"), (BASE + "900000004", "press_nomark_sample.html")]
NOW = dt.datetime(2026, 11, 30, 6, 0)


def _pages(**override):
    out = []
    for url, name in DOCS:
        html = override.get(name) or (FIX / name).read_text(encoding="utf-8")
        out.append((url, html))
    return out


def test_parse_follows_korea_kr_structure():
    doc = press.parse_press_html((FIX / "press_kogl1_jeonse.html").read_text(encoding="utf-8"), DOCS[0][0])
    assert doc.title == "[시험용 가상] 전세사기 예방을 위한 임차인 확인 사항 안내"
    assert doc.published == "2026-11-20" and doc.kogl_type == 1 and doc.doc_id == "900000001"
    assert "등기부등본" in doc.body and "무시할 스크립트" not in doc.body


def test_ac9_only_kogl_type1_documents_are_indexed_with_reasons_for_rejects():
    idx = press.PressIndex()
    report = idx.sync(_pages(), NOW)
    assert sorted(report.indexed) == ["900000001", "900000002"]
    rejected = dict(report.rejected)
    assert "제1유형" in rejected["900000003"] and "판독" in rejected["900000004"]
    assert {c.source for c in idx.cards()} == {"korea_kr_press"}
    assert len(idx.audit) == 2                                    # 거부는 감사 이벤트로 남는다


def test_cards_mask_pii_and_follow_chunk_rules():
    idx = press.PressIndex()
    idx.sync(_pages(), NOW)
    cards = [c for c in idx.cards() if c.extra["doc_id"] == "900000001"]
    assert len(cards) >= 2
    for c in cards:
        assert "044-201-1234" not in c.text and "gildong@example.go.kr" not in c.text
        assert c.doc_type == "press" and c.license == "KOGL-1(출처표시)" and c.period == "202611"
        assert c.extra["title"].startswith("[시험용 가상] 전세사기") and c.extra["published"] == "2026-11-20"
        assert c.extra["url"] == DOCS[0][0]
    bodies = [c.extra["chunk"] for c in cards]
    assert all(300 <= len(b) <= 500 for b in bodies[:-1]), [len(b) for b in bodies]
    assert 1 <= len(bodies[-1]) <= 500
    first_of_next = press.split_sentences(bodies[1])[0]
    assert first_of_next == press.split_sentences(bodies[0])[-1]        # 앞뒤 1문장 겹침


def test_ac25_changed_document_is_reindexed_and_unchanged_is_skipped():
    idx = press.PressIndex()
    idx.sync(_pages(), NOW)
    old = {c.card_id: c.text for c in idx.cards()}
    changed = (FIX / "press_kogl1_dsr.html").read_text(encoding="utf-8").replace(
        "자세한 적용 기준은", "2026년 12월부터 바뀌는 자세한 적용 기준은")
    later = NOW + dt.timedelta(hours=23)
    report = idx.sync(_pages(**{"press_kogl1_dsr.html": changed}), later)
    assert report.reindexed == ["900000002"] and report.unchanged == ["900000001"]
    new_dsr = " ".join(c.text for c in idx.cards() if c.extra["doc_id"] == "900000002")
    assert "2026년 12월부터 바뀌는" in new_dsr
    assert all(old[k] == c.text for k in old for c in idx.cards() if c.card_id == k and "900000001" in k)
    assert idx.staleness(later) <= dt.timedelta(hours=24)
    assert idx.overdue(later + dt.timedelta(hours=25)) == ["900000001", "900000002"]    # 24 h 넘게 안 본 문서


def _policy_turn(question):
    store = DealStore(":memory:")
    idx = press.PressIndex()
    idx.sync(_pages(), NOW)
    tb = loop.Toolbox(store=store, today=NOW.date(), retriever=Retriever(idx.cards()))
    return loop.run_turn(question, FakeModel(today=NOW.date(), dong_index={}), tb)


def test_policy_question_cites_press_card_without_card_numbers():
    r = _policy_turn("전세 사기 예방하려면 뭘 확인해야 해?")
    assert r.status == "done", r.error
    assert r.citations and all(c["kind"] == "card" for c in r.citations)
    assert r.citations[0]["title"].startswith("[시험용 가상] 전세사기")
    assert r.citations[0]["license"] == "KOGL-1(출처표시)" and r.citations[0]["published"] == "2026-11-20"
    assert "등기부등본" in r.text
    assert not re.search(r"\d+\s*(억|만 원|건)", r.text)            # 카드 속 금액(7억 원)은 답에 쓰지 않는다
    assert "원문" in r.text                                          # 세부 기준은 원문 확인 안내


def test_policy_question_without_evidence_abstains_gr11():
    r = _policy_turn("양도세 중과 유예 기간이 언제까지야?")
    assert r.status == "error" and r.error["code"] == "no_evidence" and r.error["rule"] == "GR-11"


def test_policy_question_with_incidental_word_overlap_abstains():
    """회귀(SC-14 화면 판독에서 발견): '청약 가점 계산해줘'가 DSR 보도자료의 '계산'과 우연히 겹쳐 무관한 근거로 답하던 결함.
    질문의 정책 핵심어(청약)가 카드에 없으면 근거가 아니다(연동 보고서 F-5 와 같은 유형)."""
    r = _policy_turn("청약 가점 계산해줘")
    assert r.status == "error" and r.error["code"] == "no_evidence", (r.status, r.text[:80])
    assert not r.citations
