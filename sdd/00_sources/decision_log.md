# 결정 로그 — RFC 결정 요청·정본 불일치

| 문서 ID | 주차·단계 | 작성일 | 입력(근거) | 상태 |
|---|---|---|---|---|
| RFC-DEC-01 | P1-S2 · 결정 로그 | 2026-11-30 | PPT 3·27·33·40장, `rfq/부동산_하이브리드RAG_검토.md`(D1~D8), `rfq/실거래가_API_수집_검증보고서.md`, `analysis.md` §4, `01_planning/04_data/source_assessment.md` | 초안 |

> 결정은 사람이 합니다. 열린(open) 결정은 **되돌리기 쉬운 기본값**으로 구현을 계속하고, 결정이 나면 설정·레지스트리만 바꿉니다. 기본값은 코드에서 `services/common/sources.py`(출처)와 설정 기본값으로 강제됩니다.

## 결정 요청

| ID | 질문 | 선택지 | PPT 권장안 | 결정 전 기본값 | 가역성 | 막히는 작업(T) | 상태 |
|---|---|---|---|---|---|---|---|
| D1 | RAG에 어떤 데이터를 넣나 | 공공 데이터만 / 크롤링 포함 | 저장·가공·AI 입력이 허용된 공공 데이터만 | — | — | — | **decided** 2026-11-22 |
| D2 | 네이버 검색 결과를 LLM 밖 링크 영역으로 보여 줄까 | 채택 / 미채택 | 원하면 링크 영역만(RAG 제외) | 미채택(링크 영역도 끔) | 높음 | 없음 | open |
| D3 | 매물·호가 데이터 서면 제휴를 추진할까 | 추진 / 보류 | 꼭 필요할 때만 서면 제휴 | 매물 데이터 사용 안 함 | 높음 | 없음 | open |
| D4 | 실거래가 실키 수집 | 진행 / 보류 | 1단계 과제 | 저장된 XML 픽스처로 개발. 현황(2026-12-01): 사용자 키로 매매·전월세 모두 `000` 실데이터 수신, 수집기→`deal_facts` 실데이터 대조 일치(`07_integration` §1) — 이전 `04 HTTP_ERROR` 해소 | 높음 | T2 운영 수집 | **부분 해결**(키 승인·수신 확인. 운영 키 보관 Key Vault·수집 범위 D6 은 남음) |
| D5 | 임베딩 모델·벡터 저장소·사용자 질의 외부 전송 | 자체 호스팅 다국어(BGE-M3 계열) / 외부 관리형 | 자체 호스팅 임베딩 + Azure AI Search | 로컬 결정적 해시 임베딩(외부 전송 0) | 높음(색인 이름에 모델 버전 기록, 카드 원문 보관) | T5 운영 품질, T6 리랭커 | open |
| D6 | 수집 범위(지역·첫 적재 기간·주택 유형) | — | — | 서울 25구 · 아파트 · 매매·전월세 · 최근 3개월 | 높음 | T2 운영 수집 | open |
| D7 | 네이버 수집 경로 삭제 | — | — | — | — | — | **done** |
| D8 | R-ONE 통계 인증키 | — | 키 없는 호출은 샘플 모드(요청당 5행·고정 5개 통계표). 2026-12-01 사용자 키로 아파트 매매가격지수 `A_2024_00045` 실조회 확인(강남구 2026-10 = 96.73) | 통계 카드 없이 진행 | 높음 | 통계 카드 | **부분 해결**(키 확보·실호출 확인. stat_facts 구현(X12). DEV Key Vault 연결·실데이터 동작(2026-12-01). 남은 것: 약관 원문 확인(그 전까지 DEV 만) · STG·PROD 키) |
| D9 | 벡터 출처 확장(보도자료·법령·사내 FAQ) | 항목별 승인 | 이용 조건 원문 확인 후 순차 적재 | 정책브리핑 보도자료 **공공누리 제1유형만 승인**(사용자 요청 2026-11-30, `source_assessment.md`). 법령·FAQ는 미적재 | 중간 | T4 서술 카드(법령·FAQ) | 부분 decided |

## 정본 불일치(PPT ↔ 실검증 자료)

