"""실거래가 API(XML) 응답 파서·정규화 — ingest_feature_spec AC-1~4.

- XML 에 DOCTYPE·ENTITY 선언이 있으면 응답 전체를 거부한다(외부 엔티티 공격 방지, PPT 30장).
- 결과 코드는 07_integration 표(실거래가_API_수집_검증보고서 MOLIT-1 기준)를 따른다:
  00/000 정상, 03 데이터 없음(빈 목록), 01·02·04·05 일시 오류(재시도), 20·22·30·31·32 동기화 중단.
- 정규화 규칙(금액·면적)은 services.common.units 에만 있다.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from services.common import units

OK_CODES = {"00", "000"}
NO_DATA_CODES = {"03"}
RETRY_CODES = {"01", "02", "04", "05"}
STOP_SYNC_CODES = {"20", "22", "30", "31", "32"}
_UNSAFE = re.compile(r"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)


class UnsafeXmlError(ValueError):
    """DOCTYPE·ENTITY 선언이 들어 있어 거부한 응답."""


@dataclass
class OfficialApiError(Exception):
    """공공 API 결과 코드 오류. retryable 이면 재시도, stop_sync 이면 이번 동기화 전체를 멈춘다."""

    code: str
    message: str
    retryable: bool
    stop_sync: bool

    def __str__(self) -> str:
        """오류 문자열. 요청 URL·serviceKey 는 절대 담지 않는다."""
        return f"실거래가 API 오류 {self.code}: {self.message}"


def _text(el: ET.Element, tag: str) -> str:
    found = el.find(tag)
    return (found.text or "").strip() if found is not None and found.text else ""


def parse_trade_xml(xml_text: str) -> list[dict]:
    """응답 XML 을 item 사전 목록으로 바꾼다. 안전하지 않은 XML 은 UnsafeXmlError, 오류 코드는 OfficialApiError."""
    if _UNSAFE.search(xml_text or ""):
        raise UnsafeXmlError("DOCTYPE 또는 ENTITY 선언이 있는 응답은 거부합니다")
    root = ET.fromstring(xml_text)
    header = root.find("header")
    code = _text(header, "resultCode") if header is not None else "000"
    if code in NO_DATA_CODES:
        return []
    if code not in OK_CODES:
        msg = _text(header, "resultMsg") if header is not None else ""
        raise OfficialApiError(code, msg, retryable=code in RETRY_CODES, stop_sync=code in STOP_SYNC_CODES)
    return [{child.tag: (child.text or "").strip() for child in item} for item in root.iter("item")]


def parse_trade_page(xml_text: str) -> tuple[list[dict], int]:
    """응답 1쪽을 (item 목록, totalCount)로 바꾼다. 페이지 넘김 판단용. 오류 처리는 parse_trade_xml 과 같다."""
    items = parse_trade_xml(xml_text)
    if not items:
        return [], 0
    total = ET.fromstring(xml_text).findtext("body/totalCount") or str(len(items))
    return items, int(total) if total.strip().isdigit() else len(items)


def normalize_trade(item: dict, kind: str = "trade") -> dict:
    """item 1건을 mart.trades 행으로 정규화한다(원 단위 정수, ㎡·평, 해제·토지임대부 표시, 거래일)."""
    area = float(item["excluUseAr"])
    deal_date = f"{int(item['dealYear']):04d}-{int(item['dealMonth']):02d}-{int(item['dealDay']):02d}"
    return {
        "kind": kind,
        "region_code": item["sggCd"],
        "umd_nm": item.get("umdNm", ""),
        "complex_name": item.get("aptNm", ""),
        "jibun": item.get("jibun", ""),
        "area_m2": area,
        "area_pyeong": units.pyeong(area),
        "floor": int(item["floor"]) if item.get("floor", "").lstrip("-").isdigit() else None,
        "deal_date": deal_date,
        "deal_ym": deal_date[:4] + deal_date[5:7],
        "amount_won": units.amount_won(item["dealAmount"]),
        "is_cancelled": 1 if item.get("cdealType") else 0,
        "cancel_day": item.get("cdealDay", ""),
        "land_leasehold": 1 if item.get("landLeaseholdGbn", "N").upper() == "Y" else 0,
    }
