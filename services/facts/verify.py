"""답변 검증(verify_answer) — 답변 숫자가 deal_facts 값과 같은지, 출처·기준월이 있는지 대조한다(AC-14·15).

통과 조건: 숫자 일치율 100% AND 출처 표시율 100% (PPT 36장). 불일치가 1개라도 있으면 실패다.
대조 대상 숫자는 금액(억·만 원)과 건수(N건)다. 면적·연월 같은 조건 숫자는 대조하지 않는다.
이식 원천: rfc-collector hybrid_rag.py 의 verify_answer 규칙(금액·건수 정규식 + 출처·조회일 요구).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_AMOUNT = re.compile(r"(\d[\d,]*)\s*억(?:\s*(\d[\d,]*)\s*만)?\s*원|(\d[\d,]*)\s*만\s*원")
_COUNT = re.compile(r"(\d[\d,]*)\s*건")


def _int(text: str | None) -> int:
    return int(text.replace(",", "")) if text else 0


def extract_amounts(text: str) -> list[int]:
    """문장에서 금액 표기(억·만 원)를 원 단위 정수 목록으로 뽑는다."""
    out = []
    for m in _AMOUNT.finditer(text):
        if m.group(1):
            out.append(_int(m.group(1)) * 100_000_000 + _int(m.group(2)) * 10_000)
        else:
            out.append(_int(m.group(3)) * 10_000)
    return out


def extract_counts(text: str) -> list[int]:
    """문장에서 건수 표기(N건)를 뽑는다."""
    return [_int(m.group(1)) for m in _COUNT.finditer(text)]


def has_numbers(text: str) -> bool:
    """답변에 대조 대상 숫자(금액·건수)가 하나라도 있으면 True — 출력 가드 GR-12 판정에 쓴다."""
    return bool(extract_amounts(text) or extract_counts(text))


@dataclass
class VerifyResult:
    """verify_answer 결과. ok 가 False 면 mismatches·missing 에 이유가 있다."""

    ok: bool
    mismatches: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)


def verify_answer_many(draft: str, facts_list: list[dict]) -> VerifyResult:
    """여러 지역의 deal_facts(지역 비교 보고서)로 대조한다. 답의 금액·건수는 그중 어느 결과에든 있어야 한다."""
    allowed_amounts = {v for f in facts_list for v in (f.get("median_won"), f.get("min_won"), f.get("max_won")) if v}
    allowed_counts = {v for f in facts_list for v in (f.get("count", 0), f.get("cancelled_count", 0))}
    mismatches = [f"금액 {a:,}원이 조회 결과에 없음" for a in extract_amounts(draft) if a not in allowed_amounts]
    mismatches += [f"건수 {c}건이 조회 결과에 없음" for c in extract_counts(draft) if c not in allowed_counts]
    missing = []
    if has_numbers(draft):
        if not any(line.strip().startswith("출처:") for line in draft.splitlines()):
            missing.append("출처 줄 없음")
        months = {f.get("base_month", "") for f in facts_list}
        if "기준월" not in draft or not all(m in draft for m in months):
            missing.append("기준월 없음")
    return VerifyResult(ok=not mismatches and not missing, mismatches=mismatches, missing=missing)


_DECIMAL = re.compile(r"(?<![\d,.])(\d+\.\d+)(?![\d.])(?!\s*(?:㎡|m²|m2|평))")   # 면적(㎡·평) 소수는 지수가 아님
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*%")


def extract_index_numbers(text: str) -> tuple[list[float], list[float]]:
    """지수 답의 소수(지수 값)와 퍼센트(변동률)를 뽑는다. 퍼센트 숫자는 소수 목록에서 뺀다."""
    pct_spans = [m.span(1) for m in _PERCENT.finditer(text)]
    pcts = [float(m.group(1)) for m in _PERCENT.finditer(text)]
    decs = [float(m.group(1)) for m in _DECIMAL.finditer(text) if m.span(1) not in pct_spans]
    return decs, pcts


def has_index_numbers(text: str) -> bool:
    """답에 지수형 숫자(소수·퍼센트)가 있으면 True — stat_facts 없이 쓰면 GR-12 로 막는다(AC-60)."""
    decs, pcts = extract_index_numbers(text)
    return bool(decs or pcts)


def verify_stat_answer(draft: str, stat: dict) -> VerifyResult:
    """지수 답의 소수·퍼센트를 stat_facts 결과와 대조한다(AC-60). 원 금액이 있으면 실패(지수를 가격으로 바꾸지 않음, AC-61)."""
    allowed_values = {round(v["value"], 2) for v in stat.get("values", [])}
    allowed_pct = {round(abs(stat["mom_change_pct"]), 2)} if stat.get("mom_change_pct") is not None else set()
    decs, pcts = extract_index_numbers(draft)
    mismatches = [f"지수 {d:.2f} 이(가) 조회 결과에 없음" for d in decs if round(d, 2) not in allowed_values]
    mismatches += [f"변동률 {p:.2f}% 이(가) 조회 결과와 다름" for p in pcts if round(p, 2) not in allowed_pct]
    mismatches += [f"지수 답에 금액 {a:,}원 — 지수를 가격으로 바꾸지 않는다" for a in extract_amounts(draft)]
    missing = []
    if decs or pcts:
        if not any(line.strip().startswith("출처:") for line in draft.splitlines()) or "R-ONE" not in draft:
            missing.append("출처 줄(한국부동산원 R-ONE) 없음")
        if "기준월" not in draft or stat.get("base_month", "") not in draft:
            missing.append("기준월 없음")
        if stat.get("base_note") and stat["base_note"] not in draft:
            missing.append("기준시점(=100) 없음")
    return VerifyResult(ok=not mismatches and not missing, mismatches=mismatches, missing=missing)


def verify_answer(draft: str, facts: dict) -> VerifyResult:
    """초안의 금액·건수를 facts 와 대조하고, 숫자가 있으면 출처 줄과 기준월이 있는지 확인한다."""
    allowed_amounts = {v for v in (facts.get("median_won"), facts.get("min_won"), facts.get("max_won")) if v}
    allowed_counts = {facts.get("count", 0), facts.get("cancelled_count", 0)}
    mismatches = [f"금액 {a:,}원이 조회 결과에 없음" for a in extract_amounts(draft) if a not in allowed_amounts]
    mismatches += [f"건수 {c}건이 조회 결과에 없음" for c in extract_counts(draft) if c not in allowed_counts]
    missing = []
    if has_numbers(draft):
        if not any(line.strip().startswith("출처:") for line in draft.splitlines()):
            missing.append("출처 줄 없음")
        if "기준월" not in draft or facts.get("base_month", "") not in draft:
            missing.append("기준월 없음")
    return VerifyResult(ok=not mismatches and not missing, mismatches=mismatches, missing=missing)
