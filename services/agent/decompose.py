"""질의 분해 — 시세 질문을 지역·면적·기간·거래 종류로 나눈다(PPT 29장 P2, 31장).

예: "개포동 30평대 요즘 매매가" → lawd_cd 11680 · umd 개포동 · 99~132㎡ · 최근 3개월 · 매매.
법정동 → 시군구 대응은 코드에 박아 두지 않고, 정형 저장소에 실제 거래가 있는 법정동 색인(dong_index)을 쓴다.
같은 이름의 법정동이 여러 구에 있고 질문에 구 이름이 없으면 추측하지 않고 AmbiguousDong 을 돌려준다(AC-51).
"""
from __future__ import annotations

import csv
import datetime as dt
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from services.common.regions import SIDO_SHORT  # 시도 약칭표는 정합 규칙 한 곳(services/common)에만
from services.common.units import PYEONG_M2

ROOT = Path(__file__).resolve().parents[2]
LAWD_CSV = ROOT / "sdd" / "00_sources" / "reference" / "lawd_sgg.csv"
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


@dataclass
class AmbiguousDong:
    """같은 이름의 법정동이 여러 구에 있어 되물어야 하는 경우."""

    name: str
    district_labels: list[str]
    level: str = "dong"      # dong: 동명이동(구를 물음) · sgg: 동명 시군구(시도를 물음 — AC-67)


@lru_cache(maxsize=1)
def sgg_table() -> dict[str, tuple[str, str]]:
    """시군구 코드 → (시도명, 시군구명). 원천: sdd/00_sources/reference/lawd_sgg.csv(269행)."""
    with LAWD_CSV.open(encoding="utf-8-sig") as f:
        return {r["lawd_cd"]: (r["시도명"], r["시군구명"]) for r in csv.DictReader(f)}


def district_label(lawd_cd: str) -> str:
    """'서울 강남구' 같은 짧은 시군구 표기."""
    sido, sgg = sgg_table().get(lawd_cd, ("", lawd_cd))
    return f"{SIDO_SHORT.get(sido, sido)} {sgg}".strip()


def area_range(pyeong_decade: int) -> tuple[float, float]:
    """'N0평대'의 전용면적 범위(㎡). 30평대 → (99.0, 132.0). 가이드와 질의 분해가 같은 계산을 쓴다."""
    return float(int(pyeong_decade * PYEONG_M2)), float(int((pyeong_decade + 10) * PYEONG_M2))


def _months_back(today: dt.date, n: int) -> tuple[str, str]:
    """오늘이 속한 달을 포함해 최근 n개월의 (시작 YYYYMM, 끝 YYYYMM)."""
    y, m = today.year, today.month
    idx = y * 12 + (m - 1) - (n - 1)
    return f"{idx // 12:04d}{idx % 12 + 1:02d}", f"{y:04d}{m:02d}"


def recent_window(today: dt.date) -> tuple[str, str]:
    """'요즘·최근' 또는 기간 언급 없음 = 최근 3개월(PPT 29·31장 — 최근 3개월은 매일 재수집 범위)."""
    return _months_back(today, 3)


def decompose(question: str, today: dt.date, dong_index: dict[str, list[str]] | None = None):
    """시세 질문이면 PriceQuery, 동명이동이면 AmbiguousDong, 시세 질문이 아니거나 지역을 모르면 None(추측 안 함)."""
    if not PRICE_WORDS.search(question):
        return None
    index = dong_index or {}
    umd = max((name for name in index if name in question), key=len, default="")
    if not umd:
        return _district_only(question, today)      # AC-67: 법정동 없이 구만 있는 시세 질문
    candidates = index[umd]
    named = [cd for cd in candidates if sgg_table().get(cd, ("", ""))[1] in question]
    if len(named) == 1:
        lawd_cd = named[0]
    elif len(candidates) == 1:
        lawd_cd = candidates[0]
    else:
        return AmbiguousDong(umd, [district_label(cd) for cd in sorted(candidates)])
    return _query(question, today, lawd_cd, umd)


def _query(question: str, today: dt.date, lawd_cd: str, umd: str) -> PriceQuery:
    """지역이 정해진 뒤 면적·기간·거래 종류를 질문 전체에서 읽어 PriceQuery 를 만든다(여러 지역이 같은 조건을 공유)."""
    m = re.search(r"(\d)0평대", question)
    if m:
        decade = int(m.group(1)) * 10
        area_min, area_max = area_range(decade)
        area_label = f"전용 {int(area_min)}~{int(area_max)}㎡({decade}평대)"
    else:
        area_min, area_max, area_label = 0.0, 10_000.0, "전체 면적"
    ym_from, ym_to = recent_window(today)
    kind, kind_label = ("rent", "전월세") if re.search(r"전세|월세", question) else ("trade", "매매")
    return PriceQuery(lawd_cd, umd, ym_from, ym_to, kind, area_min, area_max,
                      region_label=f"{district_label(lawd_cd)} {umd}".strip(), area_label=area_label,
                      kind_label=kind_label)


