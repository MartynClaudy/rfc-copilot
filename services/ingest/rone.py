"""R-ONE 통계 수집기(stats_feature_spec AC-54~57 · 07_integration §2.1) — 한국부동산원 아파트 가격 지수.

- 호스트·경로는 www.reb.or.kr/r-one/openapi/ 로 고정한다(SSRF 방지). 네트워크(fetch)·대기(sleep)는 주입한다(시험 결정성).
- 응답은 JSON 인데 Content-Type 이 text/html 로 온다(2026-12-01 실측) → 헤더를 보지 않고 본문을 JSON 으로 해석한다.
- 결과 코드: INFO-000 정상 · INFO-200 데이터 없음(빈 결과, 접근 실패 아님) · ERROR-300 요청 오류(재시도 0, 그 요청만 실패)
  · ERROR-290 인증키 오류(재시도 0, 동기화 전체 중단) · 그 밖의 코드·네트워크 오류는 일시 오류로 재시도 ≤ 2회(1초 × 회차).
- 인증키는 인자 또는 환경변수 RONE_API_KEY(운영은 Key Vault)에서만 받는다. 요청 인자 KEY 가 URL 에 실리므로
  키·URL 은 로그·오류·원본 보관 파일 어디에도 남기지 않는다(앞 4자 + ****).
- 일일 예산 기본 1,000회(결정 X12 — R-ONE 일일 한도 문서 미확인이라 보수값).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import time
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

BASE = "https://www.reb.or.kr/r-one/openapi/"
STAT_TABLES = {
    # 내부 이름 → R-ONE 통계표(결정 X12: 처음엔 아파트 매매가격지수 하나)
    "apt_trade_index": {"statbl_id": "A_2024_00045", "label": "아파트 매매가격지수", "cycle": "MM"},
}
DEFAULT_BUDGET = 1000
OK, NO_DATA, REQUEST_ERROR, AUTH_ERROR = "INFO-000", "INFO-200", "ERROR-300", "ERROR-290"


def mask_key(key: str) -> str:
    """키를 앞 4자 + **** 로만 보여 준다."""
    return (key[:4] + "****") if key else "(없음)"


def default_fetch(endpoint: str, params: dict, timeout: float) -> str:
    """실제 HTTPS GET(운영·실호출 검증에서만). 호스트 고정."""
    url = BASE + endpoint + ".do?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=timeout) as resp:   # noqa: S310 - 호스트 고정
        return resp.read().decode("utf-8")


def parse_body(endpoint: str, body: str) -> dict:
    """응답 본문 → {code, message, total, rows}. 성공은 {엔드포인트:[{head},{row}]}, 실패는 {RESULT}."""
    d = json.loads(body)
    if endpoint in d:
        head, rows = d[endpoint][0]["head"], d[endpoint][1]["row"]
        res = head[1]["RESULT"]
        return {"code": res["CODE"], "message": res["MESSAGE"], "total": int(head[0]["list_total_count"]), "rows": rows}
    res = d.get("RESULT") or {}
    return {"code": res.get("CODE", "UNKNOWN"), "message": res.get("MESSAGE", ""), "total": 0, "rows": []}


@dataclass
class RoneReport:
    """수집 결과. no_data·failed 는 (분류 ID, 코드) 목록, errors 는 키를 지운 오류 문장."""

    rows: int = 0
    batch_ids: list[str] = field(default_factory=list)
    no_data: list[tuple[int, str]] = field(default_factory=list)
    failed: list[tuple[int, str]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    stopped: bool = False
    stop_code: str = ""
    calls: int = 0


class _Stop(Exception):
    """동기화 전체 중단 신호(인증키 오류·예산 초과)."""

    def __init__(self, code: str) -> None:
        """중단 코드를 담는다."""
        super().__init__(code)
        self.code = code


class RoneCollector:
    """R-ONE 수집기. sync() 로 분류(지역)별 월 지수를 받아 StatStore 에 적재한다."""

    def __init__(self, fetch: Callable[[str, dict, float], str] | None = None, key: str | None = None,
                 sleep: Callable[[float], None] = time.sleep, daily_budget: int = DEFAULT_BUDGET,
                 raw_dir: Path | str | None = None, timeout: float = 20.0) -> None:
        """키는 인자 또는 환경변수 RONE_API_KEY 에서만 받는다."""
        self.fetch = fetch or default_fetch
        self._key = key if key is not None else os.environ.get("RONE_API_KEY", "")
        self.sleep = sleep
        self.budget = daily_budget
        self.raw_dir = Path(raw_dir) if raw_dir else None
        self.timeout = timeout
        self.calls = 0

    def _clean(self, text: str) -> str:
        """오류 문장에서 키 원문과 KEY 쿼리 값을 지운다."""
        if self._key:
            text = text.replace(self._key, mask_key(self._key))
        return re.sub(r"(KEY=)[^&\s]+", r"\1****", text)

    def _call(self, endpoint: str, params: dict) -> dict:
        """1회 호출(예산 확인 → 일시 오류 재시도 ≤ 2). 인증키 오류는 _Stop, 요청 오류는 그대로 돌려준다."""
        last_error = ""
        for attempt in range(3):
            if self.calls >= self.budget:
                raise _Stop("budget")
            self.calls += 1
            try:
                res = parse_body(endpoint, self.fetch(endpoint, {**params, "KEY": self._key}, self.timeout))
            except (ConnectionError, TimeoutError, OSError, ValueError) as exc:
                last_error = self._clean(f"{endpoint} 접근 실패: {type(exc).__name__}: {exc}")
                res = None
            if res is not None:
                if res["code"] == AUTH_ERROR:
                    raise _Stop(AUTH_ERROR)
                if res["code"] in (OK, NO_DATA, REQUEST_ERROR):
                    return res
                last_error = self._clean(f"{endpoint} 결과 {res['code']} {res['message']}")
            if attempt < 2:
                self.sleep(1.0 * (attempt + 1))
        return {"code": "access", "message": last_error, "total": 0, "rows": []}

    def sync(self, stats, stat_key: str, ym_from: str, ym_to: str, cls_ids: list[int],
             fetched: dt.date | None = None) -> RoneReport:
        """분류마다 기간 데이터를 받아 적재한다. 페이지는 pSize 1000 단위로 total 까지."""
        spec = STAT_TABLES[stat_key]
        rep = RoneReport()
        fetched_at = (fetched or dt.date.today()).isoformat()
        try:
            for cls_id in cls_ids:
                batch_id = f"rone-{spec['statbl_id']}-{cls_id}-{ym_from}-{ym_to}-{uuid.uuid4().hex[:8]}"
                got, page, rows = 0, 1, []
                while True:
                    res = self._call("SttsApiTblData", {"Type": "json", "pIndex": page, "pSize": 1000,
                                                        "STATBL_ID": spec["statbl_id"], "DTACYCLE_CD": spec["cycle"],
                                                        "CLS_ID": cls_id, "START_WRTTIME": ym_from, "END_WRTTIME": ym_to})
                    if res["code"] == NO_DATA:
                        rep.no_data.append((cls_id, NO_DATA))
                        break
                    if res["code"] != OK:
                        rep.failed.append((cls_id, res["code"]))
                        if res["message"]:
                            rep.errors.append(res["message"])
                        break
                    self._keep_raw(batch_id, page, res)
                    rows += res["rows"]
                    got += len(res["rows"])
                    if got >= res["total"] or not res["rows"]:
                        break
                    page += 1
                if rows:
                    rep.rows += stats.upsert(stat_key, rows, batch_id=batch_id, fetched_at=fetched_at)
                    rep.batch_ids.append(batch_id)
        except _Stop as stop:
            rep.stopped, rep.stop_code = True, stop.code
            rep.errors.append(self._clean(f"동기화 중단 {stop.code} — 인증키 {mask_key(self._key)}"))
        rep.calls = self.calls
        return rep

    def sync_scope(self, stats, stat_key: str, ym_from: str, ym_to: str, sido_prefix: str = "11",
                   fetched: dt.date | None = None) -> RoneReport:
        """실제 분류 목록(SttsApiTblItm)에서 전국 · 시도(sido_prefix) · 그 시도의 시군구를 골라 수집한다(결정 X12 범위: 전국·서울·서울 25개 구)."""
        from services.common.regions import map_class
        spec = STAT_TABLES[stat_key]
        try:
            items = self._call("SttsApiTblItm", {"Type": "json", "pIndex": 1, "pSize": 1000, "STATBL_ID": spec["statbl_id"]})
        except _Stop as stop:
            rep = RoneReport(stopped=True, stop_code=stop.code, calls=self.calls)
            rep.errors.append(self._clean(f"동기화 중단 {stop.code} — 인증키 {mask_key(self._key)}"))
            return rep
        if items["code"] != OK:
            return RoneReport(failed=[(0, items["code"])], errors=[items["message"]] if items["message"] else [],
                              calls=self.calls)
        cls_ids = []
        for it in items["rows"]:
            m = map_class(it.get("ITM_FULLNM", ""))
            code = m.region_code or ""
            if m.status == "ok" and (m.level == "nation" or code == sido_prefix
                                     or (m.level == "sgg" and code.startswith(sido_prefix))):
                cls_ids.append(int(it["ITM_ID"]))
        return self.sync(stats, stat_key, ym_from, ym_to, cls_ids, fetched=fetched)

    def _keep_raw(self, batch_id: str, page: int, res: dict) -> None:
        """원본(행)만 보관한다 — 요청 URL·키는 담지 않는다."""
        if not self.raw_dir:
            return
        d = self.raw_dir / batch_id
        d.mkdir(parents=True, exist_ok=True)
        (d / f"page-{page}.json").write_text(json.dumps({"total": res["total"], "row": res["rows"]}, ensure_ascii=False),
                                             encoding="utf-8", newline="\n")
