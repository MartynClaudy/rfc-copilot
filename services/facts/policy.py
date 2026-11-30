"""응답 정책 — 시세 답변 문장 구성, 데이터 없음 답변, 최신성 고지(AC-16~18, PPT 31장).

답변의 숫자는 facts(deal_facts 결과)에서만 가져온다. 이 모듈은 숫자를 계산하지 않고 표기만 한다.
"""
from __future__ import annotations

import datetime as dt

from services.common.units import format_won

RECENCY_NOTICE = "※ 최근 1~2개월 거래는 신고 기한(계약 후 30일) 때문에 아직 덜 반영됐을 수 있습니다."
NO_DATA_TEXT = "해당 조건의 거래 데이터가 없습니다."


def compose_price_answer(facts: dict, region_label: str, area_label: str, kind_label: str,
                         fetched: dt.date) -> str:
    """deal_facts 결과로 시세 답변을 만든다. 0건이면 추측 없이 데이터 없음 + 조건 완화 제안을 돌려준다."""
    if facts.get("no_data") or not facts.get("count"):
        return (f"{NO_DATA_TEXT} ({region_label} 아파트 {area_label} {kind_label}, {facts.get('base_month', '')})\n"
                "조회 기간을 더 넓히거나 면적 범위를 넓혀 다시 물어봐 주세요.")
    body = (f"{region_label} 아파트 {area_label} {kind_label} 실거래는 {facts['base_month']} 동안 "
            f"{facts['count']}건이고, 중위 {format_won(facts['median_won'])}"
            f"(최저 {format_won(facts['min_won'])}, 최고 {format_won(facts['max_won'])})입니다.")
    if facts.get("cancelled_count"):
        body += f" 해제된 거래 {facts['cancelled_count']}건은 집계에서 뺐습니다."
    source = f"출처: {facts['source']}, 기준월 {facts['base_month']}, 조회일 {fetched.isoformat()}"
    return "\n".join([body, source, RECENCY_NOTICE])