def _district_only(question: str, today: dt.date):
    """법정동이 없으면 시군구 이름으로 구 전체를 조회한다(umd 빈 값). 시도 없이 여러 시도에 있는 이름이면 되묻는다."""
    sido_named = [full for full, short in SIDO_SHORT.items() if short in question or full in question]
    matched = {sgg for _, sgg in sgg_table().values() if sgg in question}
    matched = {n for n in matched if not any(n != m and n in m for m in matched)}   # '강남구' 안의 '남구' 제외
    hits = [cd for cd, (sido, sgg) in sgg_table().items() if sgg in matched and (not sido_named or sido in sido_named)]
    if len(hits) == 1:
        return _query(question, today, hits[0], "")
    if len(hits) > 1 and len(matched) == 1:
        return AmbiguousDong(next(iter(matched)), [district_label(cd) for cd in sorted(hits)], level="sgg")
    return None


def decompose_many(question: str, today: dt.date, dong_index: dict[str, list[str]] | None = None) -> list:
    """비교 질문에서 법정동을 나온 순서대로 모두 찾는다. 바로 앞에 구 이름이 있으면 그 구로 정하고,
    동명이동인데 구 이름이 없으면 AmbiguousDong 을 넣는다(추측하지 않음). 결과: PriceQuery·AmbiguousDong 목록."""
    index = dong_index or {}
    taken: list[tuple[int, int]] = []
    found: list[tuple[int, str]] = []
    for name in sorted(index, key=len, reverse=True):
        for m in re.finditer(re.escape(name), question):
            if any(a < m.end() and m.start() < b for a, b in taken):
                continue
            taken.append((m.start(), m.end()))
            found.append((m.start(), name))
    out = []
    for pos, umd in sorted(found):
        before = question[max(0, pos - 8):pos]
        candidates = index[umd]
        named = [cd for cd in candidates if sgg_table().get(cd, ("", ""))[1] and sgg_table()[cd][1] in before]
        if len(named) == 1:
            out.append(_query(question, today, named[0], umd))
        elif len(candidates) == 1:
            out.append(_query(question, today, candidates[0], umd))
        else:
            out.append(AmbiguousDong(umd, [district_label(cd) for cd in sorted(candidates)]))
    return out


STAT_WORDS = re.compile(r"지수|동향|추세|추이|올랐|내렸|상승|하락|변동")


@dataclass
class StatQuery:
    """분해된 지수 질의(stats_feature_spec AC-59). region_code 는 5자리 시군구·시도 2자리·'nation'."""

    region_code: str
    region_label: str
    ym_from: str
    ym_to: str
    stat_key: str = "apt_trade_index"

    def args(self) -> dict:
        """stat_facts 호출 인자."""
        return {"region_code": self.region_code, "stat_key": self.stat_key, "ym_from": self.ym_from, "ym_to": self.ym_to}


def decompose_stat(question: str, today: dt.date) -> StatQuery | None:
    """지수·추세 질문이면 StatQuery. 시군구 이름이 하나로 정해지면 시군구, 시도만 있으면 시도, '전국'이면 전국.
    동명 시군구(예: 중구)인데 시도가 없으면 추측하지 않고 None. 기간은 최근 6개월."""
    if not STAT_WORDS.search(question):
        return None
    ym_from, ym_to = _months_back(today, 6)
    sido_named = [full for full, short in SIDO_SHORT.items() if short in question or full in question]
    matched = {sgg for _, sgg in sgg_table().values() if sgg in question}
    matched = {n for n in matched if not any(n != m and n in m for m in matched)}   # '강남구' 안의 '남구' 같은 부분 일치 제거
    hits = [cd for cd, (sido, sgg) in sgg_table().items()
            if sgg in matched and (not sido_named or sido in sido_named)]
    if len(hits) == 1:
        return StatQuery(hits[0], district_label(hits[0]), ym_from, ym_to)
    if len(hits) > 1:
        return None
    if len(sido_named) == 1:
        code = next((cd[:2] for cd, (sido, _) in sgg_table().items() if sido == sido_named[0]), None)
        return StatQuery(code, SIDO_SHORT[sido_named[0]], ym_from, ym_to) if code else None
    if "전국" in question:
        return StatQuery("nation", "전국", ym_from, ym_to)
    return None
