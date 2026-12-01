"""데이터 출처 레지스트리(ALLOWED_SOURCES) — 색인·RAG 입력 허용 여부를 결정적으로 판정한다.

정본: sdd/01_planning/04_data/source_assessment.md (PPT 27·33·38장, D1 판정).
원칙: 레지스트리에 '허용'으로 등록된 출처만 받는다. 등록되지 않은 출처는 거부한다(기본 거부).
수집기·색인기는 문서를 저장하기 전에 반드시 admit() 을 호출하고, 거부 사유를 감사 로그에 남긴다.

표준 라이브러리만 사용한다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlparse


@dataclass(frozen=True)
class SourceSpec:
    """허용 출처 1건의 조건."""

    source_id: str
    name: str
    license: str                      # 이용 조건 요약(카드 메타 license 값의 근거)
    evidence: str                     # 판정 근거 문서·실측
    hosts: tuple[str, ...] = ()       # 비어 있으면 URL 검사 안 함(공공 API 수집기 내부 고정 호스트)
    path_prefixes: tuple[str, ...] = ()
    require_kogl_type: int | None = None  # 문서별 공공누리 유형이 이 값이어야 허용
    doc_types: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Decision:
    """admit() 판정 결과. 거부일 때 reason 은 감사 로그에 그대로 남긴다."""

    allowed: bool
    source_id: str
    reason: str
    license: str | None = None


ALLOWED_SOURCES: dict[str, SourceSpec] = {
    "molit_trade": SourceSpec(
        "molit_trade", "국토교통부 아파트 매매 실거래가(공공데이터포털 API)",
        license="이용허락범위 제한 없음", evidence="D1 판정 2026-11-22(부동산_하이브리드RAG_검토.md)",
        doc_types=("trade",)),
    "molit_rent": SourceSpec(
        "molit_rent", "국토교통부 아파트 전월세 실거래가(공공데이터포털 API)",
        license="이용허락범위 제한 없음", evidence="D1 판정 2026-11-22",
        doc_types=("rent",)),
    "rone": SourceSpec(
        "rone", "한국부동산원 R-ONE 통계 Open API",
        license="통계 Open API 이용 조건(출처 표시 '한국부동산원 R-ONE', 약관 원문 확인 전 DEV 만 — 결정 X12)", evidence="D1 판정 · PPT 27장 · 실호출 검증 2026-12-01",
        doc_types=("stat",)),
    "korea_kr_press": SourceSpec(
        "korea_kr_press", "정책브리핑 보도자료(공공누리 제1유형만)",
        license="KOGL-1(출처표시)", evidence="source_assessment.md — robots Allow·제1유형 표시 실측 2026-11-30",
        hosts=("www.korea.kr",), path_prefixes=("/briefing/pressReleaseView.do",),
        require_kogl_type=1, doc_types=("press",)),
}

# 명시적 거부 — 사유를 그대로 돌려준다(PPT 27장 · source_assessment.md)
DENIED_SOURCES: dict[str, str] = {
    "naver_search": "네이버 검색 API 특약이 AI 입력·저장·파생물을 금지한다(D1). LLM 밖 링크 영역만 D2에서 결정",
    "naver_land": "네이버 부동산은 robots.txt·이용약관이 자동 수집을 금지한다",
    "hanbang": "한방(공인중개사협회)은 robots.txt가 전면 거부한다. 서면 제휴만 가능(D3)",
    "molit_web": "www.molit.go.kr robots.txt가 307을 반복해 크롤러 정책상 전체 금지. 보도자료는 korea_kr_press 경유",
    "reb_statistics_web": "www.reb.or.kr /r-one/statistics/ 는 robots Disallow. 통계는 rone(Open API)만 사용",
    "fsc_press": "금융위원회 보도자료는 문서별 공공누리 유형 표시가 확인되지 않음(보류 — 유형 확인 후 재판정)",
    "crawl_test_quotes": "quotes.toscrape.com 크롤링 연습 데이터 — 부동산과 무관",
}

_KOGL_IMG = re.compile(r"open_?type_?0?([1-4])\b", re.IGNORECASE)
_KOGL_TEXT = re.compile(r"공공누리[^<>\n]{0,40}?제?\s*([1-4])\s*유형")


def detect_kogl_type(html: str) -> int | None:
    """HTML에서 공공누리 유형(1~4)을 판독한다. 표시가 없거나 서로 다른 유형이 섞이면 None."""
    if not html:
        return None
    found = {int(m) for m in _KOGL_IMG.findall(html)} | {int(m) for m in _KOGL_TEXT.findall(html)}
    return found.pop() if len(found) == 1 else None


def admit(source_id: str, url: str | None = None, kogl_type: int | None = None) -> Decision:
    """문서 1건을 색인해도 되는지 판정한다. 허용이 아니면 사유를 담아 거부한다."""
    if source_id in DENIED_SOURCES:
        return Decision(False, source_id, DENIED_SOURCES[source_id])
    spec = ALLOWED_SOURCES.get(source_id)
    if spec is None:
        return Decision(False, source_id, "등록되지 않은 출처 — source_assessment.md 판정 후 레지스트리에 추가")
    if spec.hosts:
        if not url:
            return Decision(False, source_id, "URL이 필요한 출처입니다")
        p = urlparse(url)
        if p.scheme != "https" or (p.hostname or "").lower() not in spec.hosts:
            return Decision(False, source_id, f"허용 호스트가 아닙니다: {p.scheme}://{p.hostname}")
        if spec.path_prefixes and not p.path.startswith(spec.path_prefixes):
            return Decision(False, source_id, f"허용 경로가 아닙니다: {p.path}")
    if spec.require_kogl_type is not None:
        if kogl_type is None:
            return Decision(False, source_id, "공공누리 유형을 판독하지 못했습니다(표시 없음·혼재)")
        if kogl_type != spec.require_kogl_type:
            return Decision(False, source_id,
                            f"공공누리 제{kogl_type}유형 — 제{spec.require_kogl_type}유형만 허용")
    return Decision(True, source_id, "허용", spec.license)
