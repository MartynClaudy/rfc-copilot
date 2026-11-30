"""임베딩 — 결정 D5 전 기본값 HashingEmbedder(문자 n-gram 해시, 결정적, 외부 전송 0 — AC-23, ADR-105).

이 모듈은 네트워크 모듈을 가져오지 않는다(시험으로 고정). 운영 임베딩(자체 호스팅 BGE-M3 등)은
D5 결정 후 같은 인터페이스(embed(texts) -> list[vector], model_id)로 추가하고, 색인 이름에 model_id 를 기록한다.
이식 원천: rfc-collector hybrid_rag.py 의 해시 임베더 방식(문자 2·3-gram, blake2b, 부호, L2 정규화)을 다시 구현했다.
참조 구현의 클래스를 운영에 그대로 쓰는 것은 SBOM AI-90(금지)이다 — 이 클래스는 별도 구성요소 AI-03 이다.
"""
from __future__ import annotations

import hashlib
import math


class HashingEmbedder:
    """문자 2·3-gram 을 해시해 고정 길이 벡터로 만든다. 같은 입력이면 항상 같은 벡터."""

    def __init__(self, dim: int = 256) -> None:
        """차원 수. model_id 는 SBOM AI-03 버전(hash-ngram-256)과 같아야 한다."""
        self.dim = dim
        self.model_id = f"hash-ngram-{dim}"

    def _vector(self, text: str) -> list[float]:
        s = "".join((text or "").lower().split())
        vec = [0.0] * self.dim
        for n in (2, 3):
            for i in range(len(s) - n + 1):
                h = hashlib.blake2b(s[i:i + n].encode("utf-8"), digest_size=8).digest()
                vec[int.from_bytes(h[:4], "big") % self.dim] += 1.0 if h[4] & 1 else -1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed(self, texts: list[str]) -> list[list[float]]:
        """문장 목록을 L2 정규화 벡터 목록으로 바꾼다."""
        return [self._vector(t) for t in texts]


def cosine(a: list[float], b: list[float]) -> float:
    """정규화된 두 벡터의 코사인 유사도(= 내적)."""
    return sum(x * y for x, y in zip(a, b))
