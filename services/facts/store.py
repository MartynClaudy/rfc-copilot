"""정형 저장소(mart.trades)와 deal_facts — 답변 숫자의 유일한 원천(ADR-104, facts_feature_spec AC-5·11~13).

로컬은 sqlite3, 운영은 PostgreSQL 16 을 쓴다. SQL 은 두 엔진에 공통인 문법만 쓰고, 값은 모두 바인딩한다.
조회 SQL 은 SELECT 1문 + LIMIT(≤ 200)만 쓴다(rfc_reader 역할 상당, PPT 21장 RTB-4).
"""
from __future__ import annotations

import hashlib
import sqlite3
import threading
from pathlib import Path

from services.ingest import parser

SOURCE_MOLIT = "국토교통부 실거래가 공개자료(공공데이터포털)"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS trades (
  row_hash TEXT PRIMARY KEY,
  kind TEXT NOT NULL, region_code TEXT NOT NULL, umd_nm TEXT, complex_name TEXT, jibun TEXT,
  area_m2 REAL NOT NULL, area_pyeong REAL NOT NULL, floor INTEGER,
  deal_date TEXT NOT NULL, deal_ym TEXT NOT NULL,
  amount_won INTEGER NOT NULL CHECK (amount_won > 0),
  is_cancelled INTEGER NOT NULL, cancel_day TEXT, land_leasehold INTEGER NOT NULL,
  batch_id TEXT NOT NULL
)"""

# 집계 대상 조건(해제·토지임대부 제외)은 이 한 곳에만 둔다. 값은 전부 바인딩(:name).
_WHERE = """kind = :kind AND region_code = :lawd_cd AND deal_ym BETWEEN :ym_from AND :ym_to
  AND area_m2 BETWEEN :area_min AND :area_max AND (:umd = '' OR umd_nm = :umd)"""
_FACT_SQL = {
    "agg": f"SELECT COUNT(*), MIN(amount_won), MAX(amount_won) FROM trades WHERE {_WHERE} "
           "AND is_cancelled = 0 AND land_leasehold = 0 LIMIT 1",
    "median": f"SELECT amount_won FROM trades WHERE {_WHERE} AND is_cancelled = 0 AND land_leasehold = 0 "
              "ORDER BY amount_won LIMIT 1 OFFSET :offset",
    "cancelled": f"SELECT COUNT(*) FROM trades WHERE {_WHERE} AND is_cancelled = 1 LIMIT 1",
    # 계보: 이 집계에 들어간 행의 batch_id(응답 → 원천 파일 역추적, AC-10 · PPT 63장)
    "batches": f"SELECT DISTINCT batch_id FROM trades WHERE {_WHERE} AND is_cancelled = 0 AND land_leasehold = 0 "
               "ORDER BY batch_id LIMIT 200",
}
_HASH_FIELDS = ("kind", "region_code", "umd_nm", "jibun", "complex_name", "area_m2", "floor", "deal_date",
                "amount_won")


def _ym_label(ym: str) -> str:
    return f"{int(ym[:4])}년 {int(ym[4:])}월"


class DealStore:
    """실거래 정형 저장소. ingest_xml 로 적재하고 deal_facts 로만 수치를 꺼낸다."""

    def __init__(self, path: str = ":memory:") -> None:
        """저장소를 연다(기본: 메모리). check_same_thread=False 는 로컬 HTTP 서버의 스레드 공유용."""
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.execute(_SCHEMA)
        # 수집 기록(결정 X13 — 역산 조회가 같은 달을 API 로 다시 부르지 않게). 0건 달도 '수집함'으로 남긴다
        self.conn.execute("CREATE TABLE IF NOT EXISTS collected_months (region_code TEXT NOT NULL, ym TEXT NOT NULL, "
                          "kind TEXT NOT NULL, PRIMARY KEY (region_code, ym, kind))")
        self.lock = threading.RLock()   # 연결 하나를 여러 스레드(보고서 분석가·HTTP 요청)가 함께 쓰므로 직렬화한다

    def ingest_xml(self, xml_text: str, batch_id: str, kind: str = "trade") -> int:
        """응답 1건을 파싱·정규화해 upsert 한다. 같은 응답을 다시 넣어도 행 수가 같다(AC-5). 적재 행 수를 돌려준다."""
        rows = [parser.normalize_trade(item, kind) for item in parser.parse_trade_xml(xml_text)]
        seen: dict[str, int] = {}
        with self.conn:
            for row in rows:
                base = hashlib.sha256("|".join(str(row[f]) for f in _HASH_FIELDS).encode("utf-8")).hexdigest()[:24]
                seen[base] = seen.get(base, 0) + 1          # 같은 내용의 거래(일괄 거래)는 순번으로 보존
                row_hash = f"{base}-{seen[base]}"
                self.conn.execute(
                    "INSERT INTO trades VALUES (:row_hash,:kind,:region_code,:umd_nm,:complex_name,:jibun,:area_m2,"
                    ":area_pyeong,:floor,:deal_date,:deal_ym,:amount_won,:is_cancelled,:cancel_day,:land_leasehold,"
                    ":batch_id) ON CONFLICT(row_hash) DO UPDATE SET is_cancelled=excluded.is_cancelled, "
                    "cancel_day=excluded.cancel_day, batch_id=excluded.batch_id",
                    {**row, "row_hash": row_hash, "batch_id": batch_id})
        return len(rows)

    def mark_collected(self, lawd_cd: str, ym: str, kind: str = "trade") -> None:
        """(시군구, 월, 종류)를 수집함으로 기록한다(거래 0건이어도)."""
        with self.lock:
            self.conn.execute("INSERT OR IGNORE INTO collected_months VALUES (?,?,?)", (lawd_cd, ym, kind))
            self.conn.commit()

    def is_collected(self, lawd_cd: str, ym: str, kind: str = "trade") -> bool:
        """그 달을 이미 수집했는지."""
        with self.lock:
            return self.conn.execute("SELECT 1 FROM collected_months WHERE region_code=? AND ym=? AND kind=? LIMIT 1",
                                     (lawd_cd, ym, kind)).fetchone() is not None

    def count(self) -> int:
        """저장된 전체 행 수(시험·운영 점검용)."""
        return self.conn.execute("SELECT COUNT(*) FROM trades LIMIT 1").fetchone()[0]

    def row_hashes(self) -> list[str]:
        """저장된 row_hash 목록(시험용, 최대 200건)."""
        return [r[0] for r in self.conn.execute("SELECT row_hash FROM trades ORDER BY row_hash LIMIT 200")]

    def _paged(self, sql: str, params: dict) -> list[tuple]:
        """SELECT 결과를 200행씩 끊어 모두 읽는다(조회 SQL 은 LIMIT ≤ 200 규칙, AC-13)."""
        rows: list[tuple] = []
        offset = 0
        with self.lock:
            return self._paged_locked(sql, params, rows, offset)

    def _paged_locked(self, sql: str, params: dict, rows: list[tuple], offset: int) -> list[tuple]:
        """잠금을 잡은 상태에서 200행씩 읽는다."""
        while True:
            page = self.conn.execute(sql + " LIMIT 200 OFFSET :off", {**params, "off": offset}).fetchall()
            rows += page
            if len(page) < 200:
                return rows
            offset += 200

    def card_rows(self, kind: str = "trade") -> list[tuple]:
        """카드화용 행(토지임대부 제외): (시군구, 법정동, 단지, ㎡, 계약년월, 원, 해제 여부). 카드 숫자는 설명용이다."""
        return self._paged("SELECT region_code, umd_nm, complex_name, area_m2, deal_ym, amount_won, is_cancelled "
                           "FROM trades WHERE kind = :kind AND land_leasehold = 0 "
                           "ORDER BY region_code, umd_nm, complex_name, area_m2, deal_ym, amount_won, row_hash",
                           {"kind": kind})

    def batch_ids_for(self, lawd_cd: str, deal_ym: str) -> list[str]:
        """시군구·계약년월 행의 batch_id 목록(계보 확인용)."""
        return [r[0] for r in self._paged("SELECT DISTINCT batch_id FROM trades WHERE region_code = :c AND "
                                          "deal_ym = :ym ORDER BY batch_id", {"c": lawd_cd, "ym": deal_ym})]

    def dong_counts(self, kind: str = "trade") -> list[tuple[str, str, int]]:
        """(시군구 코드, 법정동, 집계 대상 거래 수) 목록 — 질문 가이드·질의 분해의 법정동 원천(AC-49·50)."""
        return self._paged("SELECT region_code, umd_nm, COUNT(*) FROM trades WHERE kind = :kind AND umd_nm <> '' "
                           "AND is_cancelled = 0 AND land_leasehold = 0 GROUP BY region_code, umd_nm "
                           "ORDER BY region_code, umd_nm", {"kind": kind})

    def dong_index(self, kind: str = "trade") -> dict[str, list[str]]:
        """법정동 이름 → 그 이름이 있는 시군구 코드 목록(동명이동이면 2개 이상)."""
        index: dict[str, list[str]] = {}
        for lawd_cd, umd, _ in self.dong_counts(kind):
            index.setdefault(umd, []).append(lawd_cd)
        return index

    def area_buckets(self, ym_from: str, ym_to: str, kind: str = "trade") -> list[tuple[str, str, int, int]]:
        """기간 안 (시군구, 법정동, 평형대(10평 단위), 거래 수) — 답이 나오는 예시 질문 후보를 고르는 데 쓴다."""
        return self._paged("SELECT region_code, umd_nm, CAST(area_pyeong / 10 AS INTEGER) AS b, COUNT(*) AS n "
                           "FROM trades WHERE kind = :kind AND deal_ym BETWEEN :ym_from AND :ym_to AND umd_nm <> '' "
                           "AND is_cancelled = 0 AND land_leasehold = 0 GROUP BY region_code, umd_nm, b "
                           "ORDER BY region_code, n DESC, umd_nm, b",
                           {"kind": kind, "ym_from": ym_from, "ym_to": ym_to})

    @staticmethod
    def fact_queries() -> list[str]:
        """deal_facts 가 쓰는 SQL 원문 목록(값이 박혀 있지 않은지 시험으로 확인, AC-13)."""
        return list(_FACT_SQL.values())

    def deal_facts(self, lawd_cd: str, ym_from: str, ym_to: str, kind: str = "trade",
                   area_min: float = 0.0, area_max: float = 10_000.0, umd: str = "") -> dict:
        """조건에 맞는 거래의 건수·중위(하위 중위)·최저·최고·해제 건수를 SQL 로 계산한다. 0건이면 no_data=True(오류 아님)."""
        p = {"kind": kind, "lawd_cd": lawd_cd, "ym_from": ym_from, "ym_to": ym_to,
             "area_min": float(area_min), "area_max": float(area_max), "umd": umd or ""}
        with self.lock:
            return self._deal_facts_locked(p, lawd_cd, ym_from, ym_to, kind, area_min, area_max, umd)

    def _deal_facts_locked(self, p: dict, lawd_cd, ym_from, ym_to, kind, area_min, area_max, umd) -> dict:
        """잠금을 잡은 상태에서 집계한다."""
        cnt, lo, hi = self.conn.execute(_FACT_SQL["agg"], p).fetchone()
        cancelled = self.conn.execute(_FACT_SQL["cancelled"], p).fetchone()[0]
        median = None
        if cnt:
            median = self.conn.execute(_FACT_SQL["median"], {**p, "offset": (cnt - 1) // 2}).fetchone()[0]
        batch_ids = [r[0] for r in self.conn.execute(_FACT_SQL["batches"], p)]
        return {
            "query": {"lawd_cd": lawd_cd, "umd": umd, "ym_from": ym_from, "ym_to": ym_to, "kind": kind,
                      "area_min": float(area_min), "area_max": float(area_max)},
            "count": cnt, "median_won": median, "min_won": lo, "max_won": hi,
            "cancelled_count": cancelled, "no_data": cnt == 0, "batch_ids": batch_ids,
            "source": SOURCE_MOLIT,
            "base_month": _ym_label(ym_from) if ym_from == ym_to else f"{_ym_label(ym_from)}~{_ym_label(ym_to)}",
        }


def load_fixtures(store: DealStore, folder: Path) -> int:
    """폴더의 trade_*.xml 픽스처를 모두 적재한다(로컬 시연·시험용). 적재 행 수 합계를 돌려준다."""
    total = 0
    for path in sorted(Path(folder).glob("trade_*.xml")):
        total += store.ingest_xml(path.read_text(encoding="utf-8"), batch_id=f"fixture:{path.stem}")
        parts = path.stem.split("_")          # trade_<시군구>_<YYYYMM>[_접미사]
        if len(parts) >= 3:
            store.mark_collected(parts[1], parts[2])
    return total
