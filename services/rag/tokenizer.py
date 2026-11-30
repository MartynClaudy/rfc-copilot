"""한국어 토크나이저(로컬 PoC) — 조사 분리, 단지명 붙여쓰기, 2-gram, 동의어(PPT 32장).

운영 색인은 Azure AI Search ko.lucene / nori 를 쓴다(ADR-101). 이 모듈은 로컬 평가·시험용 근사다.
- 조사 분리: '개포동의' → '개포동'
- 3자 이상 한글 낱말은 2-gram 을 더한다(띄어쓰기·복합어 차이를 흡수 — 참조 구현 tokens()).
- 질의는 붙어 있는 두 낱말을 이어 붙인 형태도 넣는다: '래미안 대치팰리스' → '래미안대치팰리스'.
- 동의어: 평↔㎡, 전세↔임대·보증금, 아파트↔APT, 강남3구 → 강남구·서초구·송파구.
"""
from __future__ import annotations

import re

WORD = re.compile(r"[가-힣]+|[a-z]+|\d+(?:\.\d+)?|㎡")
JOSA = ("으로", "에서", "까지", "부터", "보다", "처럼", "의", "에", "은", "는", "이", "가", "을", "를", "와", "과",
        "도", "로", "만")
SYNONYMS = {"평": ["㎡"], "㎡": ["평"], "전세": ["임대", "보증금"], "아파트": ["apt"], "apt": ["아파트"],
            "강남3구": ["강남구", "서초구", "송파구"]}


def _hangul(w: str) -> bool:
    return bool(w) and "가" <= w[0] <= "힣"


def strip_josa(word: str) -> str:
    """낱말 끝의 조사를 뗀다(남는 길이가 2자 이상일 때만)."""
    for j in JOSA:
        if word.endswith(j) and len(word) - len(j) >= 2:
            return word[: -len(j)]
    return word


def words(text: str) -> list[str]:
    """정규화한 낱말 목록(소문자, 조사 분리)."""
    return [strip_josa(w) if _hangul(w) else w for w in WORD.findall((text or "").lower())]


def tokens(text: str) -> list[str]:
    """색인용 토큰: 낱말 + 3자 이상 한글 낱말의 2-gram."""
    out: list[str] = []
    for w in words(text):
        out.append(w)
        if _hangul(w) and len(w) >= 3:
            out += [w[i:i + 2] for i in range(len(w) - 1)]
    return out


def query_tokens(text: str) -> list[str]:
    """질의용 토큰: tokens + 이웃 낱말 이어 붙이기 + 동의어."""
    ws = words(text)
    out = tokens(text)
    for a, b in zip(ws, ws[1:]):
        if _hangul(a) and _hangul(b):
            out += tokens(a + b)[:1]          # 붙인 낱말 자체만(2-gram 은 이미 들어 있음)
    for w in list(ws):
        out += SYNONYMS.get(w, [])
    return out
