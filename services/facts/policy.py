"""응답 정책 — 시세 답변 문장 구성, 데이터 없음 답변, 최신성 고지(AC-16~18, PPT 31장).

답변의 숫자는 facts(deal_facts 결과)에서만 가져온다. 이 모듈은 숫자를 계산하지 않고 표기만 한다.
"""
from __future__ import annotations

import datetime as dt

from services.common.units import format_won, josa_ro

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


STALE_MONTHS = 2   # 최신 지수가 오늘 기준 이 개월 수보다 오래되면 stale(AC-62) — stats.health 도 이 값을 쓴다
STALE_MARK = "※ 최신 지수가"
INDEX_NOT_PRICE = "※ 지수는 가격이 아닙니다 — 실제 거래 금액은 '○○동 요즘 매매가'처럼 물어봐 주세요."
INDEX_DISABLED_TEXT = "지수 데이터를 지금 쓸 수 없어 실거래로 안내합니다."


def index_is_stale(latest_ym: str, today: dt.date) -> bool:
    """최신 지수 시점이 오늘 기준 STALE_MONTHS 개월보다 오래됐는지(AC-62)."""
    lag = (today.year * 12 + today.month) - (int(latest_ym[:4]) * 12 + int(latest_ym[4:]))
    return lag > STALE_MONTHS


def compose_index_answer(stat: dict, region_label: str, fetched: dt.date) -> str:
    """stat_facts 결과로 지수 답을 만든다(AC-61·62). 숫자는 stat 의 값을 소수 둘째 자리로 표기만 하고, 원 가격으로 바꾸지 않는다."""
    label = stat.get("stat_label", "아파트 매매가격지수")
    if stat.get("no_data"):
        return f"해당 지역·기간의 {label} 데이터가 없습니다. ({region_label})\n지역을 구·시 단위로, 기간을 더 넓혀 다시 물어봐 주세요."
    latest, prev, mom = stat["latest"], stat.get("previous"), stat.get("mom_change_pct")
    value = f"{latest['value']:.2f}"
    body = f"{region_label} {label}는 {int(latest['ym'][:4])}년 {int(latest['ym'][4:])}월 {value}"
    if prev and mom is not None:
        ro = josa_ro(value)
        if mom > 0:
            body += f"{ro} 전월({prev['value']:.2f})보다 {abs(mom):.2f}% 올랐습니다"
        elif mom < 0:
            body += f"{ro} 전월({prev['value']:.2f})보다 {abs(mom):.2f}% 내렸습니다"
        else:
            body += f"{ro} 전월({prev['value']:.2f})과 같습니다"
    else:
        body += "입니다"
    body += f"(기준 {stat['base_note']})." if stat.get("base_note") else "."
    trend = " → ".join(f"{int(v['ym'][4:])}월 {v['value']:.2f}" for v in stat["values"])
    lines = [body, f"추이: {trend}",
             f"출처: {stat['source']}, 기준월 {stat['base_month']}, 조회일 {fetched.isoformat()}", INDEX_NOT_PRICE]
    if index_is_stale(latest["ym"], fetched):
        lines.append(f"{STALE_MARK} {int(latest['ym'][:4])}년 {int(latest['ym'][4:])}월 기준으로 2개월 넘게 지났습니다 — "
                     "최근 변화가 아직 반영되지 않았을 수 있습니다.")
    return "\n".join(lines)


def compose_lookback_answer(lb: dict, region_label: str, area_label: str, kind_label: str, window_label: str,
                            fetched: dt.date) -> str:
    """역산 조회 결과로 답한다(AC-66·AC-17). 찾으면 최근 창 0건 + 마지막 거래 달 요약, 못 찾으면 데이터 없음 + 거슬러 본 범위."""
    if not lb.get("found"):
        span = f"{_ym(lb.get('searched_to') or '')}~{_ym(lb.get('searched_from') or '')}" if lb.get("searched_to") else ""
        why = f" 조회가 중단돼({lb['stopped']}) 일부만 확인했습니다." if lb.get("stopped") else ""
        return (f"{NO_DATA_TEXT} ({region_label} 아파트 {area_label} {kind_label}, {window_label})\n"
                f"최근 {lb.get('months_searched', 0)}개월({span})까지 거슬러 확인했지만 거래가 없었습니다.{why}\n"
                "면적 조건을 빼거나 이웃 법정동·구로 다시 물어봐 주세요.")
    f = lb["facts"]
    body = (f"{region_label} 아파트 {area_label} {kind_label} 실거래는 {window_label} 동안 없습니다. "
            f"가장 최근 거래는 {f['base_month']} {f['count']}건이고, 중위 {format_won(f['median_won'])}"
            f"(최저 {format_won(f['min_won'])}, 최고 {format_won(f['max_won'])})입니다.")
    if f.get("cancelled_count"):
        body += f" 같은 달 해제된 거래 {f['cancelled_count']}건은 집계에서 뺐습니다."
    source = f"출처: {f['source']}, 기준월 {f['base_month']}, 조회일 {fetched.isoformat()}"
    ym = f["query"]["ym_from"]
    ago = (fetched.year * 12 + fetched.month) - (int(ym[:4]) * 12 + int(ym[4:]))   # 오늘 기준(거슬러 본 개월 수가 아님)
    return "\n".join([body, source, f"※ 마지막 거래는 {ago}개월 전 자료라 지금 시세와 다를 수 있습니다.", RECENCY_NOTICE])


def _ym(ym: str) -> str:
    """YYYYMM → 'YYYY년 M월'."""
    return f"{int(ym[:4])}년 {int(ym[4:])}월" if len(ym) == 6 else ym
