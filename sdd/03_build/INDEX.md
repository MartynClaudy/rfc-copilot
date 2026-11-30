# 03_build — INDEX

지금의 구현 상태(current-state). 실행 로그 금지. 서술 순서: Absorbed Planning → entry → router → leaf → modules → behavior.

- **Absorbed Planning**: 슬라이스 S1("개포동 30평대 요즘 매매가")이 화면까지 끝까지 돈다. AC-1~5·8·9·11~18·32~39·48 구현, 나머지 AC 는 pending(`trace_lint.py`).
- **entry**: `python -m services.api.server --port 8787 --today 2026-11-30` → `GET /`(채팅 화면 `services/web/index.html`), `POST /v1/chat/stream`(SSE), `GET /v1/healthz`, `GET /v1/readyz`
- **router**: 아직 없음 — 모델은 결정적 `FakeModel`(질의 분해 + 응답 정책). 실제 LLM 라우터는 슬라이스 S3(T10).
- **leaf / modules**:
  - `services/common/` — 정합 규칙(`units.py` 금액·평·표기), 출처 레지스트리(`sources.py`)
  - `services/ingest/parser.py` — XML 안전 파싱(DOCTYPE·ENTITY 거부), 결과 코드 분류(MOLIT-1 표), 정규화
  - `services/facts/` — `store.py`(sqlite 정형 저장소·upsert·deal_facts, SELECT + LIMIT 만), `verify.py`(숫자·출처 대조), `policy.py`(답변 문장·데이터 없음·최신성 고지)
  - `services/agent/` — `decompose.py`(질의 분해), `fake_model.py`, `loop.py`(L5 한도·L3 허용목록·L4 GR-12)
  - `services/api/server.py` — 표준 라이브러리 HTTP 서버, SSE
- **behavior**: 데이터는 시험용 가상 픽스처(`evals/fixtures/molit/`)뿐이다. 실키 수집(D4)·하이브리드 검색·가드레일 L1 대부분·이관·레지스트리는 아직 없다.
