# SBOM — RealField Copilot (생성물)

> 생성: `python sdd/99_toolchain/01_automation/sbom.py generate` · 정본: `sdd/01_planning/03_architecture/sbom_inventory.json` · CycloneDX: `sdd/03_build/sbom/rfc-copilot.cdx.json`  
> 이 파일은 손으로 고치지 않는다. 정본을 고친 뒤 다시 생성한다.

## 1. 층 × 상태

| 층 | 의미 | present | planned | decision-pending | forbidden | 계 |
|---|---|---|---|---|---|---|
| SVC | 자체 서비스 코드 | 14 | 2 | 0 | 2 | 18 |
| LIB | 서드파티 라이브러리·런타임 | 1 | 8 | 0 | 0 | 9 |
| AI | AI 모델·프롬프트·설정 | 6 | 2 | 3 | 1 | 12 |
| DAT | 데이터 원천·참조 데이터 | 3 | 3 | 3 | 7 | 16 |
| PLT | 클라우드·외부 서비스 | 1 | 20 | 0 | 0 | 21 |
| DEV | 개발·검증·전달 도구 | 13 | 8 | 0 | 0 | 21 |
| **계** | | **38** | **43** | **6** | **10** | **97** |

## 2. 역할 × 층 (구성요소 수, 금지 포함)

| 역할 | 제목 | RACI 열 | SVC | LIB | AI | DAT | PLT | DEV | 소유 경로 |
|---|---|---|---|---|---|---|---|---|---|
| `orchestrator` | 오케스트레이터(메인 세션) | PM | 0 | 0 | 0 | 0 | 0 | 6 | `CLAUDE.md`, `README.md`, `.agentic-dev/`, `.claude/`, `.mcp.json`, `.gitignore`, `.gitattributes`, `.editorconfig`, `.env.example`, `sdd/00_sources/`, `sdd/01_planning/`, `sdd/02_plan/`, `sdd/03_build/`, `sdd/99_toolchain/` |
| `architect` | 설계 정본·SBOM 관리자 | 아키텍트 | 0 | 1 | 0 | 0 | 0 | 0 | `sdd/01_planning/03_architecture/`, `sdd/01_planning/05_api/`, `sdd/01_planning/08_nonfunctional/`, `sdd/01_planning/09_security/`, `sdd/03_build/sbom/` |
| `data-dev` | 데이터 원천·수집 개발자 | 데이터 | 3 | 0 | 0 | 16 | 3 | 2 | `services/ingest/`, `proof/rone_live_check.py`, `proof/molit_live_check.py`, `services/common/sources.py`, `sdd/01_planning/04_data/source_assessment.md`, `sdd/01_planning/07_integration/` |
| `db-dev` | 정형 저장소·정합 규칙 개발자 | 데이터 | 3 | 1 | 0 | 0 | 0 | 1 | `services/common/`, `services/facts/`, `db/`, `sdd/01_planning/04_data/` |
| `ai-dev` | LLM·RAG·가드레일·에이전트 런타임 개발자 | AI | 7 | 3 | 12 | 0 | 0 | 1 | `services/rag/`, `services/guard/`, `services/agent/`, `services/router/`, `services/registry/`, `services/report/`, `prompts/` |
| `backend-dev` | API·채널 개발자 | BE·인프라 | 5 | 4 | 0 | 0 | 0 | 0 | `services/__init__.py`, `services/api/`, `services/alert/`, `services/telemetry/`, `services/web/`, `sdd/01_planning/02_screen/` |
| `infra-dev` | IaC·CI/CD·운영 개발자 | BE·인프라 | 0 | 0 | 0 | 0 | 18 | 4 | `infra/`, `.github/`, `proof/smoke_dev.py`, `sdd/01_planning/06_iac/`, `sdd/05_operate/` |
| `test-dev` | 시험·평가·검증 담당 | QA | 0 | 0 | 0 | 0 | 0 | 5 | `tests/`, `evals/`, `proof/run_proof.py`, `proof/minitest.py`, `sdd/01_planning/10_test/`, `sdd/04_verify/` |
| `sec-reviewer` | 보안·라이선스 검토자(읽기 전용) | 컴플라이언스 | 0 | 0 | 0 | 0 | 0 | 2 | — (검토 전용) |

