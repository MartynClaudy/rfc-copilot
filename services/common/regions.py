"""지역 정합 규칙 — 시도 약칭표와 R-ONE 분류 이름 → 법정 시군구 코드 매핑(stats_feature_spec AC-58).

정합 규칙은 services/common 한 곳에만 둔다(CLAUDE.md). 원천: sdd/00_sources/reference/lawd_sgg.csv(269행).
R-ONE 분류 전체 이름은 '서울>강남지역>동남권>강남구' 처럼 시도 > 권역들 > 시군구 순이다.
- 첫 마디가 시도 약칭이 아니면(예: 시도 없는 '중구') 추측하지 않고 격리한다. 단 '수도권'·'5대광역시' 같은 한 마디 집계 분류는 권역.
- 마지막 마디가 그 시도의 시군구 이름(일반구는 '수원시장안구' 처럼 붙여 쓴 이름도)과 정확히 1개 맞으면 sgg.
- 시군구처럼 보이는데(구·시·군으로 끝남) 맞는 것이 없거나 여러 개면 격리, 그 밖의 중간 마디는 권역(zone).
"""
from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[2]
LAWD_CSV = ROOT / "sdd" / "00_sources" / "reference" / "lawd_sgg.csv"

SIDO_SHORT = {"서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구", "인천광역시": "인천",
              "광주광역시": "광주", "대전광역시": "대전", "울산광역시": "울산", "세종특별자치시": "세종",
              "경기도": "경기", "강원특별자치도": "강원", "충청북도": "충북", "충청남도": "충남",
              "전북특별자치도": "전북", "전남광주통합특별시": "전남광주", "경상북도": "경북", "경상남도": "경남",
              "제주특별자치도": "제주"}


class RegionMap(NamedTuple):
    """매핑 결과. level: nation·sido·zone·sgg, status: ok·zone·quarantine, reason: 격리 사유."""

    level: str
    region_code: str | None
    status: str
    reason: str = ""


@lru_cache(maxsize=1)
def _rows() -> list[dict]:
    """법정 시군구 표(코드·시도명·시군구명)."""
    with LAWD_CSV.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


@lru_cache(maxsize=1)
def _short_to_full() -> dict[str, str]:
    """시도 약칭 → 정식 이름(정식 이름 자체도 받는다)."""
    out = {short: full for full, short in SIDO_SHORT.items()}
    out.update({full: full for full in SIDO_SHORT})
    return out


def sido_code(sido_full: str) -> str | None:
    """시도의 2자리 코드(그 시도 시군구 코드의 앞 2자리)."""
    codes = {r["lawd_cd"][:2] for r in _rows() if r["시도명"] == sido_full}
    return codes.pop() if len(codes) == 1 else None


def map_class(fullnm: str) -> RegionMap:
    """R-ONE 분류 전체 이름을 법정 시군구 코드로 바꾼다. 모호하거나 모르면 격리(추측하지 않음)."""
    parts = [p.strip() for p in (fullnm or "").split(">") if p.strip()]
    if parts == ["전국"]:
        return RegionMap("nation", "nation", "ok")
    if not parts:
        return RegionMap("zone", None, "quarantine", "이름 없음")
    sido = _short_to_full().get(parts[0])
    if sido is None:
        if len(parts) == 1 and (not parts[0].endswith(("구", "시", "군")) or any(ch.isdigit() for ch in parts[0])):
            return RegionMap("zone", None, "zone")       # '수도권'·'5대광역시' 같은 집계 분류(실측 2026-12-01) — 격리 아님
        return RegionMap("sgg", None, "quarantine", f"시도를 알 수 없음: {parts[0]}")
    if len(parts) == 1:
        code = sido_code(sido)
        return RegionMap("sido", code, "ok") if code else RegionMap("sido", None, "quarantine", "시도 코드 없음")
    last = parts[-1]
    names = {last, parts[-2] + last} if len(parts) >= 3 else {last}
    hits = [r["lawd_cd"] for r in _rows() if r["시도명"] == sido and r["시군구명"] in names]
    if len(hits) == 1:
        return RegionMap("sgg", hits[0], "ok")
    if len(hits) > 1:
        return RegionMap("sgg", None, "quarantine", f"동명 시군구 {len(hits)}곳: {last}")
    if last.endswith(("구", "시", "군")):
        return RegionMap("sgg", None, "quarantine", f"법정 시군구에 없음: {last}")
    return RegionMap("zone", None, "zone")
