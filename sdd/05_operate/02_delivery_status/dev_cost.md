# DEV 데모 배포 비용(rfc-dev-rg · koreacentral)

| 문서 ID | 주차·단계 | 작성일 | 입력(근거) | 상태 |
|---|---|---|---|---|
| RFC-COST-DEV | P7 · 배포 후 사후 비용 | 2026-12-01 | `az resource list -g rfc-dev-rg`(44개) · Azure 소매 가격 API(`prices.azure.com`, koreacentral, USD·KRW, 2026-12-01 조회) · Cost Management 쿼리 | 현재 상태 |

> current-state 문서다. 소매가(할인·약정·크레딧 미반영) 기준 **추정**이며, 실제 청구는 Cost Management 가 정본이다. 월 = 730 시간 · 30.42 일. KRW 는 같은 API 의 `currencyCode='KRW'` 값(P1v3 기준 1 USD ≈ 1,342.4 원).

## 1. 결론

| 구분 | 월(USD) | 월(KRW) | 시간당 |
|---|---|---|---|
| 지금 배포(고정비) | **296.55** | **398,092** | 0.406 USD · 545 원 |
| + 사용량(로그 0.1 GB/일, 유휴 데모) | +1.30 | +1,746 | — |
| + 사용량(로그 1 GB/일, 상시 트래픽 가정) | +87.78 | +117,837 | — |
| 미배포분까지 모두 켰을 때(고정비) | 641.20 | 860,745 | 0.878 USD · 1,179 원 |

- 예산 파라미터 `monthlyBudgetAmount = 500`(임시): 지금 배포는 유휴 기준 약 59%로 80% 경보(400) 아래다. 로그가 1 GB/일이면 약 77%로 경보 직전이고, 미배포분(PostgreSQL·Redis·러너·APIM)을 모두 켜면 약 128%로 예산을 넘는다.
- 켜 둔 채 한 달이면 유휴 데모라도 약 **298 USD(약 40만 원)** 가 든다. 비용의 45%가 App Service 플랜, 25%가 AI Search 다.

## 2. 지금 배포된 리소스 — 고정비(시간·일 단위 과금)

| 리소스 | 수량 | 단가(USD) | 월 USD | 월 KRW |
|---|---|---|---|---|
| App Service Plan P1v3 Linux(운영 슬롯 + staging 슬롯이 같은 플랜 공유) | 1 | 0.181 /시간 | 132.13 | 177,371 |
| AI Search Basic(1 SU) | 1 | 0.101 /시간 | 73.73 | 98,975 |
| ACR Premium(저장 500 GB 포함 — 이미지 1개는 추가 과금 없음) | 1 | 1.6666 /일 | 50.69 | 68,049 |
| Private Endpoint(kv · oai · srch · blob · acr) | 5 | 0.01 /시간 | 36.50 | 48,998 |
| Private DNS 영역 | 7 | 0.50 /영역·월(25개까지) | 3.50 | 4,698 |
| **합계** | | | **296.55** | **398,092** |

과금 없음(0): VNet · NSG 5 · NIC 5 · DNS VNet 링크 7 · 사용자 할당 관리 ID · Azure OpenAI 계정 S0(모델 배포 없음 → 토큰 비용 0) · Container Apps 관리 환경(Consumption, 앱 없음) · 예산 · 스마트 감지 경보 규칙 · 액션 그룹(알림 발송 건별 과금은 소량). Web App 과 staging 슬롯 자체는 플랜에 포함된다.

## 3. 사용량 비용(가정 명시)

| 항목 | 단가(USD) | 가정 A(유휴 데모) | 가정 B(상시 트래픽) |
|---|---|---|---|
| Log Analytics 수집 | 월 5 GB 무료, 초과 3.11 /GB | 0.1 GB/일 → 3.0 GB(무료 안) | 1 GB/일 → 30.4 GB, 과금 25.4 GB |
| Log Analytics 보존(90일 중 31일 초과분) | 0.14 /GB·월 | 약 5.9 GB | 약 59 GB |
| Blob Hot ZRS | 0.025 /GB·월 | 1 GB | 1 GB |
| Private Endpoint 데이터 | 0.01 /GB | 2 GB | 2 GB |
| Private DNS 쿼리 | 0.40 /100만 | 100만 | 100만 |
| Key Vault 작업 | 0.03 /1만 | 1만 | 1만 |
| **월 합계** | | **1.30 USD · 1,746 원** | **87.78 USD · 117,837 원** |

로그 수집량이 사용량 비용의 거의 전부다. 수집량은 배포 후 Log Analytics `Usage` 테이블로 확인해 가정을 바꾼다. 보존 비용은 App Insights 테이블(90일 포함)과 기타 테이블(31일 포함)을 구분하지 않은 상한 추정이다.

