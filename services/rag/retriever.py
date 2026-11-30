"""하이브리드 검색기 rag_search(RC-08) — 지역 필터 → BM25·벡터 각 50 → RRF(k=60) + 지역 구체성 → 30 → 리랭커 → 8.

PPT 25·31·34·35장, retrieval_feature_spec AC-20~24.
- 색인 단계에서 ALLOWED_SOURCES 밖의 출처 카드는 거부한다(조용히 건너뛰지 않음, AC-8 과 같은 레지스트리).
- 출처별(실거래 카드 / 그 밖의 카드) × 방식별(BM25 / 벡터) 목록을 따로 만들어 RRF 로 합친다 → 카드가 많은 실거래 데이터가
  통계·문서 근거를 밀어내지 않는다.
- 질문에 지역이 있으면: 그 지역과 관계없는 카드는 거른다(지역 섞임 방지), 상위 지역 이름으로 질의를 넓힌다,
  지역 구체성 순위 목록을 RRF 에 하나 더 넣는다(시군구 0 → 전국 5).
- 리랭커(결정 D5 전 기본값): 질의 토큰 겹침 비율과 RRF 점수를 섞는 결정적 재정렬. 교차 인코더는 2단계(AI-07).
- 결과 0건이면 no_evidence = True(벡터는 유사도 하한 미달을 버린다, AC-24).
카드 문장의 숫자는 설명용이며 답변 숫자로 쓰지 않는다(ADR-104).
"""
from __future__ import annotations

from services.common import sources
from services.rag import fusion
from services.rag.bm25 import BM25
from services.rag.cards import Card
from services.rag.embedding import HashingEmbedder, cosine
from services.rag.region import RegionIndex
from services.rag.tokenizer import query_tokens, tokens

K = 60
N_EACH = 50
RERANK_IN = 30
OUT = 8
MIN_SIMILARITY = 0.15   # 해시 임베딩의 우연 충돌(무관한 질의 ≈ 0.0~0.1)을 걸러내는 하한 — D5 이후 모델별로 다시 정한다


