"""질의 분해 — 시세 질문을 지역·면적·기간·거래 종류로 나눈다(PPT 29장 P2, 31장).

예: "개포동 30평대 요즘 매매가" → lawd_cd 11680 · umd 개포동 · 99~132㎡ · 최근 3개월 · 매매.
지역 사전은 시군구 코드표(sdd/00_sources/reference/lawd_sgg.csv)와, 슬라이스 S1 픽스처 범위의 법정동 표만 쓴다.
운영에서는 법정동 코드표 전체로 바꾼다(슬라이스 S2).
"""
from __future__ import annotations

import csv
import datetime as dt
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from services.common.units import PYEONG_M2

ROOT = Path(__file__).resolve().parents[2]
LAWD_CSV = ROOT / "sdd" / "00_sources" / "reference" / "lawd_sgg.csv"

# 슬라이스 S1 범위의 법정동 → 시군구 코드(픽스처와 같은 범위). 운영 전 법정동 코드표로 교체.
UMD_TO_SGG = {"개포동": "11680", "대치동": "11680", "도곡동": "11680", "역삼동": "11680", "삼성동": "11680"}
PRICE_WORDS = re.compile(r"매매가|시세|가격|실거래|얼마")


@dataclass
class PriceQuery:
    """분해된 시세 질의. args 는 deal_facts 인자, label 은 답변 문장용 표기."""

    lawd_cd: str
    umd: str
    ym_from: str
    ym_to: str
    kind: str
    area_min: float
    area_max: float
    region_label: str
    area_label: str
    kind_label: str

    def args(self) -> dict:
        """deal_facts 호출 인자."""
        return {"lawd_cd": self.lawd_cd, "umd": self.umd, "ym_from": self.ym_from, "ym_to": self.ym_to,
                "kind": self.kind, "area_min": self.area_min, "area_max": self.area_max}


@lru_cache(maxsize=1)
def _sgg_table() -> dict[str, tuple[str, str]]:
    """시군구 코드 → (시도명, 시군구명)."""
    with LAWD_CSV.open(encoding="utf-8-sig") as f:
        return {r["lawd_cd"]: (r["시도명"], r["시군구명"]) for r in csv.DictReader(f)}


def _short_sido(name: str) -> str:
    return {"서울특별시": "서울", "부산광역시": "부산", "인천광역시": "인천"}.get(name, name)


def _months_back(today: dt.date, n: int) -> tuple[str, str]:
    """오늘이 속한 달을 포함해 최근 n개월의 (시작 YYYYMM, 끝 YYYYMM)."""
    y, m = today.year, today.month
    idx = y * 12 + (m - 1) - (n - 1)
    return f"{idx // 12:04d}{idx % 12 + 1:02d}", f"{y:04d}{m:02d}"


def decompose(question: str, today: dt.date) -> PriceQuery | None:
    """시세 질문이면 PriceQuery 를, 아니면 None 을 돌려준다(지역을 모르면 None — 추측하지 않는다)."""
    if not PRICE_WORDS.search(question):
        return None
    umd = next((name for name in UMD_TO_SGG if name in question), "")
    if not umd:
        return None
    lawd_cd = UMD_TO_SGG[umd]
    sido, sgg = _sgg_table().get(lawd_cd, ("", ""))
    m = re.search(r"(\d)0평대", question)
    if m:
        lo_py = int(m.group(1)) * 10
        area_min, area_max = float(int(lo_py * PYEONG_M2)), float(int((lo_py + 10) * PYEONG_M2))
        area_label = f"전용 {int(area_min)}~{int(area_max)}㎡({lo_py}평대)"
    else:
        area_min, area_max, area_label = 0.0, 10_000.0, "전체 면적"
    # '요즘·최근'이든 기간 언급이 없든 기본은 최근 3개월(PPT 29·31장 — 최근 3개월은 매일 재수집 범위)
    ym_from, ym_to = _months_back(today, 3)
    kind, kind_label = ("rent", "전월세") if re.search(r"전세|월세", question) else ("trade", "매매")
    return PriceQuery(lawd_cd, umd, ym_from, ym_to, kind, area_min, area_max,
                      region_label=f"{_short_sido(sido)} {sgg} {umd}".strip(), area_label=area_label,
                      kind_label=kind_label)
