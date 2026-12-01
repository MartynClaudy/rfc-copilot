# 07_integration — 외부 연계 명세와 회복력 규칙

| 문서 ID | 주차·단계 | 작성일 | 입력(근거) | 상태 |
|---|---|---|---|---|
| RFC-INT-01 | P2-S4 · 연계 명세(슬라이스 S2) | 2026-11-30 | PPT 29·30·37·38장 · `00_sources/rfq/실거래가_API_수집_검증보고서.md`(MOLIT-1) · `00_sources/rfq/부동산_하이브리드RAG_검토.md` · `00_sources/decision_log.md`(X1~X3) | 초안 |

## 1. RIF-D01 국토교통부 아파트 실거래가 (공공데이터포털)

| 항목 | 값 |
|---|---|
| 호스트 | `apis.data.go.kr` **고정**(그 밖의 호스트로 요청하지 않음 — SSRF 방지) |
| 매매 | `/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade` (데이터셋 15126469) |
| 전월세 | `/1613000/RTMSDataSvcAptRent/getRTMSDataSvcAptRent` (데이터셋 15126474) |
| 상세 API | `…RTMSDataSvcAptTradeDev` — 이 키로는 403·30(미승인). **기본값으로 쓰지 않는다** |
| 필수 인자 | `LAWD_CD`(5자리) · `DEAL_YMD`(YYYYMM) · `serviceKey` |
| 선택 인자 | `pageNo` · `numOfRows`(1000) |
| 응답 | XML. `DOCTYPE`·`ENTITY` 선언이 있으면 응답 전체 거부(파서) |
| 오퍼레이션 이름 | 엔드포인트만 부르면 오류 12 — 오퍼레이션 이름까지 붙인다 |
| 인증 오류 형식 | 일반 응답(`header/resultCode`)과 다른 `OpenAPI_ServiceResponse/cmmMsgHeader`(`returnReasonCode` 30 = 등록되지 않은 서비스키) — 둘 다 구분해 처리 |

### 실제 호출 검증(2026-12-01, `proof/molit_live_check.py`)

| 판정 | 결과 |
|---|---|
| 전월세(LAWD_CD 11680 · DEAL_YMD 202510) | `000` · totalCount 2,073 · 필드 deposit·monthlyRent·excluUseAr·umdNm·dealYear·dealMonth 있음 |
| 매매(같은 키) | `000` · totalCount 311 — 이 키는 매매·전월세 모두 승인 |
| 잘못된 키 | `cmmMsgHeader` 30(등록되지 않은 서비스키) |
| 수집기 → 정규화 → `deal_facts`(실데이터) | 1회 호출(numOfRows 1000) 311행 적재 · 실패 0. 강남구 전체 284건(해제 25 · 토지임대부 2 제외) · 중위 23억 원 · 최저 2억 5,000만 원 · 최고 115억 원, 개포동 30평대 2건 · 중위 41억 원 — 원본 XML 독립 계산과 일치. 원본 파일에 키 없음 |

DEV 연결(2026-12-01, X13): Key Vault 비밀 `molit-api-key` → 앱 설정 Key Vault 참조(Resolved) → 시작 시 서울 25개 구 × 최근 3개월 수집(75회 · 6,708건 · 실패 0, 가상 픽스처 미사용) + 0건 질문은 역산 조회로 과거 달을 달마다 1회 수집(예: 시흥동 40평대 6개월 거슬러 2026-04 2건 · 중위 11억 1,000만 원 = 원본 독립 계산). 키는 사용자 환경변수 `DATA_GO_KR_API_KEY`(Windows 사용자 환경변수 포함)에서만 읽었고 출력은 앞 4자 + `****` 뿐이다. 실데이터 원본은 저장소에 남기지 않았다(검증 후 삭제). 재실행: `python proof/molit_live_check.py [--lawd 11680 --ym 202510]` — 키가 없으면 NOT RUN(exit 2).

### 결과 코드 처리 (정본 — 구현: `services/ingest/parser.py`, `collector.py`)

| 코드 | 의미 | 처리 |
|---|---|---|
| 00 · 000 | 정상 | 적재 |
| 03 | 데이터 없음 | **빈 목록**(오류 아님) |
| 01 · 02 · 04 · 05 | 일시 오류 | 재시도 **최대 2회**, 간격 1초 × 회차 |
| 23 | 초당 한도 | 일시 오류와 같이 재시도(결정 X2 — 기술문서 확인 전 기본값) |
| 20 · 22 · 30 · 31 · 32 | 키·일 한도·승인 문제 | **이번 동기화 전체 중단**, 이후 호출 0회 |
| 10 · 11 · 12 · 99 · 그 밖 | 요청 오류 | 재시도 금지, 해당 요청만 실패로 기록 |