| ID | 항목 | PPT | 실검증 자료 | 결정 전 기본값 | 상태 |
|---|---|---|---|---|---|
| X1 | 실거래가 오류 22(일 한도) | 지수 백오프 후 재시도(30장) | 동기화 중단(MOLIT-1) | 중단(검증 보고서 채택) | 기본값 적용 |
| X2 | 실거래가 오류 23(초당 한도) | 지수 백오프 후 재시도(30장) | MOLIT-1 오류표에 별도 처리 없음 | 일시 오류로 재시도 ≤ 2회 | open(기술문서 확인 필요) |
| X3 | 일일 호출 한도 | 개발계정 10,000건(30장) | 활용신청 기준 5,000건 | 5,000건(낮은 값) | 기본값 적용 |
| X4 | BM25 b | 0.4(32장) | 참조 구현 0.75 | 0.4, 평가셋으로 비교 후 확정 | open(평가 후) |
| X5 | 기초 자료(서울·경기 공개 CSV 398만 건, SEED-1) | 언급 없음 | API 1순위·기초 자료 2순위로 적재 | 사용 안 함(라이선스 원문 확인 전) | open |
| X6 | AC-33 근거 요구 범위 | — (PPT 65장: done 에 citations ≥ 1) | 되묻기·안내 답은 근거가 없음(SC-12 캡처에서 발견) | 숫자(금액·건수)가 있는 답만 근거 ≥ 1 | **decided** 2026-11-30(사용자 승인, AC-33 개정) |
| X7 | App Service 공용 접근 범위 | 공용 접근 0(14장) · RTB-1 사용자 ↔ API = HTTPS · Entra | what-if 에서 운영·staging·SCM 모두 인터넷 공개로 확인 | 운영 슬롯만 공개(사용자 진입점), SCM 거부, staging 은 기본 거부 + 릴리스 스모크 동안만 러너 IP /32 임시 허용(항상 제거). 기각: staging 사설 엔드포인트 + VNet 러너(비용·운영 부담), Front Door WAF(PPT 범위 밖·고정비) | **decided** 2026-12-01(사용자 승인) |
| X8 | D-ACR 이미지 푸시·풀 경로 | PE 5개(KV·OpenAI·Search·Redis·Blob) · 공용 접근 0 · RX-03 GitHub Actions → RI-02 ACR | ACR 공용 접근 Disabled + PE 없음 → 풀·푸시 경로 없음(Bicep 검토에서 발견) | ACR PE + privatelink.azurecr.io 로 풀, VNet 자체 호스팅 러너 VM(snet-runner, 공인 IP 없음, NAT 아웃바운드)에서 docker build·push. 빌드 잡만 자체 호스팅, PR 게이트·배포는 호스티드. PPT 대비 PE 6 · DNS 7 · 서브넷 5. 기각: 방화벽 + 러너 IP 임시 허용(ACR 공용 접근 설정이 Enabled 가 됨), ACR Tasks 신뢰 서비스 우회(지원 조건 미확인) | **decided** 2026-12-01(사용자 승인) |
| X9 | CI 배포 주체(OIDC) | RTB-6 OIDC 연합 · 키 없음 · 환경 보호 | 기본 what-if 는 실제 배포와 같은 권한 필요(Learn), CLI 2.76+ `ProviderNoRbac` 는 읽기 권한만 확인 | 환경별 사용자 할당 관리 ID + environment 단위 연합 자격 증명 1개, CI 는 앱 릴리스만(what-if 전용 사용자 지정 역할 · AcrPush · Website Contributor · Monitoring Reader, 리소스 단위). 인프라 배포는 사람. 배포 주체 템플릿은 사람이 main 뒤 배포. 기각: Entra 앱 등록 1개(Entra 권한 필요·환경 간 권한 집중), 인프라 배포까지 CI(Contributor + 역할 할당 권한) | **decided** 2026-12-01(사용자 승인) |
| X10 | 세션 저장소 Redis | RI-09 Azure Cache for Redis Standard + PE | 2026-12-01 DEV 배포에서 "Azure Cache for Redis is retiring, create Azure Managed Redis instance instead"(BadRequest) — 이 구독은 신규 생성 불가 | Bicep `enableRedis`(기본 true), dev 는 false. 앱은 아직 Redis 미사용(메모리 세션). Azure Managed Redis(redisEnterprise · 사설 DNS · Entra 접근 정책) 전환 설계는 열린 결정 | **open**(데모용 dev 끔은 2026-12-01 사용자 승인) |
| X11 | 정형 저장소 PostgreSQL 리전 | RI-08 PostgreSQL 16 Flexible(B2s) · koreacentral | B2s·B1ms 모두 `SkuNotAvailable`. 리전 capability·할당량(BS 계열 1/8)은 정상 → 구독·리전 용량 제한 추정 | Bicep `enablePostgres`(기본 true), dev 는 false. 앱은 아직 PostgreSQL 미사용(컨테이너 안 sqlite 가상 데이터). Azure 지원 리전 접근 요청 또는 다른 리전·SKU 는 열린 결정 | **open**(데모용 dev 끔은 2026-12-01 사용자 승인) |
| X12 | R-ONE 지수의 답변 경로(stat_facts) | PPT 25장 R-ONE 통계 요약 · ADR-104 숫자 경로 분리 | 2026-12-01 키로 `A_2024_00045` 실조회(강남구 2026-10 = 96.73) | 지수도 숫자라 정형 표 `stat_facts` + 도구 `stat_facts` 로만 답한다(문서 카드는 설명용). 기본안: 첫 통계표 매매가격지수_아파트 · 전국·서울·서울 25개 구 · 일 1,000회 · 출처 "한국부동산원 R-ONE" · 약관 확인 전 DEV 만 — `01_feature/stats_feature_spec.md`(AC-54~63) · `04_data/stat_facts_contract.md` | **decided** 2026-12-01(사용자 승인 — 기본안대로 구현, 실데이터 검증 완료) |

## 열린 결정이 막는 일

- D4·D6: **운영 수집**만 막습니다. 개발은 픽스처로 계속합니다.
- D5: 운영 검색 품질(의미 검색·리랭커)을 막습니다. 기능 개발은 해시 임베딩으로 계속합니다.
- D8: R-ONE 통계 카드만 막습니다.
- X2·X4: 수집 재시도 세부값과 BM25 튜닝 값만 막습니다.