## SVC — 자체 서비스 코드

| ID | 구성요소 | RC·RI | 버전 | 공급자 | 라이선스 | 상태 | 소유 | 단계 | 결정 |
|---|---|---|---|---|---|---|---|---|---|
| SVC-01 | 공통 정합 규칙(금액·면적·지역코드·해제거래) | — | 0.1.0-dev | RFC 팀 | LicenseRef-internal | present | `db-dev` | P4-S1 | — |
| SVC-02 | 출처 레지스트리 ALLOWED_SOURCES·admit() | — | 0.1.0-dev | RFC 팀 | LicenseRef-internal | present | `data-dev` | P1-S4 | — |
| SVC-03 | 수집기(실거래가·정책브리핑) | RC-10 | — | RFC 팀 | LicenseRef-internal | present | `data-dev` | P4-S1·S7 | — |
| SVC-04 | 정형 수치 도구 deal_facts·verify_answer·응답 정책 | RC-05 | — | RFC 팀 | LicenseRef-internal | present | `db-dev` | P4-S2·S6 | — |
| SVC-05 | 하이브리드 검색(카드·BM25·벡터·RRF·리랭커) | RC-08 | — | RFC 팀 | LicenseRef-internal | present | `ai-dev` | P4-S3~S5 | — |
| SVC-06 | 가드레일 L1~L4(GR-01~13)·구조화 에러 | RC-07 | — | RFC 팀 | LicenseRef-internal | present | `ai-dev` | P5-S1 | — |
| SVC-07 | 에이전트 루프·메모리·L5 감시·L6 이관 | RC-03·RC-04·RC-05·RC-12 | — | RFC 팀 | LicenseRef-internal | present | `ai-dev` | P5-S2 | — |
| SVC-08 | 모델 라우터 | RC-06 | — | RFC 팀 | LicenseRef-internal | present | `ai-dev` | P5-S3 | — |
| SVC-09 | chat-api·SSE | RC-02 | — | RFC 팀 | LicenseRef-internal | present | `backend-dev` | P5-S4 | — |
| SVC-10 | 에이전트 레지스트리·수명주기 | RC-13 | — | RFC 팀 | LicenseRef-internal | present | `ai-dev` | P5-S5 | — |
| SVC-11 | 지역 비교 보고서(허브앤스포크) | RC-14 | — | RFC 팀 | LicenseRef-internal | present | `ai-dev` | P5-S5 | — |
| SVC-12 | 알림 워커·구독 | RC-09 | — | RFC 팀 | LicenseRef-internal | present | `backend-dev` | P5-S6 | — |
| SVC-13 | 텔레메트리·감사 로그 | RC-15 | — | RFC 팀 | LicenseRef-internal | planned | `backend-dev` | P5-S4 | — |
| SVC-14 | Web UI(SSE 수신·취소) | RC-01 | — | RFC 팀 | LicenseRef-internal | present | `backend-dev` | P5-S4 이후 | — |
| SVC-15 | DB 마이그레이션(up·down 쌍) | — | — | RFC 팀 | LicenseRef-internal | planned | `db-dev` | P4-S2 | — |
| SVC-16 | services 패키지 루트 | — | 0.1.0-dev | RFC 팀 | LicenseRef-internal | present | `backend-dev` | P0-S2 | — |

## LIB — 서드파티 라이브러리·런타임

