"""통계 사실 저장소(stat_facts) — R-ONE 아파트 가격 지수(stats_feature_spec AC-54·58·59·62·63, 데이터 계약 stat_facts_contract.md).

지수·변동률도 숫자이므로 실거래와 같은 규칙(ADR-104)을 따른다: 답변 숫자는 이 표의 SQL 값만 쓴다.
- 실거래 저장소(DealStore)와 같은 연결·잠금을 쓴다(한 저장소, 표만 다름). 조회 SQL 은 SELECT 1문 + LIMIT ≤ 200.
- 자연키 (statbl_id, cls_id, ym). 재수집은 덮어쓰고, 값이 바뀌면 stat_revisions 에 이전 값을 남긴다(R-ONE 은 과거 값을 개정할 수 있다).
- 분류 이름 → 법정 시군구 코드는 services/common/regions.map_class 한 곳에서. 격리(모호·미매핑)는 적재하지 않고 건수로 보고.
- 최신 시점은 통계표 메타데이터(DATA_END_YY — 실측 2024 표기)가 아니라 적재된 ym 최댓값으로 판단한다.
- 소스가 꺼져 있으면(키 없음·적재 0) stat_facts 는 no_data + reason=source_disabled 를 돌려준다(AC-63).
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from services.common.regions import map_class
from services.facts.policy import STALE_MARK, STALE_MONTHS, index_is_stale  # noqa: F401 — 최신성 규칙은 정책 한 곳
from services.ingest.rone import STAT_TABLES, parse_body

SOURCE_RONE = "한국부동산원 R-ONE 부동산통계"

_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS stat_facts (
  statbl_id TEXT NOT NULL, stat_key TEXT NOT NULL, cls_id INTEGER NOT NULL, cls_fullnm TEXT NOT NULL,
  region_code TEXT, region_level TEXT NOT NULL, ym TEXT NOT NULL, value REAL NOT NULL CHECK (value > 0),
  unit TEXT NOT NULL, batch_id TEXT NOT NULL, fetched_at TEXT NOT NULL, source TEXT NOT NULL CHECK (source = 'rone'),
  PRIMARY KEY (statbl_id, cls_id, ym))""",
    """CREATE TABLE IF NOT EXISTS stat_revisions (
  statbl_id TEXT NOT NULL, cls_id INTEGER NOT NULL, ym TEXT NOT NULL, old_value REAL NOT NULL, new_value REAL NOT NULL,
  batch_id TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS stat_quarantine (
  statbl_id TEXT NOT NULL, cls_id INTEGER NOT NULL, cls_fullnm TEXT NOT NULL, reason TEXT NOT NULL, batch_id TEXT NOT NULL,
  PRIMARY KEY (statbl_id, cls_id))""",
]
_SQL = {
    "series": "SELECT ym, value, unit, batch_id, fetched_at, cls_fullnm FROM stat_facts "
              "WHERE stat_key = :stat_key AND region_code = :region AND ym BETWEEN :ym_from AND :ym_to "
              "ORDER BY ym LIMIT 200",
    "base": "SELECT ym FROM stat_facts WHERE stat_key = :stat_key AND value = 100 ORDER BY ym DESC LIMIT 1",
    "latest": "SELECT MAX(ym) FROM stat_facts WHERE stat_key = :stat_key LIMIT 1",
}


def _ym_label(ym: str) -> str:
    return f"{int(ym[:4])}년 {int(ym[4:])}월"


def _months_between(a: str, b: str) -> int:
    """YYYYMM a → b 의 개월 수(b - a)."""
    return (int(b[:4]) * 12 + int(b[4:])) - (int(a[:4]) * 12 + int(a[4:]))


