"""BM25 키워드 색인 — 필드 가중치(단지명 ×3, 지역 ×2, 본문 ×1), k1 = 1.2, b = 0.4(PPT 32장).

b = 0.4 는 PPT 설계값이다(카드가 짧고 길이가 비슷해 길이 보정을 약하게). 참조 구현은 0.75 — 결정 X4 로 평가셋에서 비교한다.
idf = ln(1 + (N − df + 0.5) / (df + 0.5)), 동점은 문서 ID 순(결정성).
"""
from __future__ import annotations

import math
from collections import Counter

FIELD_WEIGHTS = {"complex": 3.0, "region": 2.0, "body": 1.0}


class BM25:
    """필드 가중 BM25(BM25F 간이형). docs = {문서ID: {필드: 토큰 목록}}."""

    def __init__(self, docs: dict[str, dict[str, list[str]]], k1: float = 1.2, b: float = 0.4,
                 weights: dict[str, float] | None = None) -> None:
        """색인을 만든다. 필드별 출현 수에 가중치를 곱해 문서 단어 빈도로 쓴다."""
        self.k1, self.b = k1, b
        w = weights or FIELD_WEIGHTS
        self.tf: dict[str, Counter] = {}
        self.dl: dict[str, float] = {}
        df: Counter = Counter()
        for doc_id, fields in docs.items():
            tf: Counter = Counter()
            for name, toks in fields.items():
                for t in toks:
                    tf[t] += w.get(name, 1.0)
            self.tf[doc_id] = tf
            self.dl[doc_id] = sum(tf.values())
            df.update(tf.keys())
        self.n = len(docs)
        self.avgdl = (sum(self.dl.values()) / self.n) if self.n else 0.0
        self.idf = {t: math.log(1 + (self.n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    def score(self, doc_id: str, query: list[str]) -> float:
        """문서 1개의 BM25 점수(질의 토큰은 중복 없이 센다)."""
        tf, dl = self.tf[doc_id], self.dl[doc_id]
        s = 0.0
        for t in set(query):
            f = tf.get(t, 0.0)
            if f:
                s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
        return s

    def search(self, query: list[str], top_n: int = 50, allowed: set[str] | None = None) -> list[tuple[str, float]]:
        """점수 > 0 인 문서를 (점수 내림차순, ID 오름차순)으로 top_n 개까지."""
        ids = self.tf.keys() if allowed is None else (i for i in self.tf if i in allowed)
        scored = [(i, self.score(i, query)) for i in ids]
        scored = [x for x in scored if x[1] > 0]
        scored.sort(key=lambda x: (-x[1], x[0]))
        return scored[:top_n]