| ID | 구성요소 | RC·RI | 버전 | 공급자 | 라이선스 | 상태 | 소유 | 단계 | 결정 |
|---|---|---|---|---|---|---|---|---|---|
| LIB-01 | CPython(표준 라이브러리 포함) | — | 3.12 | Python Software Foundation | PSF-2.0 | present | `architect` | P0 | — |
| LIB-02 | FastAPI(운영 HTTP 어댑터) | RC-02 | — | FastAPI 프로젝트 | MIT | planned | `backend-dev` | P7 | — |
| LIB-03 | uvicorn(ASGI 서버) | RC-02 | — | Encode | BSD-3-Clause | planned | `backend-dev` | P7 | — |
| LIB-04 | psycopg 3(PostgreSQL 드라이버) | RI-08 | — | Psycopg 프로젝트 | LGPL-3.0-only | planned | `db-dev` | P7 | — |
| LIB-05 | redis-py(세션·case facts 저장 어댑터) | RI-09 | — | Redis | MIT | planned | `ai-dev` | P7 | — |
| LIB-06 | openai(Python SDK, OpenAI 호환 클라이언트) | RC-06 | — | OpenAI | Apache-2.0 | planned | `ai-dev` | P5-S3·P7 | — |
| LIB-07 | azure-identity(관리 ID 토큰) | RI-15 | — | Microsoft | MIT | planned | `backend-dev` | P7 | — |
| LIB-08 | azure-search-documents(AI Search 클라이언트) | RI-07 | — | Microsoft | MIT | planned | `ai-dev` | P7 | — |
| LIB-09 | opentelemetry-sdk(추적·지표) | RC-15 | — | OpenTelemetry | Apache-2.0 | planned | `backend-dev` | P7 | — |

## AI — AI 모델·프롬프트·설정

| ID | 구성요소 | RC·RI | 버전 | 공급자 | 라이선스 | 상태 | 소유 | 단계 | 결정 |
|---|---|---|---|---|---|---|---|---|---|
| AI-01 | 매니지드 LLM 등급 mini·mid·large(Azure OpenAI 배포, 라우터가 등급→배포 매핑) | RI-04·RI-05·RC-06 | 배포 이름 미정(P7) | Microsoft Azure OpenAI | Azure OpenAI 서비스 약관 | planned | `ai-dev` | P5-S3·P7 | — |
| AI-02 | 자체 호스팅 small 모델(민감 요청 전용) | RI-06 | 모델 미정 | 미정 | 미정 — 선정 시 확인 | planned | `ai-dev` | P5-S3·P7 | — |
| AI-03 | HashingEmbedder(문자 n-gram 해시, 결정적, 시험·D5 이전 기본값) | RC-08 | hash-ngram-256 | RFC 팀 | LicenseRef-internal | present | `ai-dev` | P4-S4 | — |
| AI-04 | BGE-M3 다국어 임베딩(자체 호스팅 후보) | RC-08 | — | BAAI | MIT | decision-pending | `ai-dev` | P8-S2 | D5 |
| AI-05 | 관리형 임베딩(같은 Azure 테넌트) | RI-04 | — | Microsoft Azure OpenAI | Azure OpenAI 서비스 약관 | decision-pending | `ai-dev` | P8-S2 | D5 |
| AI-06 | 결정적 어휘 중첩 리랭커(상위 30→8) | RC-08 | — | RFC 팀 | LicenseRef-internal | present | `ai-dev` | P4-S5 | — |
| AI-07 | 교차 인코더 리랭커(2단계) | RC-08 | — | 미정 | 미정 — 선정 시 확인 | decision-pending | `ai-dev` | 2단계 | D5 이후 |
| AI-08 | 시스템 프롬프트 chat-agent@1.0.0(L0 정책) | RC-03 | 1.0.0 | RFC 팀 | LicenseRef-internal | present | `ai-dev` | P5-S1 | — |
| AI-09 | 라우팅 규칙 routing_rules.yaml(v3) | RC-06 | v3 | RFC 팀 | LicenseRef-internal | present | `ai-dev` | P5-S3 | — |
| AI-10 | 에이전트 레지스트리 agents.yaml(AGT-01~09) | RC-13 | — | RFC 팀 | LicenseRef-internal | present | `ai-dev` | P5-S5 | — |
| AI-11 | 도구 스키마 tools.schema.json(GR-08 인자 검사) | RC-05 | — | RFC 팀 | LicenseRef-internal | present | `ai-dev` | P5-S1 | — |

