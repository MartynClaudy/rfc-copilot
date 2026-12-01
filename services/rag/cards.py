"""근거 카드 — 문서 단위가 아니라 사실 하나를 담은 카드 단위로 색인한다(PPT 30·34장).

실거래 카드: 시군구 × 법정동 × 단지 × 전용면적(반올림) × 계약월 1장. 같은 카드를 BM25·벡터 두 색인에 넣고 card_id 로 잇는다.
카드 문장의 숫자는 **설명용**이다. 답변의 숫자는 deal_facts 에서만 가져온다(ADR-104).
카드 문장 형식(PPT 30장 예시): "서울 강남구 개포동 ○○아파트 전용 84㎡(25.7평), 2026년 10월 매매 3건, 중위 ○억 원, 해제 1건 제외.
출처: 국토교통부 실거래가 공개자료(공공데이터포털), 조회일 2026-11-22"
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from services.common.units import format_won, pyeong
from services.rag.region import RegionIndex

SOURCE_TEXT = "국토교통부 실거래가 공개자료(공공데이터포털)"


@dataclass(frozen=True)
class Card:
    """근거 카드 1장과 메타데이터(출처·지역·기간·문서 유형·조회일·라이선스)."""

    card_id: str
    text: str
    source: str
    doc_type: str
    region_code: str
    complex_name: str = ""
    period: str = ""
    fetched_at: str = ""
    license: str = ""
    extra: dict = field(default_factory=dict, compare=False, hash=False)


def cards_from_store(store, fetched: dt.date, regions: RegionIndex | None = None) -> list[Card]:
    """정형 저장소의 거래로 실거래 카드를 만든다(해제 거래는 건수로만, 토지임대부는 제외)."""
    idx = regions or RegionIndex.load()
    groups: dict[tuple, dict] = {}
    for code, umd, apt, area, ym, won, cancelled in store.card_rows("trade"):
        g = groups.setdefault((code, umd, apt, round(area), ym), {"amounts": [], "cancelled": 0, "area": area})
        if cancelled:
            g["cancelled"] += 1
        else:
            g["amounts"].append(won)
    cards = []
    for (code, umd, apt, area_r, ym), g in sorted(groups.items()):
        if not g["amounts"]:
            continue
        amounts = sorted(g["amounts"])
        median = amounts[(len(amounts) - 1) // 2]
        text = (f"{idx.label(code)} {umd} {apt} 전용 {area_r}㎡({pyeong(g['area'])}평), "
                f"{int(ym[:4])}년 {int(ym[4:])}월 매매 {len(amounts)}건, 중위 {format_won(median)}"
                + (f", 해제 {g['cancelled']}건 제외" if g["cancelled"] else "")
                + f". 출처: {SOURCE_TEXT}, 조회일 {fetched.isoformat()}")
        cards.append(Card(card_id=f"trade:{code}:{umd}:{apt}:{area_r}:{ym}", text=text, source="molit_trade",
                          doc_type="trade", region_code=code, complex_name=apt, period=ym,
                          fetched_at=fetched.isoformat(), license="이용허락범위 제한 없음"))
    return cards


def cards_from_stats(stats, fetched: dt.date) -> list[Card]:
    """R-ONE 지수 카드(지역·기간 안내) — 숫자 값은 넣지 않는다. 지수 숫자는 stat_facts 로만 답한다(ADR-104, 결정 X12)."""
    from services.ingest.rone import STAT_TABLES
    cards = []
    for stat_key, code, fullnm, first, last in stats.card_rows():
        label = STAT_TABLES[stat_key]["label"]
        where = fullnm.split(">")[0] + (" " + fullnm.split(">")[-1] if ">" in fullnm else "")
        text = (f"{where} {label}(한국부동산원 R-ONE) 월간 지수가 {int(first[:4])}년 {int(first[4:])}월부터 "
                f"{int(last[:4])}년 {int(last[4:])}월까지 있습니다. 지수 값과 전월 대비 변동은 지수 조회(stat_facts)로 답합니다.")
        cards.append(Card(card_id=f"stat:{stat_key}:{code}:{last}", text=text, source="rone", doc_type="stat",
                          region_code=code if code and len(code) == 5 else "", period=last,
                          fetched_at=fetched.isoformat(), license="R-ONE 통계 Open API(출처 표시)"))
    return cards
