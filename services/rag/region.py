"""지역 색인 — 지역 찾기, 상위 행정구역, 지역 구체성(PPT 26·35장, AC-22).

지역 코드 표기: 시군구 5자리(일반구 포함), 시도 2자리, 집계 지역 "A:<이름>", 전국 "00".
구체성(작을수록 질문 지역에 가깝다): 같은 지역·하위 지역 0 · 상위 시 1 · 시도 3 · 수도권/지방 4 · 전국 5 · 관계없음 99.
이식 원천: rfc-collector hybrid_rag.py 의 RegionIndex(covers·ancestors·expand_terms·specificity).
원천 코드표: sdd/00_sources/reference/lawd_sgg.csv(269행).
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAWD_CSV = ROOT / "sdd" / "00_sources" / "reference" / "lawd_sgg.csv"
CAPITAL = {"11", "28", "41"}   # 수도권 = 서울·인천·경기
SIDO_SHORT = {"서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구", "인천광역시": "인천",
              "광주광역시": "광주", "대전광역시": "대전", "울산광역시": "울산", "세종특별자치시": "세종",
              "경기도": "경기", "충청북도": "충북", "충청남도": "충남", "경상북도": "경북", "경상남도": "경남",
              "제주특별자치도": "제주", "강원특별자치도": "강원", "전북특별자치도": "전북",
              "전남광주통합특별시": "전남광주"}


@dataclass(frozen=True)
class _Row:
    code: str
    sido: str
    name: str
    parent: str   # 상위 시 코드(일반구일 때), 없으면 ""


class RegionIndex:
    """행정구역 코드표 위의 지역 찾기·상위 지역·구체성 계산기."""

    def __init__(self, rows: list[_Row]) -> None:
        """코드표 행 목록으로 만든다(보통은 load())."""
        self.rows = {r.code: r for r in rows}
        self.sido_names = {r.code[:2]: r.sido for r in rows}
        names: dict[str, set[str]] = {}
        for r in rows:
            names.setdefault(r.name, set()).add(r.code)
            if not r.parent and len(r.name) > 2 and r.name[-1] in "시군구":
                names.setdefault(r.name[:-1], set()).add(r.code)      # '춘천시' → '춘천'
        for sido2, full in self.sido_names.items():
            names.setdefault(SIDO_SHORT.get(full, full), set()).add(sido2)
            names.setdefault(full, set()).add(sido2)
        self.names = names

    @classmethod
    @lru_cache(maxsize=1)
    def load(cls) -> "RegionIndex":
        """lawd_sgg.csv 에서 읽는다(상위시 이름 → 상위 시 코드로 바꿔 둔다)."""
        with LAWD_CSV.open(encoding="utf-8-sig") as f:
            raw = list(csv.DictReader(f))
        by_name = {(r["lawd_cd"][:2], r["시군구명"]): r["lawd_cd"] for r in raw}
        rows = [_Row(r["lawd_cd"], r["시도명"], r["시군구명"],
                     by_name.get((r["lawd_cd"][:2], r["상위시"]), "") if r["상위시"] else "") for r in raw]
        return cls(rows)

    def find(self, text: str) -> str | None:
        """문장에서 가장 긴 지역 이름을 찾아 코드를 돌려준다. 같은 이름이 여러 지역이면 None(추측 안 함)."""
        hits = [n for n in self.names if n and n in text]
        if not hits:
            return None
        best = max(hits, key=len)
        codes = self.names[best]
        return next(iter(codes)) if len(codes) == 1 else None

    def ancestors(self, code: str) -> list[str]:
        """구체적인 것부터 일반적인 순서의 상위 지역 목록(자기 자신 제외)."""
        if code == "00":
            return []
        if code.startswith("A:"):
            return ["00"]
        sido = code[:2]
        agg = "A:수도권" if sido in CAPITAL else "A:지방"
        if len(code) == 2:
            return [agg, "00"]
        row = self.rows.get(code)
        chain = [row.parent] if row and row.parent else []
        return chain + [sido, agg, "00"]

    def specificity(self, card_code: str, query_code: str) -> int:
        """카드 지역이 질문 지역에 얼마나 가까운지(0 가장 가까움 · 99 관계없음 — 걸러낸다)."""
        if card_code == query_code or query_code in self.ancestors(card_code):
            return 0                                     # 같은 지역 또는 그 안의 지역
        if card_code in self.ancestors(query_code):
            if card_code == "00":
                return 5
            if card_code.startswith("A:"):
                return 4
            return 3 if len(card_code) == 2 else 1
        return 99

    def label(self, code: str) -> str:
        """카드·답변용 짧은 지역 이름('서울 강남구', '강원', '전국')."""
        if code == "00":
            return "전국"
        if code.startswith("A:"):
            return code[2:]
        if len(code) == 2:
            return SIDO_SHORT.get(self.sido_names.get(code, ""), code)
        row = self.rows.get(code)
        if not row:
            return code
        return f"{SIDO_SHORT.get(row.sido, row.sido)} {row.name}"

    def expand_terms(self, code: str) -> list[str]:
        """질의 확장용 상위 지역 이름(전국 제외) — 참조 구현의 지역 순위 오류를 고친 방식(PPT 32장)."""
        out = [self.label(code)]
        for a in self.ancestors(code):
            if a != "00":
                out.append(self.label(a))
        return out