class StatStore:
    """R-ONE 지수 정형 표. upsert 로 적재하고 stat_facts 로만 수치를 꺼낸다."""

    def __init__(self, deal_store) -> None:
        """실거래 저장소의 연결·잠금을 함께 쓴다. 적재 전에는 꺼진 상태(source_disabled)."""
        self.conn = deal_store.conn
        self.lock = deal_store.lock
        self.enabled = False
        self.mode = "off"          # off(소스 없음) · fixture(시험용 가상) · live(R-ONE 실데이터)
        self.sync_state = ""       # live 일 때: syncing · ready · failed
        self.sync_summary: dict = {}
        with self.lock:
            for sql in _SCHEMA:
                self.conn.execute(sql)

    @staticmethod
    def queries() -> list[str]:
        """조회 SQL 목록(시험이 SELECT·LIMIT 규칙을 확인한다)."""
        return list(_SQL.values())

    def upsert(self, stat_key: str, rows: list[dict], batch_id: str, fetched_at: str) -> int:
        """R-ONE 데이터 행을 적재한다. 같은 자연키는 덮어쓰고 값이 바뀌면 이력을 남긴다. 적재(매핑된) 행 수를 돌려준다."""
        statbl = STAT_TABLES[stat_key]["statbl_id"]
        n = 0
        with self.lock:
            for r in rows:
                m = map_class(r.get("CLS_FULLNM", ""))
                key = (statbl, int(r["CLS_ID"]), str(r["WRTTIME_IDTFR_ID"]))
                if m.status == "quarantine":
                    self.conn.execute("INSERT OR REPLACE INTO stat_quarantine VALUES (?,?,?,?,?)",
                                      (statbl, key[1], r.get("CLS_FULLNM", ""), m.reason, batch_id))
                    continue
                old = self.conn.execute("SELECT value FROM stat_facts WHERE statbl_id=? AND cls_id=? AND ym=?", key).fetchone()
                value = float(r["DTA_VAL"])
                if old is not None and old[0] != value:
                    self.conn.execute("INSERT INTO stat_revisions VALUES (?,?,?,?,?,?)", (*key, old[0], value, batch_id))
                self.conn.execute(
                    "INSERT OR REPLACE INTO stat_facts VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (statbl, stat_key, key[1], r.get("CLS_FULLNM", ""), m.region_code, m.level, key[2], value,
                     r.get("UI_NM") or "지수", batch_id, fetched_at, "rone"))
                n += 1
            self.conn.commit()
        if n:
            self.enabled = True
        return n

    def status(self) -> dict:
        """상태 점검용(/v1/readyz) — 모드·수집 상태·행 수. 키·URL 은 담지 않는다."""
        return {"mode": self.mode, "enabled": self.enabled, "sync_state": self.sync_state,
                "rows": self.count(), "summary": self.sync_summary}

    def load_fixtures(self, folder: Path, fetched: dt.date) -> int:
        """시험용 가상 픽스처(실제 응답과 같은 구조)를 적재한다(로컬 시연·시험)."""
        self.mode = "fixture"
        total = 0
        for path in sorted(Path(folder).glob("*.json")):
            res = parse_body("SttsApiTblData", path.read_text(encoding="utf-8"))
            if res["rows"]:
                total += self.upsert("apt_trade_index", res["rows"], batch_id=f"fixture:{path.stem}",
                                     fetched_at=fetched.isoformat())
        return total

    # ── 점검용 집계(시험·상태 보고) ──────────────────────────────────────────
    def count(self) -> int:
        """적재 행 수."""
        with self.lock:
            return self.conn.execute("SELECT COUNT(*) FROM stat_facts LIMIT 1").fetchone()[0]

    def revision_count(self) -> int:
        """개정 이력 건수."""
        with self.lock:
            return self.conn.execute("SELECT COUNT(*) FROM stat_revisions LIMIT 1").fetchone()[0]

    def natural_keys(self) -> list[tuple]:
        """자연키 목록."""
        with self.lock:
            return list(self.conn.execute("SELECT statbl_id, cls_id, ym FROM stat_facts ORDER BY 1,2,3 LIMIT 200"))

    def quarantined(self) -> int:
        """격리된 분류 수."""
        with self.lock:
            return self.conn.execute("SELECT COUNT(*) FROM stat_quarantine LIMIT 1").fetchone()[0]

    def zone_rows(self) -> int:
        """권역(zone) 행 수 — 적재는 하되 지역 질의에는 쓰지 않는다."""
        with self.lock:
            return self.conn.execute("SELECT COUNT(*) FROM stat_facts WHERE region_level = 'zone' LIMIT 1").fetchone()[0]

    def card_rows(self) -> list[tuple]:
        """검색 카드용 (stat_key, region_code, 분류 이름, 처음 ym, 마지막 ym) — 숫자 값은 내보내지 않는다."""
        with self.lock:
            return list(self.conn.execute(
                "SELECT stat_key, region_code, cls_fullnm, MIN(ym), MAX(ym) FROM stat_facts "
                "WHERE region_level IN ('nation', 'sido', 'sgg') GROUP BY stat_key, region_code, cls_fullnm "
                "ORDER BY region_code LIMIT 200"))

    def health(self, today: dt.date, stat_key: str = "apt_trade_index") -> dict:
        """수집 상태: 최신 시점과 stale 여부(최신 ym 이 오늘 기준 2개월보다 오래되면 stale — AC-62)."""
        with self.lock:
            latest = self.conn.execute(_SQL["latest"], {"stat_key": stat_key}).fetchone()[0]
        if not latest:
            return {"enabled": self.enabled, "latest": None, "stale": True}
        lag = _months_between(latest, f"{today.year:04d}{today.month:02d}")
        return {"enabled": self.enabled, "latest": latest, "lag_months": lag, "stale": index_is_stale(latest, today)}

    def stat_facts(self, region_code: str, stat_key: str, ym_from: str, ym_to: str) -> dict:
        """지역·기간의 월 지수 값, 최신·직전 값, 전월 대비(%), 기준시점, 출처를 돌려준다(SQL 값만 — AC-59)."""
        query = {"region_code": region_code, "stat_key": stat_key, "ym_from": ym_from, "ym_to": ym_to}
        label = STAT_TABLES.get(stat_key, {}).get("label", stat_key)
        base = {"query": query, "source": f"{SOURCE_RONE}({label})", "stat_label": label, "values": [],
                "latest": None, "previous": None, "mom_change_pct": None, "base_note": "", "unit": "지수",
                "base_month": "", "fetched_at": "", "batch_ids": [], "region_name": "", "no_data": True, "reason": ""}
        if not self.enabled:
            return {**base, "reason": "source_disabled"}
        with self.lock:
            rows = list(self.conn.execute(_SQL["series"], {"stat_key": stat_key, "region": region_code,
                                                           "ym_from": ym_from, "ym_to": ym_to}))
            base_ym = self.conn.execute(_SQL["base"], {"stat_key": stat_key}).fetchone()
        if not rows:
            return {**base, "reason": "no_rows"}
        values = [{"ym": ym, "value": v} for ym, v, *_ in rows]
        latest, prev = values[-1], (values[-2] if len(values) > 1 else None)
        mom = round((latest["value"] - prev["value"]) / prev["value"] * 100, 2) if prev else None
        return {**base, "values": values, "latest": latest, "previous": prev, "mom_change_pct": mom,
                "base_note": f"{_ym_label(base_ym[0])}=100" if base_ym else "", "unit": rows[-1][2],
                "base_month": f"{_ym_label(values[0]['ym'])}~{_ym_label(latest['ym'])}",
                "fetched_at": max(r[4] for r in rows), "batch_ids": sorted({r[3] for r in rows}),
                "region_name": rows[-1][5], "no_data": False, "reason": ""}