## DAT — 데이터 원천·참조 데이터

| ID | 구성요소 | RC·RI | 버전 | 공급자 | 라이선스 | 상태 | 소유 | 단계 | 결정 |
|---|---|---|---|---|---|---|---|---|---|
| DAT-01 | 국토교통부 아파트 매매 실거래가(공공데이터포털 API) | RX-01 | — | 국토교통부 | 이용허락범위 제한 없음 | planned | `data-dev` | P4-S1 | D4(실키 수집 — 게이트웨이 04 HTTP_ERROR, 로컬은 픽스처) |
| DAT-02 | 국토교통부 아파트 전월세 실거래가(공공데이터포털 API) | RX-01 | — | 국토교통부 | 이용허락범위 제한 없음 | planned | `data-dev` | P4-S1 | — |
| DAT-03 | 한국부동산원 R-ONE 통계 Open API | — | — | 한국부동산원 | 통계 Open API 이용 조건(출처 표시 '한국부동산원 R-ONE', 약관 원문 확인 전 DEV 만 — 결정 X12) | present | `data-dev` | P4 | D8 |
| DAT-04 | 정책브리핑 보도자료(공공누리 제1유형만) | RX-02 | — | 문화체육관광부(정책브리핑) | KOGL-1(출처표시) | planned | `data-dev` | P4-S7 | — |
| DAT-05 | 시군구 코드표 sgg_codes.csv(269행) | — | — | rfc-collector data/(행정구역 코드) | 출처·이용 조건 확인 필요(행정구역 코드 원천) | present | `data-dev` | P1-S1 | — |
| DAT-06 | 법정동 시군구 코드 lawd_sgg.csv(269행, sgg_codes 와 차이 0) | — | — | 웹크롤링에이전트 infra/data | 출처·이용 조건 확인 필요(행정구역 코드 원천) | present | `data-dev` | P1-S1 | — |
| DAT-07 | 서울·경기 공개 CSV 기초 자료(3,981,475건) | — | — | 공개 CSV(기초자료 임포트 보고서) | 확인 전 — 미사용 | decision-pending | `data-dev` | P1-S2 | 결정 로그(라이선스 확인) |
| DAT-08 | 법령·조항 문서(벡터 출처 확장 후보) | RX-02 | — | 법령 원천(미정) | 이용 조건 원문 확인 전 | decision-pending | `data-dev` | P8-S2 | 벡터 출처 확장 |
| DAT-09 | 사내 FAQ(벡터 출처 확장 후보, 비식별 승인 필요) | — | — | 사내 | 사내 자료 — 비식별 승인 전 | decision-pending | `data-dev` | P8-S2 | 벡터 출처 확장 |

## PLT — 클라우드·외부 서비스