- PPT 30장은 22(일 한도)도 백오프 재시도라고 적었지만, 일 한도를 재시도하면 한도만 더 소모합니다. 그래서 검증 보고서를 따라 **중단**합니다(결정 X1).
- HTTP 401·403이어도 본문의 사유 코드를 먼저 파싱합니다.

### 호출량·예산

- 일 재수집 = 시군구 × 최근 3개월 × 2종(매매·전월세) + 페이지 수. 전국 269 시군구면 약 1,614회, 서울 25구면 150회.
- 일일 예산 `OFFICIAL_DAILY_CALL_LIMIT` = **5,000회**(재시도 포함, 결정 X3). 예산을 넘으면 수집을 멈춥니다. 워커가 여럿이면 Redis 공유 카운터로 바꿉니다(운영 단계).

### 인증키 취급

- `serviceKey`는 환경변수 `DATA_GO_KR_API_KEY`(로컬) / Key Vault(Azure)에서만 읽습니다.
- `serviceKey`가 쿼리 인자라서 **요청 URL 전체를 로그·예외 메시지에 남기지 않습니다**. 로그에는 경로와 `LAWD_CD`·`DEAL_YMD`만, 키는 앞 4자 + `****`로만 표시합니다(시험으로 고정 — AC-7).

### 계보(batch_id, AC-10)

- 수집 1회(시군구 × 계약년월 × 종류)마다 `batch_id`를 만듭니다.
- 원본 응답은 `raw/<batch_id>/page-<n>.xml`로 보관합니다(RDE-01, 운영은 Blob 불변 1년).
- 정규화 행(`trades.batch_id`) → 집계(`deal_facts.batch_ids`) → 답변 인용(`citations[].batch_ids`)까지 같은 `batch_id`가 이어집니다.

## 2. 그 밖의 연계 (이후 슬라이스)

| ID | 대상 | 상태 | 비고 |
|---|---|---|---|
| RIF-D02 | 정책 원천 — 정책브리핑 보도자료(공공누리 제1유형) | 슬라이스 S4 | `04_data/source_assessment.md` · `services/common/sources.py` |
| — | 한국부동산원 R-ONE 통계 Open API | 결정 D8(인증키 승인 대기) — 실제 호출 검증은 §2.1 | 통계 카드 |
| — | 국가법령정보 Open API | 결정 D9(법령 미승인) | 크롤링 대신 API |
| RIF-D03 | 배포(OIDC 연합) | 슬라이스 S6 | |
| RIF-D04 | 알림 발송 | 슬라이스 S5 | |

### 2.1 한국부동산원 R-ONE 통계 Open API — 실제 호출 검증(2026-12-01, `proof/rone_live_check.py`)

참조 주소 `/r-one/portal/openapi/selectServicePage.do` 는 비브라우저 요청에 '페이지를 찾을 수 없음'을 돌려줘, 문서 대신 실제 엔드포인트로 확인했다.

