"""대화 기억·상담원 이관 시험(chat_feature_spec AC-40·42) — 세션 단위, 결정적."""
import datetime as dt
import json
import sys

from _helpers import ROOT

sys.path.insert(0, str(ROOT))
from services.agent import memory  # noqa: E402
from services.agent.conversation import Conversation  # noqa: E402
from services.agent.fake_model import FakeModel  # noqa: E402
from services.facts.store import DealStore, load_fixtures  # noqa: E402
from services.ingest import press  # noqa: E402
from services.rag.cards import cards_from_store  # noqa: E402
from services.rag.retriever import Retriever  # noqa: E402

TODAY = dt.date(2026, 11, 30)


def _conv(model=None):
    s = DealStore(":memory:")
    load_fixtures(s, ROOT / "evals" / "fixtures" / "molit")
    idx = press.PressIndex()
    idx.sync(press.load_fixture_pages(ROOT / "evals" / "fixtures" / "press"), dt.datetime(2026, 11, 30, 6))
    return Conversation(store=s, today=TODAY, retriever=Retriever(cards_from_store(s, TODAY) + idx.cards()),
                        model=model)


def test_ac40_two_no_evidence_in_a_row_escalates_with_one_ticket():
    conv = _conv()
    r1 = conv.ask("s-esc", "청약 가점 계산해줘")
    assert r1.status == "error" and r1.error["code"] == "no_evidence"
    r2 = conv.ask("s-esc", "양도세 중과 유예 기간이 언제까지야?")
    assert r2.status == "error" and r2.error["code"] == "escalated"
    assert r2.error["rule"] == "GR-19" and r2.error["layer"] == "L6" and r2.error["ticket_id"]
    assert len(conv.desk.tickets) == 1
    t = conv.desk.tickets[0]
    assert t["session_id"] == "s-esc" and t["reason"] == "no_evidence_x2" and t["ticket_id"] == r2.error["ticket_id"]
    assert conv.sessions.get("s-esc").no_evidence_streak == 0          # 이관 후 연속 횟수 초기화


def test_ac40_streak_resets_after_an_answer():
    conv = _conv()
    assert conv.ask("s-reset", "청약 가점 계산해줘").error["code"] == "no_evidence"
    assert conv.ask("s-reset", "개포동 30평대 요즘 매매가 알려줘").status == "done"
    assert conv.ask("s-reset", "양도세 중과 유예 기간이 언제까지야?").error["code"] == "no_evidence"
    assert conv.desk.tickets == []


def test_user_request_escalates_immediately_and_ticket_is_masked():
    conv = _conv()
    conv.ask("s-req", "제 번호 010-1234-5678 인데 청약 가점 알려줘")
    r = conv.ask("s-req", "상담원 연결해 줘")
    assert r.status == "error" and r.error["code"] == "escalated"
    t = conv.desk.tickets[0]
    assert t["reason"] == "user_request"
    assert "010-1234-5678" not in json.dumps(t, ensure_ascii=False)


def test_ac42_case_facts_kept_100_percent_in_model_input_after_20_turns():
    seen = []

    class Spy(FakeModel):
        def complete(self, messages, tools=None, sensitivity="normal"):
            seen.append(json.dumps(messages, ensure_ascii=False))
            return super().complete(messages, tools, sensitivity)

    conv = _conv()
    conv.model = Spy(today=TODAY, dong_index=conv.store.dong_index())
    qs = ["개포동 30평대 요즘 매매가 알려줘", "은평구 신사동 요즘 매매가 알려줘", "대치동 요즘 매매가 알려줘"]
    for i in range(20):
        assert conv.ask("s-mem", qs[i % 3]).status == "done"
    sess = conv.sessions.get("s-mem")
    assert len(sess.turns) == 20
    values = sess.facts.values()
    assert values and len(sess.facts.entries) == 3
    conv.ask("s-mem", "개포동 30평대 요즘 매매가 알려줘")             # 21번째 턴의 모델 입력을 본다
    last_input = seen[-2] if len(seen) >= 2 else seen[-1]             # 21턴째 첫 호출(도구 요청 전)
    for v in values:
        assert str(v) in last_input, v                               # 식별자·금액·날짜 100% 보존
    ctx = memory.build_context(sess, "다음 질문")
    assert sum(1 for m in ctx if m["role"] in ("user", "assistant")) == 6 * 2 + 1   # 최근 6턴 원문 + 현재 질문


def test_facts_conflict_is_recorded_not_overwritten():
    f = memory.CaseFacts()
    q = {"lawd_cd": "11680", "umd": "개포동", "ym_from": "202609", "ym_to": "202611", "kind": "trade",
         "area_min": 99.0, "area_max": 132.0}
    f.add({"query": q, "median_won": 2500000000, "min_won": 1, "max_won": 2, "count": 4, "base_month": "x"}, turn=1)
    f.add({"query": q, "median_won": 2600000000, "min_won": 1, "max_won": 2, "count": 5, "base_month": "x"}, turn=7)
    assert len(f.entries) == 1 and f.conflicts and f.conflicts[0]["turns"] == [1, 7]
