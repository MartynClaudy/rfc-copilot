# canonical-targets

비중첩 작업 단위. 한 작업 = 한 컨텍스트 = 한 role agent. 공유 모듈(`services/common`)은 @db-dev 소유.
P3-S1에서 확정한다. 아래는 프롬프트 P3-S1 권장 분할(초안).

| T | 담당 | 소유 경로 | 관련 도메인 |
|---|---|---|---|
| T1 | @db-dev | services/common/ | ingest(정합 규칙) |
| T2 | @backend-dev | services/ingest/ | ingest |
| T3 | @db-dev | services/facts/store.py, deal_facts.py | facts |
| T4 | @ai-dev | services/rag/cards.py, tokenizer.py, bm25.py | retrieval |
| T5 | @ai-dev | services/rag/embedding.py, vector.py | retrieval |
| T6 | @ai-dev | services/rag/fusion.py, retriever.py | retrieval |
| T7 | @ai-dev | services/facts/verify.py, policy.py | facts |
| T8 | @backend-dev | services/guard/ | guard |
| T9 | @ai-dev | services/agent/ | chat |
| T10 | @ai-dev | services/router/ | chat |
| T11 | @backend-dev | services/api/ | chat |
| T12 | @backend-dev | services/registry/, services/report/, services/alert/ | delivery |