| ID | 구성요소 | RC·RI | 버전 | 공급자 | 라이선스 | 상태 | 소유 | 단계 | 결정 |
|---|---|---|---|---|---|---|---|---|---|
| PLT-01 | App Service(chat-api, 슬롯 2: prod·staging) | RI-01 | — | Microsoft Azure | Microsoft Azure 서비스 약관 | planned | `infra-dev` | P7-S1 | — |
| PLT-02 | Container Registry(관리자 끔·공용 접근 Disabled·PE·AcrPull/AcrPush — 결정 X8) | RI-02 | — | Microsoft Azure | Microsoft Azure 서비스 약관 | planned | `infra-dev` | P7-S1 | — |
| PLT-03 | API Management(AI 게이트웨이·백엔드 풀) | RI-03 | — | Microsoft Azure | Microsoft Azure 서비스 약관 | planned | `infra-dev` | P7-S1 | — |
| PLT-04 | Azure OpenAI(주 리전) | RI-04 | — | Microsoft Azure | Microsoft Azure 서비스 약관 | planned | `infra-dev` | P7-S1 | — |
| PLT-05 | Azure OpenAI(보조 리전) | RI-05 | — | Microsoft Azure | Microsoft Azure 서비스 약관 | planned | `infra-dev` | P7-S1 | — |
| PLT-06 | 자체 호스팅 모델 VM | RI-06 | — | Microsoft Azure | Microsoft Azure 서비스 약관 | planned | `infra-dev` | P7-S1 | — |
| PLT-07 | Azure AI Search(BM25·ko.lucene·벡터·RRF) | RI-07 | — | Microsoft Azure | Microsoft Azure 서비스 약관 | planned | `infra-dev` | P7-S1 | — |
| PLT-08 | PostgreSQL 16(Flexible Server, Entra 인증만) | RI-08 | 16 | Microsoft Azure | Microsoft Azure 서비스 약관 | planned | `infra-dev` | P7-S1 | — |
| PLT-09 | Azure Cache for Redis(세션·case facts) | RI-09 | — | Microsoft Azure | Microsoft Azure 서비스 약관 | planned | `infra-dev` | P7-S1 | — |
| PLT-10 | Blob Storage(raw 보관·세션 이관) | RI-10 | — | Microsoft Azure | Microsoft Azure 서비스 약관 | planned | `infra-dev` | P7-S1 | — |
| PLT-11 | Key Vault | RI-11 | — | Microsoft Azure | Microsoft Azure 서비스 약관 | planned | `infra-dev` | P7-S1 | — |
| PLT-12 | Application Insights · Log Analytics | RI-12 | — | Microsoft Azure | Microsoft Azure 서비스 약관 | planned | `infra-dev` | P7-S1 | — |
| PLT-13 | VNet 10.40.0.0/16 · Private Endpoint 6(PPT 5 + ACR) · 사설 DNS 7 · 서브넷 5 | RI-13 | — | Microsoft Azure | Microsoft Azure 서비스 약관 | planned | `infra-dev` | P7-S1 | — |
| PLT-14 | Container Apps(retrieval·alert·ingest) | RI-14 | — | Microsoft Azure | Microsoft Azure 서비스 약관 | planned | `infra-dev` | P7-S1 | — |
| PLT-15 | 사용자 할당 관리 ID(uami, RBAC 6개·키 0개) | RI-15 | — | Microsoft Azure | Microsoft Azure 서비스 약관 | planned | `infra-dev` | P7-S1 | — |
| PLT-16 | 경보·예산(RG-11 예산 80%) | RI-16 | — | Microsoft Azure | Microsoft Azure 서비스 약관 | planned | `infra-dev` | P7-S1 | — |
| PLT-20 | GitHub Actions 자체 호스팅 러너 VM(snet-runner · NAT Gateway, Ubuntu 24.04) + actions/runner | RX-03 | — | Microsoft Azure · GitHub | Microsoft Azure 서비스 약관 · actions/runner MIT | planned | `infra-dev` | P7-S2 | — |
| PLT-21 | GitHub OIDC 배포 관리 ID(환경별 · 연합 자격 증명 · 최소 역할 4개) | RX-03 · RTB-6 | — | Microsoft Azure · GitHub | Microsoft Azure 서비스 약관 | planned | `infra-dev` | P7-S2 | — |
| PLT-17 | 공공데이터포털(data.go.kr) 실거래가 API 게이트웨이 | RX-01 | — | 공공데이터포털 | 공공데이터포털 이용약관(일 5,000건) | planned | `data-dev` | P4-S1 | — |
| PLT-18 | 정책브리핑(www.korea.kr) | RX-02 | — | 문화체육관광부 | robots Allow · 공공누리 문서별 표시 | planned | `data-dev` | P4-S7 | — |
| PLT-19 | R-ONE Open API | — | — | 한국부동산원 | 통계 Open API 이용 조건 | present | `data-dev` | P4 | D8 |

