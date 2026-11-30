"""순위 결합 RRF(PPT 35장) — 점수 = Σ 1 / (k + 순위), k = 60, 순위는 1부터.

점수 척도가 다른 BM25·벡터를 순위로만 합친다. 동점은 (점수↓ → 가장 좋은 순위↑ → key↑)로 결정적으로 정한다.
이식 원천: retrieval-service app/rrf.py(rrf_fuse) · rfc-collector hybrid_rag.py(rrf).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Fused:
    """결합 결과 1건."""

    key: str
    score: float
    best_rank: int


def rrf(rankings: dict[str, list[str]], k: int = 60) -> list[Fused]:
    """목록별 순위를 RRF 로 합친다. 한 목록 안의 중복 key 는 처음 순위만 센다."""
    score: dict[str, float] = {}
    best: dict[str, int] = {}
    for name in sorted(rankings):
        seen = set()
        for rank, key in enumerate(rankings[name], start=1):
            if key in seen:
                continue
            seen.add(key)
            score[key] = score.get(key, 0.0) + 1.0 / (k + rank)
            best[key] = min(best.get(key, rank), rank)
    out = [Fused(key, score[key], best[key]) for key in score]
    out.sort(key=lambda f: (-f.score, f.best_rank, f.key))
    return out
