---
paths:
  - "services/rag/**"
  - "services/facts/**"
  - "services/ingest/**"
---

# RAG·수치 규칙 (ADR-104 · PPT 25·29·38장)

- 답변에 들어가는 숫자는 `deal_facts`(정형 저장소 SQL) 결과만 쓴다. 문서 카드의 숫자는 설명용이다.
- `ALLOWED_SOURCES` 밖의 source를 가진 카드는 색인 단계에서 예외로 거부한다(조용히 건너뛰지 않는다).
- 해제 거래(`cdealType`)와 토지임대부(`landLeaseholdGbn=Y`)는 집계에서 제외하고 건수로만 보고한다.
- 검색·결합은 결정적이어야 한다: 동점은 card_id 순, 임베딩 폴백은 해시 기반.
- `serviceKey`·요청 URL을 로그·예외 메시지에 넣지 않는다.
