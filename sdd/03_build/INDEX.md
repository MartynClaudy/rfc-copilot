# 03_build — INDEX

지금의 구현 상태(current-state). 실행 로그 금지. 서술 순서: Absorbed Planning → entry → router → leaf → modules → behavior.

- **Absorbed Planning**: 슬라이스 S1~S6(시세 1턴·수집·하이브리드 검색·정책 Q&A·대화·보고서·알림·운영 배포 골격)이 구현됐다. 구현 AC 는 `trace_lint.py` covered 목록이 정본이다.
- **entry**: `python -m services.api.server --port 8787 --today 2026-11-30` → `GET /`(채팅 화면 `services/web/index.html`), `POST /v1/chat/stream`(SSE, 대화 계층 경유), `GET /v1/healthz`, `GET /v1/readyz`(실거래·지수 데이터 모드·수집 상태), `GET /v1/guide`, `POST /v1/alerts/subscriptions`, `GET /v1/alerts`
- **router**: `services/router/router.py` + `routing_rules.yaml`(v3, JSON 문법 YAML) — 민감 요청 자체 호스팅만·예산 강등·429/5xx 장애조치 ≤ 3. `RoutedModel` 이 L0 정책 프롬프트(`prompts/chat-agent@1.0.0.md`)를 붙여 루프에 잇는다. 로컬 서버는 아직 결정적 `FakeModel` 을 쓴다(실제 모델 백엔드는 P7).
- **leaf / modules**:
  - `services/common/` — 정합 규칙(`units.py` 금액·평·표기), 출처 레지스트리(`sources.py`)
  - `services/ingest/parser.py` — XML 안전 파싱(DOCTYPE·ENTITY 거부), 결과 코드 분류(MOLIT-1 표), 정규화
  - `services/ingest/collector.py` — 실거래가 수집기(호스트 고정·재시도 ≤ 2·중단 코드·일일 예산 5,000·키 비노출·raw 보관·batch_id). 매매만, 전월세는 다음 단계
  - `services/ingest/press.py` — 정책브리핑 보도자료(공공누리 제1유형만) 파서·문의처 제거·PII 마스킹·300~500자 1문장 겹침 카드·해시 변경 감지·24 h 재확인·거부 감사. 운영 본문(문서 뷰어 iframe) 수집 단계는 아직 없음
  - `services/agent/` 대화 계층 — `memory.py`(case facts 요약 금지·최근 6턴), `escalation.py`(GR-19 이관 티켓, PII 마스킹), `conversation.py`(세션·이관 판정, 레지스트리 허용목록), `tools.schema.json`(도구 계약)
  - `services/registry/` — `agents.yaml`(AGT-01~09, 모두 eval.status = draft) + lint(필수 6항목·도구 리뷰·프롬프트 존재) + `release.py`(릴리스 컨트롤러: draft → evaluated → approved(기준 + 승인자) → canary 10% → active 24 h, 롤백 = 레지스트리 포인터 + 라우터 가중치 0 · 10분 SLA)
  - `services/report/orchestrator.py` — 허브앤스포크 보고서(위임 봉투 4요소·동시 20·검증자 재계산·미지지)
  - `services/alert/alerts.py` — 구독(5자리·기준 %)·전월 대비 월 중위 변동 알림
  - `services/rag/` — 지역 색인(구체성)·토크나이저·BM25(k1 1.2·b 0.4·필드 가중치)·해시 임베딩(hash-ngram-256)·RRF(k 60)·리랭커·`rag_search`(도구 등록)
  - `services/facts/` — `store.py`(sqlite 정형 저장소·upsert·deal_facts, SELECT + LIMIT 만), `stats.py`(R-ONE 지수 stat_facts — 자연키·개정 이력·격리·최신성, 같은 연결), `verify.py`(숫자·출처 대조 + 지수 소수·% 대조), `policy.py`(답변 문장·데이터 없음·최신성 고지·지수 답·숫자 조사)
  - `services/facts/lookback.py` — 마지막 거래 역산(deal_lookback: 최근 창 0건이면 같은 조건으로 최대 24개월 거슬러, 미수집 달만 API 1회 · 수집 기록 collected_months · 중단 코드에서 멈춤, 개별 거래 미반환 — X13)
  - `services/ingest/rone.py` — R-ONE 수집기(호스트 고정·본문 JSON 해석·INFO-200 빈 결과·ERROR-290 중단·ERROR-300 재시도 0·일시 오류 ≤ 2·일 1,000회·키·URL 비노출) · `services/common/regions.py`(시도 약칭표·R-ONE 분류 → 법정 시군구 코드, 모호하면 격리)
  - `services/guard/guard.py` — L1(GR-01 길이·02 주입·03 PII 마스킹·04 금지 주제)·L3(GR-08 스키마·09 SQL)·L4(GR-13 출력 PII)·GR-18 민감 표시, 6필드 구조화 에러
  - `services/agent/` — `decompose.py`(질의 분해), `fake_model.py`, `guide.py`, `loop.py`(L1 연결·L3 GR-07~09·L5 한도·L4 GR-11 재검색 1회 후 기권·GR-12·GR-13)
  - `services/api/server.py` — 표준 라이브러리 HTTP 서버, SSE
- **delivery**(작성됨·배포 없음):
  - `.github/workflows/pr-gates.yml` — RG-01·14·주석·증거·RG-04·07·08 build·lint·PROD 빌드(workflow_call 로 재사용)
  - `.github/workflows/release.yml` — OIDC 로그인 → what-if(`whatif_gate.py` 삭제 0) → `az acr build` → 스테이징 슬롯 → `proof/smoke_dev.py` → 스왑 → 5분 관찰·재스왑
  - `infra/main.bicep` + `modules/`(VNet·사설 엔드포인트 6·관리 ID·RBAC·공용 접근 차단·예산 · 자체 호스팅 러너 VM + NAT — 결정 X8) · `infra/runner/`(cloud-init · 러너 등록 스크립트) · `infra/bootstrap/deploy-identity.bicep`(CI OIDC 배포 주체 — 환경별 관리 ID · 최소 역할 4개, 결정 X9) · `infra/docker/`(비루트, PROD 는 주석 제거본)
  - 현재 판정: `sdd/04_verify/gates_status.md`
- **behavior**: 데이터는 시험용 가상 픽스처(`evals/fixtures/molit/`)뿐이다(실키 D4 미해결 — 수집기는 가짜 fetch 로만 시험). FakeModel 의 정책 Q&A 는 rag_search(보도자료) 결과에서 질문의 정책 핵심어가 모두 있는 카드만 근거로, 숫자 없는 문장을 원문 순서로 발췌·인용한다. 수명주기 전이·카나리·롤백은 판정 로직만 있고(S6), 실제 LLM·운영 저장소(Redis·PostgreSQL)·Azure 배포는 아직 없다.
