"""지역 비교 보고서 — 허브앤스포크(RC-14, ADR-103, PPT 16장, AC-47).

오케스트레이터(AGT-06) 1개가 질문을 지역별로 나누고, 지역 분석가(AGT-07) N개에게 위임 봉투 4요소로 병렬 위임한 뒤
(동시 20 한도), 검증자(AGT-08)가 지역별 수치를 deal_facts 로 다시 계산해 대조하고 미지지 항목을 표시한다.

위임 봉투 4요소(PPT 16장): ① task(지역·기간·지표) ② context(기준일·단위 원) ③ output(지표 JSON + 근거) ④ constraints(읽기 전용·추측 금지)
분석가는 deal_facts(읽기 전용 SQL)만 쓴다(레지스트리 AGT-07 tools). 결정적 구현이며, 실제 LLM 분석가는 같은 봉투로 바꿔 끼운다.
보고서만 멀티에이전트다 — 비용이 단일 루프의 약 15배라 독립·병렬 작업에만 쓴다(PPT 16장).
"""
from __future__ import annotations

import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from services.agent.decompose import AmbiguousDong, PriceQuery, decompose_many

MAX_PARALLEL = 20
METRICS = ("count", "median_won", "min_won", "max_won", "cancelled_count")


def region_analyst(envelope: dict, store) -> dict:
    """지역 분석가(AGT-07): 봉투의 조건으로 deal_facts 만 호출해 지표 JSON 과 근거를 돌려준다(추측 금지)."""
    facts = store.deal_facts(**envelope["task"]["query"])
    return {"region": envelope["task"]["region"], "no_data": facts["no_data"],
            "metrics": {k: facts[k] for k in METRICS},
            "evidence": {"source": facts["source"], "base_month": facts["base_month"],
                         "batch_ids": facts.get("batch_ids", [])},
            "facts": facts}


def verify_row(row: dict, envelope: dict, store) -> dict:
    """검증자(AGT-08): 데이터 없음은 미지지, 수치는 deal_facts 로 다시 계산해 하나라도 다르면 미지지."""
    if row.get("no_data") or not row.get("metrics"):
        return {**row, "supported": False, "reason": "데이터 없음"}
    again = store.deal_facts(**envelope["task"]["query"])
    if any(row["metrics"].get(k) != again.get(k) for k in METRICS):
        return {**row, "supported": False, "reason": "수치 불일치"}
    return {**row, "supported": True, "reason": ""}


class ReportOrchestrator:
    """보고서 오케스트레이터(AGT-06)."""

    def __init__(self, store, today: dt.date, analyst: Callable[[dict, object], dict] | None = None,
                 max_parallel: int = MAX_PARALLEL) -> None:
        """저장소·기준일·분석가(주입 가능)·동시 한도."""
        self.store, self.today = store, today
        self.analyst = analyst or region_analyst
        self.max_parallel = max_parallel

    def envelope(self, q: PriceQuery) -> dict:
        """위임 봉투 4요소."""
        return {"task": {"region": q.region_label, "period": {"from": q.ym_from, "to": q.ym_to},
                         "metrics": list(METRICS), "query": q.args(), "area_label": q.area_label,
                         "kind_label": q.kind_label},
                "context": {"base_date": self.today.isoformat(), "unit": "원"},
                "output": {"format": "지표 JSON + 근거(출처·기준월·batch_id)"},
                "constraints": ["read_only", "no_guess"]}

    def run(self, question: str) -> dict:
        """질문을 지역별로 나눠 보고서를 만든다. 지역이 2곳 미만이거나 동명이동이 있으면 보고서를 만들지 않는다."""
        parts = decompose_many(question, self.today, self.store.dong_index())
        ambiguous = [p for p in parts if isinstance(p, AmbiguousDong)]
        queries = [p for p in parts if isinstance(p, PriceQuery)]
        if ambiguous:
            return {"rows": [], "envelopes": [], "error": "ambiguous",
                    "ambiguous": [{"name": a.name, "districts": a.district_labels} for a in ambiguous]}
        if len(queries) < 2:
            return {"rows": [], "envelopes": [], "error": "two_regions_required"}
        return self.run_queries(queries)

    def run_queries(self, queries: list[PriceQuery]) -> dict:
        """봉투를 만들어 분석가를 병렬(최대 20)로 돌리고 검증한다. 결과 순서는 질문의 지역 순서."""
        envelopes = [self.envelope(q) for q in queries]
        workers = max(1, min(self.max_parallel, len(envelopes)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            rows = list(pool.map(lambda e: self.analyst(e, self.store), envelopes))
        rows = [verify_row(r, e, self.store) for r, e in zip(rows, envelopes)]
        first = queries[0]
        return {"rows": rows, "envelopes": envelopes, "max_parallel": workers,
                "area_label": first.area_label, "kind_label": first.kind_label,
                "base_month": next((r["evidence"]["base_month"] for r in rows if r.get("evidence")), "")}
