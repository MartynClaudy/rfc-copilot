"""출처 레지스트리 시험 — sdd/01_planning/04_data/source_assessment.md 의 판정을 코드로 고정한다.

AC 매핑: AC-8(미등록·거부 출처), AC-9(korea_kr_press 제1유형만) — ingest_feature_spec.
"""
import sys

from _helpers import ROOT

sys.path.insert(0, str(ROOT))
from services.common import sources  # noqa: E402

KOREA_KR = "https://www.korea.kr/briefing/pressReleaseView.do?newsId=156791603"
KOGL1_HTML = '<div class="kogl_wrap"><img alt="공공누리 공공저작물 자유이용허락 1유형 출처표시" src="/images/open_type_01.png"></div>'
KOGL4_HTML = '<p>본 저작물은 "공공누리" 제4유형(출처표시+상업적이용금지+변경금지)의 조건에 따라 이용할 수 있습니다.</p>'


def test_detect_kogl_type_from_image_marker_and_text():
    assert sources.detect_kogl_type(KOGL1_HTML) == 1
    assert sources.detect_kogl_type(KOGL4_HTML) == 4
    assert sources.detect_kogl_type('<a href="https://www.kogl.or.kr/open/index.do">공공누리</a>') is None
    assert sources.detect_kogl_type("") is None


def test_detect_kogl_type_conflicting_marks_is_unknown():
    assert sources.detect_kogl_type(KOGL1_HTML + KOGL4_HTML) is None


def test_public_api_sources_are_allowed():
    for sid in ("molit_trade", "molit_rent", "rone"):
        d = sources.admit(sid)
        assert d.allowed, (sid, d.reason)


def test_ac9_korea_kr_press_requires_kogl_type_1():
    assert sources.admit("korea_kr_press", url=KOREA_KR, kogl_type=1).allowed
    d4 = sources.admit("korea_kr_press", url=KOREA_KR, kogl_type=4)
    assert not d4.allowed and "제1유형" in d4.reason
    d0 = sources.admit("korea_kr_press", url=KOREA_KR, kogl_type=None)
    assert not d0.allowed and "판독" in d0.reason


def test_korea_kr_press_rejects_other_hosts_and_paths():
    assert not sources.admit("korea_kr_press", url="https://evil.example/briefing/pressReleaseView.do",
                             kogl_type=1).allowed
    assert not sources.admit("korea_kr_press", url="https://www.korea.kr/totalSearch.do?q=x",
                             kogl_type=1).allowed
    assert not sources.admit("korea_kr_press", url="http://www.korea.kr/briefing/pressReleaseView.do",
                             kogl_type=1).allowed  # https 만


def test_ac8_denied_sources_return_reason():
    for sid in ("naver_search", "naver_land", "hanbang", "molit_web", "reb_statistics_web",
                "fsc_press", "crawl_test_quotes"):
        d = sources.admit(sid)
        assert not d.allowed and d.reason, sid


def test_ac8_unknown_source_is_denied_not_allowed_by_default():
    d = sources.admit("some_new_site")
    assert not d.allowed and "등록되지 않은" in d.reason


def test_registry_is_disjoint_and_documented():
    assert not set(sources.ALLOWED_SOURCES) & set(sources.DENIED_SOURCES)
    doc = (ROOT / "sdd" / "01_planning" / "04_data" / "source_assessment.md").read_text(encoding="utf-8")
    assert "korea_kr_press" in doc
    for spec in sources.ALLOWED_SOURCES.values():
        assert spec.license and spec.evidence
