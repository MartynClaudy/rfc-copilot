"""알림 구독·워커(RC-09, RIF-A02, AC-52·53) — 관심 시군구의 월 중위가가 기준 % 이상 바뀌면 알림 1건.

- 구독(RDE-11): 시군구 코드 5자리 + 변동 기준 %(0보다 큼). 로컬은 메모리, 운영은 PostgreSQL(해지 후 30일 보존).
- 워커: 기준일이 속한 달과 그 전달의 중위가를 deal_facts 로 계산해 비교한다(해제·토지임대부 제외 규칙 그대로).
  둘 중 한 달이라도 거래가 없으면 알리지 않는다(추측 금지).
- 알림 문구의 숫자는 deal_facts 값을 format_won 으로만 표기한다. 문구 생성 에이전트(AGT-09)는 아직 draft — 결정적 문구.
"""
from __future__ import annotations

import datetime as dt
import re
import uuid
from dataclasses import dataclass, field

from services.common.units import format_won
from services.rag.region import RegionIndex


@dataclass
class Subscription:
    """구독 1건."""

    subscription_id: str
    lawd_cd: str
    threshold_pct: float
    channel: str = "ui"
    created_at: str = field(default_factory=lambda: dt.datetime.now().isoformat(timespec="seconds"))


class AlertStore:
    """구독 저장소(로컬 메모리)."""

    def __init__(self) -> None:
        """빈 저장소."""
        self.items: dict[str, Subscription] = {}

    def subscribe(self, lawd_cd: str, threshold_pct: float = 5.0, channel: str = "ui") -> Subscription:
        """구독을 만든다. 시군구 코드는 5자리 숫자, 기준 % 는 0보다 커야 한다(아니면 ValueError)."""
        if not re.fullmatch(r"\d{5}", str(lawd_cd or "")):
            raise ValueError("시군구 코드는 5자리 숫자여야 합니다")
        try:
            pct = float(threshold_pct)
        except (TypeError, ValueError):
            raise ValueError("변동 기준(%)은 숫자여야 합니다") from None
        if pct <= 0:
            raise ValueError("변동 기준(%)은 0보다 커야 합니다")
        sub = Subscription("S-" + uuid.uuid4().hex[:8], str(lawd_cd), pct, channel)
        self.items[sub.subscription_id] = sub
        return sub

    def all(self) -> list[Subscription]:
        """모든 구독(만든 순서)."""
        return list(self.items.values())


def _prev_month(ym: str) -> str:
    y, m = int(ym[:4]), int(ym[4:])
    return f"{y - 1}12" if m == 1 else f"{y}{m - 1:02d}"


def check_alerts(store, subs: AlertStore, today: dt.date, regions: RegionIndex | None = None) -> list[dict]:
    """구독마다 전월 대비 월 중위가 변동을 계산해 기준 이상이면 알림을 만든다."""
    idx = regions or RegionIndex.load()
    cur = f"{today.year:04d}{today.month:02d}"
    prev = _prev_month(cur)
    out = []
    for sub in subs.all():
        before = store.deal_facts(lawd_cd=sub.lawd_cd, ym_from=prev, ym_to=prev)
        after = store.deal_facts(lawd_cd=sub.lawd_cd, ym_from=cur, ym_to=cur)
        if before["no_data"] or after["no_data"]:
            continue
        change = round((after["median_won"] / before["median_won"] - 1) * 100, 1)
        if abs(change) < sub.threshold_pct:
            continue
        label = idx.label(sub.lawd_cd)
        direction = "올랐습니다" if change > 0 else "내렸습니다"
        out.append({"subscription_id": sub.subscription_id, "lawd_cd": sub.lawd_cd, "region": label,
                    "months": [prev, cur], "before_won": before["median_won"], "after_won": after["median_won"],
                    "change_pct": change, "threshold_pct": sub.threshold_pct,
                    "message": (f"{label} 아파트 매매 월 중위가가 {int(prev[4:])}월 {format_won(before['median_won'])}에서 "
                                f"{int(cur[4:])}월 {format_won(after['median_won'])}로 {abs(change)}% {direction} "
                                f"(기준 {sub.threshold_pct:g}%). 출처: {after['source']}"),
                    "batch_ids": sorted(set(before.get("batch_ids", []) + after.get("batch_ids", [])))})
    return out