## DEV — 개발·검증·전달 도구

| ID | 구성요소 | RC·RI | 버전 | 공급자 | 라이선스 | 상태 | 소유 | 단계 | 결정 |
|---|---|---|---|---|---|---|---|---|---|
| DEV-01 | Claude Code(CLI·Desktop) | RX-06 | — | Anthropic | Anthropic 상용 약관 | present | `orchestrator` | P0 | — |
| DEV-02 | 팀 하네스(.claude settings·hooks·agents·rules·skills · CLAUDE.md · .mcp.json) | H1~H5 | — | RFC 팀(ref-project 이식) | LicenseRef-internal | present | `orchestrator` | P0-S1 | — |
| DEV-03 | 계약 contract.json(build·proof·deploy_dev·verify_dev) | H6 | — | RFC 팀 | LicenseRef-internal | present | `orchestrator` | P0-S2 | — |
| DEV-04 | proof 러너(run_proof·minitest) | H6 | — | RFC 팀 | LicenseRef-internal | present | `test-dev` | P0-S2 | — |
| DEV-05 | SDD 자동화(doc_lint·trace_lint·secret_scan·comment_tool·evidence_lint·sbom) | RG-01~03·07·14 | — | RFC 팀 | LicenseRef-internal | present | `orchestrator` | P0 | — |
| DEV-06 | 시험 tests/(AC 시험 test_acN_·하네스 시험) | RG-04 | — | RFC 팀 | LicenseRef-internal | present | `test-dev` | P0~P6 | — |
| DEV-07 | 평가 하네스 evals/(골든셋·레드팀·run_eval) | RC-11 | — | RFC 팀 | LicenseRef-internal | present | `test-dev` | P6-S1·S2 | — |
| DEV-08 | FakeModel(대본형 결정적 모델 스텁) | — | — | RFC 팀 | LicenseRef-internal | planned | `ai-dev` | P5-S2 | — |
| DEV-09 | 스모크 proof/smoke_dev.py(healthz·SSE 첫 이벤트) | RG-09 | — | RFC 팀 | LicenseRef-internal | present | `infra-dev` | P7-S2 | — |
| DEV-20 | R-ONE 실제 쿼리 검증 proof/rone_live_check.py(키 없는 샘플 모드·오류 코드) | D8 | — | RFC 팀 | LicenseRef-internal | present | `data-dev` | P4-S1 | — |
| DEV-21 | 실거래가 실제 엔드포인트·키 검증 proof/molit_live_check.py(전월세·매매·인증 오류) | D4 | — | RFC 팀 | LicenseRef-internal | present | `data-dev` | P4-S1 | — |
| DEV-10 | GitHub · Actions 워크플로(PR 게이트·릴리스·카나리) | RX-03·RC-16 | — | GitHub | GitHub 서비스 약관 | present | `infra-dev` | P7-S2 | — |
| DEV-11 | IaC infra/(main.bicep·modules·bicepparam) | RI-01~16 | — | RFC 팀 | LicenseRef-internal | present | `infra-dev` | P7-S1 | — |
| DEV-12 | Azure CLI · Bicep · azd | — | — | Microsoft | MIT | planned | `infra-dev` | P7 | — |
| DEV-13 | MCP postgres 서버(${PG_MCP_PACKAGE}, 읽기 전용 rfc_reader) | — | 패키지 미고정 | 커뮤니티(선정 필요) | 선정 시 확인 | planned | `db-dev` | P4-S2 | — |
| DEV-14 | MCP realfield-docs(HTTP, 정본 문서 조회) | — | — | RFC 팀 | LicenseRef-internal | planned | `orchestrator` | P2 | — |
| DEV-15 | pip-audit(의존성 CVE) | RG-07 | — | PyPA | Apache-2.0 | planned | `sec-reviewer` | P6-S2 | — |
| DEV-16 | Trivy(이미지 취약점·SBOM 교차 확인) | RG-07 | — | Aqua Security | Apache-2.0 | planned | `sec-reviewer` | P7-S2 | — |
| DEV-17 | Playwright(Python, 화면 캡처 검증) | — | — | Microsoft | Apache-2.0 | planned | `test-dev` | P5-S4·P6 | — |
| DEV-18 | pytest(선택 — 현재는 proof/minitest 로 실행) | — | — | pytest-dev | MIT | planned | `test-dev` | P0 | — |
| DEV-19 | Git | — | — | Git 프로젝트 | GPL-2.0-only | present | `orchestrator` | P0 | — |

