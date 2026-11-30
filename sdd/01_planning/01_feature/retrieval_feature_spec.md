# retrieval_feature_spec — 하이브리드 검색 (RETRIEVAL)

> 출처: PPT 15·25·26·32·34·35장, ADR-101·105 · 계획: `02_plan/01_feature/retrieval_todos.md`
> 이름은 BM25, 뜻은 벡터, 숫자는 데이터베이스.

## Acceptance Criteria (EARS)

- **AC-20** (Event) RFC-F012 When the query is "래미안 대치팰리스" or "래미안대치팰리스", the BM25 index shall return the same top 1 card. (pending: T4 — 슬라이스 S2)
- **AC-21** (Event) RFC-F012 When rag_search runs, the retriever shall fuse BM25 top 50 and vector top 50 with RRF k = 60, rerank the top 30 and return 8 cards. (pending: T6 — 슬라이스 S2)
- **AC-22** (Event) RFC-F012 When the query names a region such as 춘천, 포항 or 종로구, the retriever shall rank a card of that region first in 3 of 3 fixture queries. (pending: T6 — 슬라이스 S2)
- **AC-23** (State) RFC-F012 While decision D5 is open, the embedder shall send 0 bytes of query or card text outside the process. (pending: T5 — 슬라이스 S2)
- **AC-24** (Unwanted) RFC-F012 If every candidate is below the similarity floor, then rag_search shall return 0 cards with no_evidence true. (pending: T5 — 슬라이스 S2)
- **AC-25** (Ubiquitous) RFC-F006 The indexer shall re-index changed policy documents within 24 hours. (pending: T4 서술 카드 — 슬라이스 S4)

## Out of scope
- 운영 엔진(Azure AI Search) 이관 — 3단계