class Retriever:
    """카드 목록으로 BM25·벡터 색인을 만들고 rag_search 를 제공한다."""

    def __init__(self, cards: list[Card], embedder=None, regions: RegionIndex | None = None,
                 use_region: bool = True, min_similarity: float = MIN_SIMILARITY) -> None:
        """출처를 검사한 뒤 색인한다. 허용되지 않은 출처가 하나라도 있으면 ValueError."""
        for c in cards:   # 색인 단계 이중 확인 — 문서 단위 조건(URL·공공누리 유형)도 함께 넘긴다
            d = sources.admit(c.source, url=c.extra.get("url"), kogl_type=c.extra.get("kogl_type"))
            if not d.allowed:
                raise ValueError(f"색인 거부: {c.card_id} 출처 {c.source} — {d.reason}")
        self.cards = {c.card_id: c for c in cards}
        self.embedder = embedder or HashingEmbedder()
        self.index_name = f"cards-v1__{self.embedder.model_id}"
        self.regions = regions or RegionIndex.load()
        self.use_region = use_region
        self.min_similarity = min_similarity
        self.bm25 = BM25({c.card_id: self._fields(c) for c in cards})
        vectors = self.embedder.embed([c.text for c in cards]) if cards else []
        self.vectors = {c.card_id: v for c, v in zip(cards, vectors)}
        self.card_tokens = {c.card_id: set(tokens(c.text)) | set(tokens(c.complex_name)) for c in cards}
        self.last: dict = {}

    def _fields(self, c: Card) -> dict[str, list[str]]:
        """BM25 필드: 단지명(원형 + 공백 제거형), 지역 이름(상위 포함), 본문."""
        joined = c.complex_name.replace(" ", "")
        region_terms = " ".join(self.regions.expand_terms(c.region_code)) if c.region_code else ""
        return {"complex": tokens(c.complex_name) + (tokens(joined)[:1] if joined else []),
                "region": tokens(region_terms), "body": tokens(c.text)}

    def _vector_top(self, query: str, ids: list[str]) -> list[tuple[str, float]]:
        """코사인 유사도 상위(하한 미달 제외, 동점은 ID 순). 로컬은 전수 비교, 운영은 HNSW."""
        if not ids:
            return []
        qv = self.embedder.embed([query])[0]
        scored = [(i, cosine(qv, self.vectors[i])) for i in ids]
        scored = [x for x in scored if x[1] >= self.min_similarity]
        scored.sort(key=lambda x: (-x[1], x[0]))
        return scored[:N_EACH]

    def rag_search(self, query: str, region: str | None = None, period: tuple[str, str] | None = None,
                   type: str | None = None) -> dict:  # noqa: A002 - 도구 계약 인자 이름(05_api)
        """근거 카드 최대 8건과 no_evidence 를 돌려준다. 내부 단계 수치는 self.last 에 남긴다(시험·관측용)."""
        q_tok = query_tokens(query)
        region_code = (region or self.regions.find(query)) if self.use_region else None
        if region_code:
            q_tok += query_tokens(" ".join(self.regions.expand_terms(region_code)))
        cand = list(self.cards)
        if period:
            cand = [i for i in cand if period[0] <= self.cards[i].period <= period[1]]
        if type:
            cand = [i for i in cand if self.cards[i].doc_type == type]
        spec = {}
        if region_code:
            spec = {i: self.regions.specificity(self.cards[i].region_code, region_code) for i in cand}
            cand = [i for i in cand if spec[i] < 99]                     # 지역 섞임 방지
        lists: dict[str, list[str]] = {}
        bm_scores: dict[str, float] = {}
        bm_in = vec_in = 0
        for group in ("trade", "other"):
            ids = [i for i in cand if (self.cards[i].doc_type == "trade") == (group == "trade")]
            bm = self.bm25.search(q_tok, N_EACH, set(ids))
            vec = self._vector_top(query, ids)
            bm_scores.update(dict(bm))
            bm_in, vec_in = max(bm_in, len(bm)), max(vec_in, len(vec))
            lists[f"{group}:bm25"] = [i for i, _ in bm]
            lists[f"{group}:vector"] = [i for i, _ in vec]
        hit = {i for lst in lists.values() for i in lst}
        if region_code and hit:
            lists["region"] = sorted(hit, key=lambda i: (spec[i], -bm_scores.get(i, 0.0), i))[:N_EACH]
        lists = {k: v for k, v in lists.items() if v}
        fused = fusion.rrf(lists, k=K)[:RERANK_IN]
        top = self._rerank(q_tok, fused)[:OUT]
        self.last = {"k": K, "bm25_in": bm_in, "vector_in": vec_in, "rerank_in": len(fused), "out": len(top),
                     "region": region_code, "lists": {k: len(v) for k, v in lists.items()}}
        cards = [{"card_id": c.card_id, "text": c.text, "source": c.source, "doc_type": c.doc_type,
                  "region_code": c.region_code, "base_month": c.period, "fetched_at": c.fetched_at,
                  "license": c.license, **{k: c.extra[k] for k in ("title", "published", "url", "chunk", "doc_id")
                                           if k in c.extra}} for c in (self.cards[f.key] for f in top)]
        return {"cards": cards, "no_evidence": not cards}

    def _rerank(self, q_tok: list[str], fused: list[fusion.Fused]) -> list[fusion.Fused]:
        """결정적 리랭커: 0.6 × (RRF 점수 / 최고 점수) + 0.4 × 질의 토큰 겹침 비율. 동점은 RRF 순서."""
        if not fused:
            return []
        q = set(q_tok)
        top = fused[0].score
        order = {f.key: n for n, f in enumerate(fused)}

        def final(f: fusion.Fused) -> float:
            """재정렬 점수(RRF 비중 0.6 + 토큰 겹침 0.4)."""
            overlap = len(q & self.card_tokens[f.key]) / len(q) if q else 0.0
            return 0.6 * (f.score / top) + 0.4 * overlap

        return sorted(fused, key=lambda f: (-final(f), order[f.key]))