## 금지 구성요소 (들어오면 C7·C8 FAIL)

| ID | 층 | 구성요소 | 사유 | 감지 |
|---|---|---|---|---|
| SVC-90 | SVC | rfc-collector 옛 재시도 코드표 RETRY_CODES={01,05,23}·AMOUNT_UNIT 'E3' 주석 | 오류 22(일 한도)는 재시도가 아니라 수집 중단이다. 이식 금지. | `RETRY_CODES\s*=\s*\{[^}]*["']23["']` |
| SVC-91 | SVC | RFQ 리테일 전용 의도 체계·상품 청킹·리테일 골든셋·quotes 시험 데이터 | 부동산 도메인과 무관하다. 이식 금지. | 문서 통제 |
| AI-90 | AI | rfc-collector HashEmbedder·전수 비교 벡터 색인·2-gram 토크나이저의 운영 사용 | 시험 전용 자산이다. 운영 색인은 Azure AI Search(ko.lucene/nori)·HNSW. | `\bHashEmbedder\b` |
| DAT-90 | DAT | 네이버 검색 API 결과 | 특약상 AI 입력·저장·파생물 금지 | `openapi\.naver\.com` |
| DAT-91 | DAT | 네이버 부동산 | robots·약관이 자동 수집 금지 | `land\.naver\.com` |
| DAT-92 | DAT | 한방(공인중개사협회) | robots 전면 거부 — 서면 제휴만(D3) | 문서 통제 |
| DAT-93 | DAT | 국토교통부 웹사이트 직접 크롤링 | robots 307 반복 — 크롤러 정책상 금지 | `www\.molit\.go\.kr` |
| DAT-94 | DAT | 부동산원 통계 웹 페이지 | /r-one/statistics/ robots Disallow | `reb\.or\.kr/r-one/statistics` |
| DAT-95 | DAT | 금융위원회 보도자료 | 문서별 공공누리 유형 미표시 — 보류 | `fsc\.go\.kr` |
| DAT-96 | DAT | 크롤링 연습 데이터(quotes.toscrape.com) | 부동산과 무관 | `quotes\.toscrape\.com` |

## 판정 (생성 시점, C10 제외)

| 판정 | 이름 | 결과 | 오류 수 |
|---|---|---|---|
| C1 | 스키마·참조 | PASS | 0 |
| C2 | 역할 실체 | PASS | 0 |
| C3 | 소유 MECE | PASS | 0 |
| C4 | SBOM↔소유 일치 | PASS | 0 |
| C5 | 상태 현행성 | PASS | 0 |
| C6 | 의존성 등록 | PASS | 0 |
| C7 | 금지 구성요소 | PASS | 0 |
| C8 | 데이터 원천 정합 | PASS | 0 |
| C9 | 라이선스 | PASS | 0 |
| C10 | 산출물 최신 | SKIP | 0 |
