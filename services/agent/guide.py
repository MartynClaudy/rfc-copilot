"""질문 가이드 — 구별 법정동과 '답이 나오는' 예시 질문을 만든다(chat_feature_spec AC-49·50).

원칙: 근거가 있을 때만 답한다. 그래서 가이드는 정형 저장소에 실제 거래가 있는 법정동만 보여 주고,
예시 질문은 만들자마자 질의 분해 + deal_facts 로 직접 확인해 1건 이상 나오는 것만 내보낸다.
최근 3개월 안에 답이 나오는 예시를 만들 수 없는 구는 가이드에서 뺀다.
수집 범위(D6)가 넓어지면 가이드도 저장소를 따라 자동으로 늘어난다.
"""
from __future__ import annotations

import datetime as dt

from services.agent.decompose import PriceQuery, decompose, district_label, recent_window
from services.facts.store import DealStore

MAX_DONGS = 8  # 구마다 보여 줄 법정동 수(거래 많은 순)


def _example_text(store: DealStore, lawd_cd: str, umd: str, decade: int, ambiguous: bool) -> str:
    """예시 질문 문장. 동명이동이면 구 이름을 함께 넣는다."""
    district = district_label(lawd_cd).split(" ", 1)[-1]
    prefix = f"{district} " if ambiguous else ""
    area = f"{decade}평대 " if decade >= 10 else ""
    return f"{prefix}{umd} {area}요즘 매매가 알려줘"


def build_guide(store: DealStore, today: dt.date, kind: str = "trade") -> dict:
    """{'districts': [{lawd_cd, label, dongs:[{name, deals}], example}], 'based_on', 'window'} 를 만든다."""
    index = store.dong_index(kind)
    ym_from, ym_to = recent_window(today)
    by_district: dict[str, list[tuple[str, int]]] = {}
    for lawd_cd, umd, n in store.dong_counts(kind):
        by_district.setdefault(lawd_cd, []).append((umd, n))
    candidates: dict[str, list[tuple[str, int]]] = {}
    for lawd_cd, umd, b, _n in store.area_buckets(ym_from, ym_to, kind):   # 거래 많은 후보부터
        candidates.setdefault(lawd_cd, []).append((umd, int(b) * 10))
    districts = []
    for lawd_cd in sorted(by_district):
        example = None
        for umd, decade in candidates.get(lawd_cd, []):
            text = _example_text(store, lawd_cd, umd, decade, ambiguous=len(index.get(umd, [])) > 1)
            q = decompose(text, today, index)
            if isinstance(q, PriceQuery) and store.deal_facts(**q.args())["count"] >= 1:   # AC-50 자체 확인
                example = text
                break
        if example is None:
            continue
        dongs = sorted(by_district[lawd_cd], key=lambda x: (-x[1], x[0]))[:MAX_DONGS]
        districts.append({"lawd_cd": lawd_cd, "label": district_label(lawd_cd),
                          "dongs": [{"name": u, "deals": n} for u, n in dongs], "example": example})
    return {"districts": districts, "based_on": "stored_deals",
            "window": {"ym_from": ym_from, "ym_to": ym_to}}