| 항목 | 값(실제 응답) |
|---|---|
| 호스트·경로 | `https://www.reb.or.kr/r-one/openapi/` + `SttsApiTbl.do`(통계표 목록) · `SttsApiTblItm.do`(항목·분류, `STATBL_ID` 필수) · `SttsApiTblData.do`(데이터) |
| 공통 인자 | `KEY`(인증키) · `Type=json` · `pIndex` · `pSize` |
| 데이터 인자 | `STATBL_ID` · `DTACYCLE_CD`(MM 등) · `WRTTIME_IDTFR_ID`(시점 YYYYMM) 또는 `START_WRTTIME`~`END_WRTTIME` · `CLS_ID`(지역 분류, 예 500001 전국) |
| 응답 | JSON 이지만 `Content-Type: text/html` — 헤더를 믿지 말고 본문을 JSON 으로 해석. 성공 `{엔드포인트: [{head:[{list_total_count},{RESULT}]}, {row:[…]}]}`, 실패 `{RESULT:{CODE,MESSAGE}}` |
| 데이터 행 필드 | STATBL_ID · DTACYCLE_CD · WRTTIME_IDTFR_ID · WRTTIME_DESC · CLS_ID · CLS_NM · CLS_FULLNM(예 "부산>중구>영주동") · ITM_ID · ITM_NM · DTA_VAL · UI_NM · GRP_* |
| 결과 코드 | `INFO-000` 정상 · `INFO-200` 데이터 없음(빈 결과 — 접근 실패와 구분) · `ERROR-300` 필수 값 누락 · `ERROR-290` 인증키 유효하지 않음 |
| 키 없는 호출 | **샘플 모드**: 요청당 5행, `pIndex` 무시(통계표 목록은 항상 같은 5개 — 지가지수). 그래서 아파트 매매가격지수는 키 없이 찾을 수도 조회할 수도 없다 → D8(인증키) 필요 |
| 검증 결과(키 없음) | 통계표 770개 · 항목 조회 · 전국 2025년 9월 지가지수 1건 · 9개월 기간 조회 · 오류 코드 3종 = PASS 8 · 아파트 매매가격지수 NOT RUN |
| 검증 결과(인증키, 2026-12-01) | 샘플 제한 해제(요청당 100행·기간 9개월 전부) · 9개 판정 전부 PASS |
| 아파트 매매가격지수 | `A_2024_00045` "(월) 매매가격지수_아파트"(DTACYCLE_CD MM, 2003~). 분류 237개 — 전국 500001 · 서울 500008 · 강남구 530038(`서울>강남지역>동남권>강남구`). 분류 ID 는 `SttsApiTblItm` 의 ITM_ID 를 데이터 조회의 `CLS_ID` 로 쓴다 |
| 실제 값(강남구) | 2026년 6월 100(기준) · 7월 100.57 · 8월 100.15 · 9월 98.5 · 10월 96.73. 최신 시점 2026년 10월(조회일 2026-12-01, 약 1개월 지연) |
| 메타데이터 주의 | 통계표 목록의 `DATA_END_YY` 는 2024 인데 실제 데이터는 2026-10 까지 있다 → 최신 시점은 데이터 조회로 판단 |
| 키 취급 | `RONE_API_KEY`(로컬 환경변수·Windows 사용자 환경변수) / DEV 는 Key Vault 비밀 `rone-api-key` → 앱 설정 Key Vault 참조(2026-12-01 연결, Resolved). 요청 인자 `KEY` 가 URL 에 실리므로 URL 을 로그에 남기지 않는다(앞 4자 + ****) |
| DEV 실데이터(2026-12-01) | App Service(VNet 통합 route all)에서 R-ONE 외부 호출 성공 — 시작 시 전국·서울·서울 25개 구 최근 13개월 297행 · 28회 · 실패 0. 운영 화면 강남구 96.73 · 서울 103.64 = API 원값 |
| RAG 반영 원칙 | 지수 값도 숫자이므로 ADR-104 에 따라 문서 카드에서 뽑지 않고 정형 저장소(`stat_facts`)에 넣은 뒤 SQL 값만 답에 쓴다 — `01_feature/stats_feature_spec.md` · `04_data/stat_facts_contract.md`(결정 X12) |
| 구현·실데이터 검증(2026-12-01) | 수집기 `services/ingest/rone.py` · 저장소 `services/facts/stats.py` · 지역 매핑 `services/common/regions.py` · 도구 `stat_facts`. 실제 분류 237개 매핑: 전국 1 · 시도 16 · 시군구 194 · 권역 26 · **격리 0**(서울 25개 구 100%). 전국·서울·서울 25개 구 2025-01~ 적재 594행 · 28회 호출 · 실패 0. `stat_facts` 강남구 2026-10 = 96.7311580876464 = API 원값. 대화 답 "…2026년 10월 96.73으로 전월(98.50)보다 1.79% 내렸습니다(기준 2026년 6월=100)" — 숫자 검증 통과. 원본 파일에 키 없음 |

## 3. 오류 분류와 복구 (PPT 57장)

| 유형 | 예 | 복구 |
|---|---|---|
| 일시적 | 01·02·04·05·23, 타임아웃, 네트워크 오류 | 재시도 ≤ 2회(간격 1초 × 회차) |
| 영구적 | 20·22·30·31·32, 권한 거부 | 재시도 금지 → 동기화 중단, 사람에게 알림 |
| 요청 오류 | 10·11·12·99 | 재시도 금지 → 해당 요청 실패 기록 |
| 침묵 실패 | 빈 결과를 성공으로 처리 | 03(데이터 없음)과 접근 실패를 구분해 기록 |
