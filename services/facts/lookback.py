"""마지막 거래 역산 조회(deal_lookback) — 최근 창이 0건일 때 직전 달부터 최대 24개월 거슬러 찾는다(AC-64·65, 결정 X13).

- 같은 조건(시군구·법정동·면적·거래 종류)으로 한 달씩 거슬러 deal_facts 를 본다. 1건 이상인 첫 달에서 멈춘다.
- 저장소에 그 달 수집 기록이 없고 수집기가 있으면, 그 달만 실거래 API 로 1회 수집하고 기록한다(0건이어도 기록 — 다시 안 부름).
- 수집기가 중단 코드(예: 22 일 한도)를 내면 그 자리에서 멈춘다. 수집기가 없으면 저장소만 본다(로컬 시연·시험).
- 숫자는 찾은 달의 deal_facts(SQL)만 돌려준다 — 개별 거래(단지·층·날짜)는 돌려주지 않는다(영향평가 R3).
"""
from __future__ import annotations

MAX_MONTHS = 24


def _prev(ym: str, n: int = 1) -> str:
    """YYYYMM 에서 n 개월 전."""
    idx = int(ym[:4]) * 12 + int(ym[4:]) - 1 - n
    return f"{idx // 12:04d}{idx % 12 + 1:02d}"


class Lookback:
    """역산 조회기. store 는 DealStore, collector 는 sync(store, targets, kind) 를 가진 수집기(없으면 저장소만)."""

    def __init__(self, store, collector=None, max_months: int = MAX_MONTHS) -> None:
        """저장소·수집기·최대 개월 수."""
        self.store = store
        self.collector = collector
        self.max_months = max_months

    def deal_lookback(self, lawd_cd: str, umd: str, kind: str, area_min: float, area_max: float, before_ym: str) -> dict:
        """before_ym 직전 달부터 거슬러 거래가 있는 가장 최근 달의 deal_facts 를 찾는다."""
        query = {"lawd_cd": lawd_cd, "umd": umd, "kind": kind, "area_min": float(area_min), "area_max": float(area_max),
                 "before_ym": before_ym}
        out = {"query": query, "found": False, "facts": None, "months_searched": 0, "api_calls": 0,
               "searched_from": _prev(before_ym), "searched_to": "", "stopped": ""}
        for n in range(1, self.max_months + 1):
            ym = _prev(before_ym, n)
            out["searched_to"], out["months_searched"] = ym, n
            if self.collector is not None and not self.store.is_collected(lawd_cd, ym, kind):
                rep = self.collector.sync(self.store, [(lawd_cd, ym)], kind=kind)
                out["api_calls"] += 1
                if rep.stopped:
                    out["stopped"] = rep.stop_code
                    break
                if not rep.failed:
                    self.store.mark_collected(lawd_cd, ym, kind)
            facts = self.store.deal_facts(lawd_cd, ym, ym, kind=kind, area_min=area_min, area_max=area_max, umd=umd)
            if facts["count"]:
                out["found"], out["facts"] = True, facts
                break
        return out
