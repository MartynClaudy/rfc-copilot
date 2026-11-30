# 03_build — INDEX

지금의 구현 상태(current-state). 실행 로그 금지. 서술 순서: Absorbed Planning → entry → router → leaf → modules → behavior.

- **Absorbed Planning**: 슬라이스 S1(시세 1턴·질문 가이드)과 S2(수집기·계보·하이브리드 검색)가 구현됐다. 구현 AC 는 `trace_lint.py` covered 목록이 정본이다.
- **entry**: `python -m services.api.server --port 8787 --today 2026-11-30` → `GET /`(채팅 화면 `services/web/index.html`), `POST /v1/chat/stream`(SSE), `GET /v1/healthz`, `GET /v1/readyz`
- **router**: 아직 없음 — 모델은 결정적 `FakeModel`(질의 분해 + 응답 정책). 실제 LLM 라우터는 슬라이스 S3(T10).
- **leaf / modules**:
  - `services/common/` — 정합 규칙(`units.py` 금액·평·표기), 출처 레지스트리(`sources.py`)
  - `services/ingest/parser.py` — XML 안전 파싱(DOCTYPE·ENTITY 거부), 결과 코드 분류(MOLIT-1 표), 정규화
  - `services/ingest/collector.py` — 실거래가 수집기(호스트 고정·재시도 ≤ 2·중단 코드·일일 예산 5,000·키 비노출·raw 보관·batch_id). 매매만, 전월세는 다음 단계
  - `services/rag/` — 지역 색인(구체성)·토크나이저·BM25(k1 1.2·b 0.4·필드 가중치)·해시 임베딩(hash-ngram-256)·RRF(k 60)·리랭커·`rag_search`(도구 등록)
  - `services/facts/` — `store.py`(sqlite 정형 저장소·upsert·deal_facts, SELECT + LIMIT 만), `verify.py`(숫자·출처 대조), `policy.py`(답변 문장·데이터 없음·최신성 고지)
  - `services/agent/` — `decompose.py`(질의 분해), `fake_model.py`, `loop.py`(L5 한도·L3 허용목록·L4 GR-12)
  - `services/api/server.py` — 표준 라이브러리 HTTP 서버, SSE
- **behavior**: 데이터는 시험용 가상 픽스처(`evals/fixtures/molit/`)뿐이다(실키 D4 미해결 — 수집기는 가짜 fetch 로만 시험). FakeModel 은 rag_search 를 아직 부르지 않는다(서술형 답은 S4). 가드레일 L1 대부분·라우터·이관·레지스트리는 아직 없다.
