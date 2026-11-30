"""실거래가 수집기(RC-10, T2) — 시군구 × 계약년월 단위 수집, 오류 코드 처리, 일일 예산, 키 비노출, batch_id 계보.

정본: sdd/01_planning/07_integration/README.md (AC-6·7·10).
- 호스트는 apis.data.go.kr 로 고정한다(SSRF 방지). 네트워크(fetch)·대기(sleep)는 주입한다(시험 결정성).
- 결과 코드: 01·02·04·05·23 재시도 ≤ 2회(1초 × 회차), 20·22·30·31·32 동기화 전체 중단, 03 빈 목록.
- 일일 예산(재시도 포함, 기본 5,000)을 넘으면 멈춘다.
- serviceKey 는 로그·예외·오류 기록·원본 보관 파일 어디에도 남기지 않는다(앞 4자 + ****).
- 수집 1건마다 batch_id 를 만들고 원본 응답을 raw/<batch_id>/page-<n>.xml 로 보관한다.
현재 범위: 매매(trade). 전월세 정규화(보증금·월세)는 다음 단계에서 추가한다.
"""
from __future__ import annotations

import logging
import os
import re
import time
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from services.ingest import parser

HOST = "apis.data.go.kr"
PATHS = {"trade": "/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade",
         "rent": "/1613000/RTMSDataSvcAptRent/getRTMSDataSvcAptRent"}
NUM_OF_ROWS = 1000
MAX_RETRIES = 2
RETRY_CODES = parser.RETRY_CODES | {"23"}   # 23(초당 한도)은 결정 X2 전까지 일시 오류로 본다
log = logging.getLogger("rfc.ingest")


def mask_key(key: str) -> str:
    """키를 앞 4자 + **** 로만 보여 준다."""
    return (key[:4] + "****") if key else "(없음)"


def default_fetch(host: str, path: str, params: dict, timeout: float) -> str:
    """실제 HTTPS GET. 운영 수집에서만 쓰인다(시험은 가짜 fetch 주입)."""
    url = f"https://{host}{path}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=timeout) as resp:   # noqa: S310 - 호스트 고정
        return resp.read().decode("utf-8")


@dataclass
class SyncReport:
    """수집 결과. failed 는 (시군구, 계약년월, 코드) 목록, errors 는 키를 지운 오류 문장."""

    rows: int = 0
    batch_ids: list[str] = field(default_factory=list)
    failed: list[tuple[str, str, str]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    stopped: bool = False
    stop_code: str = ""
    calls: int = 0


class _Stop(Exception):
    """동기화 전체 중단 신호(코드 또는 예산)."""

    def __init__(self, code: str) -> None:
        """중단 사유 코드."""
        super().__init__(code)
        self.code = code


class Collector:
    """실거래가 수집기. sync() 로 시군구 × 계약년월 목록을 수집해 저장소에 적재한다."""

    def __init__(self, fetch: Callable[[str, str, dict, float], str] | None = None, service_key: str | None = None,
                 sleep: Callable[[float], None] = time.sleep, daily_budget: int | None = None,
                 raw_dir: Path | str | None = None, timeout: float = 10.0) -> None:
        """키는 인자 또는 환경변수 DATA_GO_KR_API_KEY 에서만 받는다. 예산 기본값은 OFFICIAL_DAILY_CALL_LIMIT(5,000)."""
        self.fetch = fetch or default_fetch
        self._key = service_key if service_key is not None else os.environ.get("DATA_GO_KR_API_KEY", "")
        self.sleep = sleep
        self.budget = daily_budget if daily_budget is not None else int(os.environ.get("OFFICIAL_DAILY_CALL_LIMIT", "5000"))
        self.raw_dir = Path(raw_dir) if raw_dir else None
        self.timeout = timeout
        self.calls = 0

    def _clean(self, text: str) -> str:
        """오류 문장에서 키와 serviceKey 쿼리 값을 지운다."""
        if self._key:
            text = text.replace(self._key, mask_key(self._key))
        return re.sub(r"(serviceKey=)[^&\s]+", r"\1****", text)

    def _get(self, path: str, params: dict) -> str:
        """예산을 확인하고 1회 호출한다. 예산 초과면 동기화를 멈춘다."""
        if self.calls >= self.budget:
            raise _Stop("budget")
        self.calls += 1
        return self.fetch(HOST, path, {**params, "serviceKey": self._key}, self.timeout)

    def _page(self, report: SyncReport, path: str, lawd_cd: str, ym: str, page: int) -> str | None:
        """한 쪽을 재시도 규칙대로 받아 온다. 실패면 None(기록 후), 중단 코드면 _Stop."""
        params = {"LAWD_CD": lawd_cd, "DEAL_YMD": ym, "pageNo": str(page), "numOfRows": str(NUM_OF_ROWS)}
        last = "unknown"
        for attempt in range(MAX_RETRIES + 1):
            if attempt:
                self.sleep(1.0 * attempt)
            log.info("수집 %s LAWD_CD=%s DEAL_YMD=%s page=%s 시도=%s key=%s", path, lawd_cd, ym, page,
                     attempt + 1, mask_key(self._key))
            try:
                text = self._get(path, params)
                parser.parse_trade_page(text)          # 결과 코드 판정(적재 전)
                return text
            except parser.OfficialApiError as exc:
                last = exc.code
                if exc.stop_sync:
                    raise _Stop(exc.code) from None
                if exc.code not in RETRY_CODES:
                    break
                log.warning("일시 오류 %s (%s %s)", exc.code, lawd_cd, ym)
            except OSError as exc:                   # 네트워크 오류 — 메시지에 URL·키가 있을 수 있어 지운다
                last = "network"
                msg = self._clean(f"{type(exc).__name__}: {exc}")
                report.errors.append(msg)
                log.warning("네트워크 오류 (%s %s): %s", lawd_cd, ym, msg)
        report.failed.append((lawd_cd, ym, last))
        return None

    def sync(self, store, targets: list[tuple[str, str]], kind: str = "trade") -> SyncReport:
        """(시군구, 계약년월) 목록을 수집·적재한다. 중단 코드·예산 초과면 그 자리에서 멈춘다."""
        if kind != "trade":
            raise ValueError("현재 수집기는 매매(trade)만 지원합니다 — 전월세 정규화는 다음 단계")
        report = SyncReport()
        path = PATHS[kind]
        try:
            for lawd_cd, ym in targets:
                batch_id = f"molit-{kind}-{lawd_cd}-{ym}-{uuid.uuid4().hex[:8]}"
                page, got_any = 1, False
                while True:
                    text = self._page(report, path, lawd_cd, ym, page)
                    if text is None:
                        break
                    items, total = parser.parse_trade_page(text)
                    if not items:
                        break
                    if self.raw_dir:
                        raw = self.raw_dir / batch_id
                        raw.mkdir(parents=True, exist_ok=True)
                        (raw / f"page-{page}.xml").write_text(text, encoding="utf-8", newline="\n")
                    report.rows += store.ingest_xml(text, batch_id=batch_id, kind=kind)
                    got_any = True
                    if page * NUM_OF_ROWS >= total:
                        break
                    page += 1
                if got_any:
                    report.batch_ids.append(batch_id)
        except _Stop as stop:
            report.stopped, report.stop_code = True, stop.code
            log.error("수집 중단: %s", stop.code)
        report.calls = self.calls
        return report
