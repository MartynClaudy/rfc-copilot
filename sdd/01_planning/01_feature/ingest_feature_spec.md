# ingest_feature_spec — 수집·정규화·출처 판정 (INGEST)

> 출처: PPT 27·29·30·33·38·63장, `00_sources/rfq/부동산_하이브리드RAG_검토.md`, `00_sources/rfq/실거래가_API_수집_검증보고서.md`, `04_data/source_assessment.md` · 계획: `02_plan/01_feature/ingest_todos.md`
> EARS 키워드(When/While/Where/If…then/shall)는 영어로 고정해 기계가 판정한다. AC-n 은 저장소 전체에서 유일하다.

## Acceptance Criteria (EARS)

- **AC-1** (Event) RFC-F006 When the normalizer reads a trade item whose dealAmount is "82,500", the normalizer shall store amount_won as the integer 825000000.
- **AC-2** (Ubiquitous) RFC-F006 The normalizer shall store the exclusive area in m2 together with pyeong computed as m2 / 3.305785 rounded to 1 decimal place.
- **AC-3** (Event) RFC-F006 When a trade item has a non-empty cdealType, the normalizer shall set is_cancelled to 1 so that 0 cancelled deals enter any aggregate.
- **AC-4** (Unwanted) RFC-F006 If an API response contains a DOCTYPE or ENTITY declaration, then the parser shall reject the whole response and store 0 rows.
- **AC-5** (Event) RFC-F006 When the same API response is ingested 2 times, the store shall keep exactly the same row count by upserting on row_hash (sha256 first 24 chars plus a same-content sequence).
- **AC-6** (Unwanted) RFC-F006 If the API returns result code 22 or 20, 30, 31, 32, then the collector shall stop the sync and make 0 further calls in that run. (pending: T2 수집기 — 슬라이스 S2)
- **AC-7** (Unwanted) RFC-F006 If any collector error is raised, then the error message and logs shall contain 0 occurrences of the serviceKey value. (pending: T2 수집기 — 슬라이스 S2)
- **AC-8** (Optional) RFC-F006 Where a document source is not registered in ALLOWED_SOURCES, the indexer shall reject it with 1 non-empty reason instead of skipping silently.
- **AC-9** (Optional) RFC-F006 Where the source is korea_kr_press, the indexer shall admit only documents whose KOGL type is 1 and admit 0 documents of type 2, 3 or 4.
- **AC-10** (Ubiquitous) RFC-F007 The pipeline shall attach the same batch_id to 100% of rows from raw file to normalized row, aggregate and citation. (pending: T2·T3 계보 — 슬라이스 S2)

## Out of scope
- 네이버 검색 결과·네이버 부동산·한방 매물 데이터, 크롤링 시험 데이터(quotes.toscrape.com) 색인