## 4. 참고 — 배포하지 않은 것을 모두 켰을 때(추가 고정비)

| 리소스 | 근거 | 단가(USD) | 월 USD | 월 KRW |
|---|---|---|---|---|
| PostgreSQL Flexible B2s 컴퓨트 | X11(SkuNotAvailable) | 0.104 /시간 | 75.92 | 101,915 |
| PostgreSQL 스토리지 32 GB | X11 | 0.131 /GB·월 | 4.19 | 5,627 |
| Redis Standard C1(현행 SKU 단가 — 신규 생성은 막힘, Managed Redis 단가는 별도) | X10 | 0.178 /시간 | 129.94 | 174,431 |
| Redis Private Endpoint | X10 | 0.01 /시간 | 7.30 | 9,800 |
| 러너 VM B2s | X8 | 0.052 /시간 | 37.96 | 50,958 |
| 러너 OS 디스크 E6(StandardSSD 64 GB) | X8 | 4.80 /월 | 4.80 | 6,444 |
| NAT Gateway(러너 전용) | X8 | 0.045 /시간 | 32.85 | 44,098 |
| NAT 고정 공인 IP | X8 | 0.005 /시간 | 3.65 | 4,900 |
| APIM Developer | RI-03 | 0.0658 /시간 | 48.03 | 64,481 |
| **추가 합계** | | | **344.65** | **462,653** |
| **지금 + 추가 = 전체** | | | **641.20** | **860,745** |

## 5. 실제 청구액(Cost Management)

| 조회 시각(UTC) | 기간 | 결과 |
|---|---|---|
| 2026-12-01 09:01 | 2026-11-30 ~ 2026-12-01, 리소스 그룹 `rfc-dev-rg`, ActualCost · PreTaxCost · ResourceType 별 | **0행** — 배포가 같은 날 02:51~05:11 UTC 라 반영 지연(보통 8~24 시간) 안이다. 첫 시도는 429(요청 과다) → 재시도에서 0행 |

반영 전 추정 누적(09:05 UTC 기준, 리소스 생성 시각 × 단가): AI Search 6.2 시간 0.63 + PE 4개 약 6.1 시간 0.24 + ACR PE 0.04 + DNS 0.03 + 플랜 4.0 시간 0.72 + ACR 4.0 시간 0.27 ≈ **1.93 USD(약 2,600 원)**. 실패한 1·2차 배포에서 만들어지다 만 PostgreSQL·Redis 는 남아 있지 않다(조회 0건).

다음 확인: 2026-12-02 이후 같은 쿼리를 다시 실행해 이 표를 실측으로 바꾼다.

```text
az rest --method post --url "https://management.azure.com/subscriptions/$SUB/resourceGroups/rfc-dev-rg/providers/Microsoft.CostManagement/query?api-version=2023-11-01" --body @cost-query.json
```

## 6. 데모를 끌 때의 선택지(실행하지 않음 — 사람 결정)

| 방법 | 줄어드는 비용 | 남는 비용 | 비고 |
|---|---|---|---|
| Web App 중지(`az webapp stop`) | 없음 | 전부 | 과금은 플랜 단위다. 앱을 멈춰도 P1v3 플랜 비용은 그대로 나간다 |
| 플랜 스케일 다운(P1v3 → B1 등) | 플랜 차액 | 나머지 | 배포 슬롯은 Standard 이상에서만 된다 — B 계열로 내리면 staging 슬롯을 먼저 지워야 하고 X7 스왑 흐름이 깨진다 |
| AI Search 삭제 | 73.73 USD | 나머지 | 앱이 아직 Search 를 쓰지 않는다(로컬 하이브리드 검색). 다시 만들면 인덱스가 없다 |
| 리소스 그룹 전체 삭제 | 전부 | 0 | 되돌릴 수 없다(Key Vault 는 퍼지 보호로 이름이 묶임). IaC 로 다시 배포 가능 — what-if Delete 는 A6 승인 대상 |
| 그대로 둠 | 0 | 월 약 298 USD | 예산 경보(50·80·100%)는 RG Owner 역할에게 간다(이메일 파라미터 비어 있음) |

## 7. 남은 확인

- 소매가 기준이라 실제 계약(Azure in Open 크레딧·할인)과 다를 수 있다 — 5절 실측으로 바꾼다.
- Azure Managed Redis(X10)·다른 리전 PostgreSQL(X11)을 고르면 4절 단가가 바뀐다.
- 로그 수집량 가정은 배포 후 실측(`Usage` 테이블)으로 교체한다.
