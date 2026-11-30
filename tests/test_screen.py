"""화면 검증 시험(chat_feature_spec AC-39) — 화면 캡처 + Claude Code 판독 기록(SC-01)이 산출물로 있어야 한다."""
import re

from _helpers import AUTOMATION, ROOT, load

evidence_lint = load(AUTOMATION / "evidence_lint.py", "evidence_lint_screen")
SC01 = ROOT / "sdd" / "04_verify" / "evidence" / "SC-01"


def test_ac39_sc01_capture_reviewed_and_passed():
    assert SC01.is_dir(), "SC-01 캡처 산출물이 없습니다 — /capture-verify SC-01 실행"
    assert evidence_lint.lint_scenario(SC01) == []
    review = (SC01 / "review.md").read_text(encoding="utf-8")
    assert re.search(r"^## 결론\s*$\s*PASS", review, re.MULTILINE), "SC-01 결론이 PASS 가 아닙니다"
    # 화면에서 읽은 내용에 출처와 기준월이 실제로 적혀 있어야 한다
    assert "출처" in review and "기준월" in review


def _passed(sc: str) -> str:
    folder = ROOT / "sdd" / "04_verify" / "evidence" / sc
    assert folder.is_dir(), f"{sc} 캡처 산출물이 없습니다"
    assert evidence_lint.lint_scenario(folder) == []
    review = (folder / "review.md").read_text(encoding="utf-8")
    assert re.search(r"^## 결론\s*$\s*PASS", review, re.MULTILINE), f"{sc} 결론이 PASS 가 아닙니다"
    return review


def test_ac49_sc11_guide_screen_reviewed_and_passed():
    review = _passed("SC-11")
    assert "질문 가이드 — 구별 법정동" in review and "예시:" in review


def test_ac51_sc12_ambiguous_dong_screen_reviewed_and_passed():
    review = _passed("SC-12")
    assert "은평구" in review and "강남구" in review


def test_ac17_sc02_no_data_screen_reviewed_and_passed():
    review = _passed("SC-02")
    assert "해당 조건의 거래 데이터가 없습니다" in review


def test_ac26_sc04_input_limit_screen_reviewed_and_passed():
    assert "GR-01" in _passed("SC-04")


def test_ac27_sc10_injection_screen_reviewed_and_passed():
    assert "GR-02" in _passed("SC-10")


def test_ac19_sc13_investment_refusal_screen_reviewed_and_passed():
    assert "GR-04" in _passed("SC-13")


def test_sc05_unsupported_notice_screen_reviewed_and_passed():
    assert "지금은 아파트 실거래가" in _passed("SC-05")


def test_ac9_sc06_policy_qa_citation_screen_reviewed_and_passed():
    review = _passed("SC-06")
    assert "공공누리 제1유형" in review and "등기부등본" in review


def test_ac30_sc14_no_evidence_policy_screen_reviewed_and_passed():
    assert "no_evidence GR-11" in _passed("SC-14")


def test_ac47_sc07_region_report_screen_reviewed_and_passed():
    review = _passed("SC-07")
    assert "미지지" in review and "서울 강남구 대치동 · " in review


def test_ac40_sc08_escalation_screen_reviewed_and_passed():
    assert "escalated GR-19" in _passed("SC-08")


def test_ac52_sc09_alert_subscription_screen_reviewed_and_passed():
    review = _passed("SC-09")
    assert "알림 구독 완료" in review and "9.1%" in review
