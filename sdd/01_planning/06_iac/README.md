# 01_planning/06_iac — RFC Azure 배치 IaC 명세

| 문서 ID | 주차·단계 | 작성일 | 입력(근거) | 상태 |
|---|---|---|---|---|
| RFC-IAC-01 | P7-S1 · IaC 명세(슬라이스 S6) | 2026-11-30 | PPT 8·14·21장 · ADR-101~105 | 초안 |

> 실제 코드는 `infra/`(Bicep, 리소스 그룹 범위)입니다. 원칙: VNet 서브넷 4개 · Private Endpoint 5개 · 공용 접근 0개 · 앱은 관리 ID(uami)로 키 없이 접근(PPT 8·14장). 결정 X8(D-ACR)로 PPT 에 더해 ACR PE 1개(→ PE 6 · 사설 DNS 7) · 러너 서브넷 · 자체 호스팅 러너 VM · NAT Gateway 를 둔다.
> build · lint 와 what-if(사용자 승인, 2026-11-30)까지 끝났습니다. 실제 provision 은 아직 실행하지 않았습니다(사용자 승인 대상). 결과는 §8.

## 1. 파일 구성

| 파일 | 내용 |
|---|---|
| `infra/main.bicep` | 리소스 그룹 범위 진입점. 파라미터 · 이름 규칙 · 태그 · 모듈 연결 · 출력(이름·엔드포인트만) |
| `infra/main.dev.bicepparam` | dev 환경 파라미터. 실제 비밀·이메일 없음(이메일은 비워 둠) |
| `infra/modules/network.bicep` | VNet · 서브넷 5(PPT 4 + snet-runner) · NSG 5 · 사설 DNS 영역 7 + VNet 링크 · 러너 전용 NAT Gateway + 고정 공인 IP |
| `infra/modules/private-endpoint.bicep` | PE 1개 + privateDnsZoneGroups (6개 PE 공용) |
| `infra/modules/identity.bicep` | 사용자 할당 관리 ID uami |
| `infra/modules/security.bicep` | Key Vault + PE + 역할 + 감사 진단 |
| `infra/modules/data.bicep` | PostgreSQL 16 · Redis · Storage(raw · evidence) + PE + 역할 |
| `infra/modules/ai.bicep` | Azure OpenAI 계정 · AI Search + PE + 역할 |
| `infra/modules/app.bicep` | ACR(+ PE) · App Service Plan · Web App(chat-api) + staging 슬롯 · Container Apps 환경 |
| `infra/modules/runner.bicep` | GitHub Actions 자체 호스팅 러너 VM(Ubuntu 24.04, 공인 IP 없음, Trusted Launch, 비밀번호 끔) — 결정 X8 |
| `infra/bootstrap/deploy-identity.bicep` | GitHub OIDC 배포 주체 — 환경별 관리 ID · 연합 자격 증명(environment 단위) · 최소 역할 4개(결정 X9). main 배포 뒤 사람이 환경마다 1회 |
| `infra/runner/cloud-init.yaml` · `register-runner.sh` | 첫 부팅(Docker · Azure CLI · runner 계정) · 러너 등록(해시 확인, 토큰은 Run Command 보호 파라미터) |
| `infra/modules/gateway.bicep` | APIM AI 게이트웨이(조건부 `enableApim`) |
| `infra/modules/monitoring.bicep` | Log Analytics · App Insights(워크스페이스 기반) + 역할 |
| `infra/modules/budget.bicep` | 리소스 그룹 예산(월, 50·80·100% 알림) |

이름 규칙: `${prefix}-${env}-<약어>`, 전역 고유가 필요한 리소스만 `-${uniqueString(resourceGroup().id)}` 접미사(Storage · ACR 은 하이픈 없이 소문자). 모든 리소스 태그: `team` · `week` · `owner`(파라미터) + `app='rfc'`. 위치는 파라미터(기본 `resourceGroup().location`).

## 2. 리소스 목록

| RI-ID | 리소스 | 모듈 | 공용 접근 | 인증 |
|---|---|---|---|---|
| RI-01 | App Service(Linux P1v3) · Web App chat-api + staging 슬롯 | app | 인바운드 진입점(RTB-1, HTTPS 전용) · 아웃바운드는 VNet 통합 route all | Entra(Easy Auth 는 앱 등록 후) · FTP/SCM 기본 인증 끔 · uami |
| RI-02 | ACR(Premium) | app | `Disabled` 고정 + PE(결정 X8) | 관리자 계정 끔 · AcrPull(uami) · AcrPush(CI 배포 관리 ID — `infra/bootstrap`, X9) |
| RI-03 | APIM AI 게이트웨이(Developer, 조건부) | gateway | 외부 모드(생성 시 차단 불가) — 내부 모드 결정 대기 | uami(→ OpenAI) |
| RI-04 | Azure OpenAI 계정(kind OpenAI, S0) | ai | `Disabled` + PE | 로컬 인증 끔 · Entra 만 |
| RI-07 | AI Search(basic) | ai | `disabled` + PE | 로컬 인증 끔 · Entra 만 |
| RI-08 | PostgreSQL Flexible Server 16 | data | `Disabled`(snet-pg 위임 + 사설 DNS) | Entra 만(passwordAuth Disabled) · 관리자 비밀번호 없음 |
| RI-09 | Redis(Standard C1) | data | `Disabled` + PE | Entra(`aad-enabled`) · 액세스 키 인증 끔 · TLS 1.2 |
| RI-10 | Storage(StorageV2, Blob: raw · evidence) | data | `Disabled` + PE(blob) | 공유 키 끔 · 익명 공개 끔 · TLS 1.2 · OAuth 기본 |
| RI-11 | Key Vault(standard) | security | `Disabled` + PE | RBAC 권한 모델 · 퍼지 보호 |
| RI-12 | App Insights + Log Analytics | monitoring | 공용 수집 유지(AMPLS 결정 대기) | App Insights 로컬 인증 끔(Entra 수집) |
| RI-13 | VNet 10.40.0.0/16 · NSG 5 · 사설 DNS 7 · 러너 NAT Gateway | network | NAT 고정 IP 는 러너 아웃바운드 전용 | — |
| (X8) | 자체 호스팅 러너 VM(Standard_B2s) | runner | 공인 IP 없음 · 인바운드 인터넷 거부 · 아웃바운드 NAT | SSH 공개 키만(개인 키 미보관) · 관리 = Run Command · Azure 권한 없음(워크플로 OIDC 주체만) |
| RI-14 | Container Apps 관리 환경(워크로드 프로필, internal) | app | 내부 전용(`internal: true`) | 로그는 azure-monitor + 진단 설정(공유 키 없음) |
| RI-15 | 사용자 할당 관리 ID uami | identity | — | 역할 할당 6개(§4) |
| RI-16 | 예산(Microsoft.Consumption/budgets) | budget | — | 알림: 이메일 파라미터 + RG Owner 역할 |

빌드 기준 리소스 수: `main.json` 최상위 `resources` 10개(모듈 배포, X8 로 runner 모듈 추가). 리소스별 생성 수는 what-if 정본(§8: Create 62 · APIM 제외)을 따른다.

## 3. 서브넷 · Private Endpoint · 사설 DNS

| 서브넷 | 주소 | 위임 | 용도 |
|---|---|---|---|
| snet-app | 10.40.1.0/24 | Microsoft.Web/serverFarms | RI-01 VNet 통합(`vnetRouteAllEnabled`, 이미지 풀도 VNet 경유) |
| snet-aca | 10.40.4.0/23 | Microsoft.App/environments | RI-14 워크로드 프로필 환경(internal) |
| snet-pg | 10.40.6.0/24 | Microsoft.DBforPostgreSQL/flexibleServers | RI-08 VNet 주입 |
| snet-pe | 10.40.8.0/24 | 없음 | PE 6개 전용(네트워크 정책 켬) |
| snet-runner | 10.40.10.0/27 | 없음 | 자체 호스팅 러너 VM(결정 X8) · NAT Gateway 연결 |

| PE | 대상 | groupId | 사설 DNS 영역 |
|---|---|---|---|
| `<kv>-pe` | RI-11 Key Vault | vault | privatelink.vaultcore.azure.net |
| `<oai>-pe` | RI-04 Azure OpenAI | account | privatelink.openai.azure.com |
| `<srch>-pe` | RI-07 AI Search | searchService | privatelink.search.windows.net |
| `<redis>-pe` | RI-09 Redis | redisCache | privatelink.redis.cache.windows.net |
| `<st>-blob-pe` | RI-10 Storage Blob | blob | privatelink.blob.core.windows.net(`environment().suffixes.storage`) |
| `<acr>-pe` | RI-02 ACR(결정 X8) | registry | privatelink.azurecr.io(레지스트리 · 지역 데이터 엔드포인트 레코드) |
| (PE 아님) | RI-08 PostgreSQL | 서브넷 위임 | privatelink.postgres.database.azure.com |

6개 영역 모두 VNet 링크(자동 등록 끔). 각 PE 는 `privateDnsZoneGroups` 로 A 레코드를 자동 등록합니다.
검증 항목: VNet 주입 PostgreSQL 의 사설 DNS 영역은 이름이 `.postgres.database.azure.com` 으로 끝나야 합니다. PPT 정본 이름(privatelink.…)을 그대로 쓰며, what-if 사전 검증은 통과했습니다(실제 서버 생성 시 최종 확인).

## 4. 역할 할당(최소 권한, 리소스 범위, 주체 = uami)

| # | 역할(내장) | 역할 정의 ID | 범위 | 이유 |
|---|---|---|---|---|
| 1 | AcrPull | 7f951dda-4ed3-4680-a7ca-43fe172d538d | RI-02 ACR | App Service · ACA 이미지 풀 |
| 2 | Key Vault Secrets User | 4633458b-17de-408a-b874-0445c86b69e6 | RI-11 Key Vault | 외부 API 키 읽기 |
| 3 | Cognitive Services OpenAI User | 5e0bd9bd-7b93-4f28-af87-19fc36ad61bd | RI-04 OpenAI | 모델 호출(앱 · APIM) |
| 4 | Search Index Data Reader | 1407120a-92aa-4202-b7e9-c0e197c71c8f | RI-07 Search | 정책 RAG 검색(읽기) |
| 5 | Storage Blob Data Reader | 2a2b9908-6ea1-4ae2-8e65-a410df84e7d1 | RI-10 Storage | 근거 파일 읽기 |
| 6 | Monitoring Metrics Publisher | 3913510d-42f4-4e42-8a64-420c390055eb | RI-12 App Insights | 로컬 인증 끈 App Insights 에 Entra 로 수집(PPT "RBAC 6개 역할") |
| (데이터 평면) | Redis 접근 정책 Data Contributor | — | RI-09 Redis | 세션 읽기·쓰기(Azure RBAC 아님) |
| (DB 내부) | `rfc_reader`(SELECT 만) | — | RI-08 PostgreSQL | 배포 후 Entra 관리자가 마이그레이션으로 생성(사람 승인, IaC 밖) |

### 4.1 CI 배포 주체(GitHub OIDC, 결정 X9) — `infra/bootstrap/deploy-identity.bicep`

| 항목 | 값 |
|---|---|
| 주체 | 환경별 사용자 할당 관리 ID `rfc-<env>-id-github-deploy`(dev·stg·prod 각 1개, 각 리소스 그룹 안). 앱 등록·클라이언트 시크릿·인증서 없음 |
| 연합 자격 증명 | issuer `https://token.actions.githubusercontent.com` · subject `repo:<owner>/<repo>:environment:<env>` 하나뿐 · audience `api://AzureADTokenExchange`. 브랜치·PR·태그 subject 는 받지 않는다 → PR 게이트(Environment 없음)는 Azure 토큰을 못 받는다 |
| GitHub 쪽 | Environment(dev·stg·prod)별 Variables `AZURE_CLIENT_ID`(출력 clientId) · `AZURE_TENANT_ID` · `AZURE_SUBSCRIPTION_ID` 등. prod 는 보호 규칙(승인자 · main 브랜치만) — A4 |
| CI 범위 | 앱 릴리스만: what-if · 이미지 푸시 · 슬롯 배포·스왑 · 관찰. 인프라 배포는 사람이 자기 계정으로(승인 후) |

| # | 역할 | 역할 정의 ID | 범위 | 쓰는 단계 |
|---|---|---|---|---|
| C1 | RFC What-If Reader(사용자 지정: `*/read` + `Microsoft.Resources/deployments/*`, 할당 범위 = 이 RG) | 템플릿이 생성 | 리소스 그룹 | RG-08 what-if(`--validation-level ProviderNoRbac`) · ACR 이름 조회 |
| C2 | AcrPush | 8311e382-0749-4cb8-b61a-304f252e45ec | RI-02 ACR | 이미지 푸시(VNet 러너) |
| C3 | Website Contributor | de139f84-1756-47ae-9be6-808fbbbabcd7 | RI-01 Web App(슬롯 포함) | staging 이미지 교체·재시작 · 접근 제한 임시 허용·제거 · 슬롯 스왑 |
| C4 | Monitoring Reader | 43d0d8ad-25c7-4714-9337-8ba259a9fe05 | RI-12 App Insights | 스왑 후 5분 실패율 조회(RG-10) |

주지 않는 것: Owner · Contributor · User Access Administrator · RBAC Administrator(역할 할당 권한) — 시험 `tests/test_infra.py` 가 판정한다. 기본 what-if 는 실제 배포와 같은 권한(모든 리소스 write)을 요구하므로(Microsoft Learn "Bicep deployment what-if", Required permissions), CI 는 읽기 권한만 확인하는 `ProviderNoRbac` 로 돌린다. 이 수준에서 C1 만으로 what-if 가 되는지는 첫 CI 실행에서 확인한다(로컬에서는 같은 옵션으로 결과가 기본 검증과 같음을 확인했다 — §8).
`Microsoft.Resources/deployments/*` 에는 배포 생성도 들어 있지만, ARM 이 리소스마다 호출자 권한을 다시 확인하므로 C1 로는 리소스를 만들거나 바꿀 수 없다.

키 · 연결 문자열 · 비밀번호는 출력(outputs)과 파라미터 기본값 어디에도 없습니다. 앱 설정에는 엔드포인트 · uami 클라이언트 ID · App Insights 연결 문자열(Entra 수집 전용, 로컬 인증 꺼짐)만 들어갑니다.
쓰기 권한(색인 쓰기 · Blob 쓰기 · PG 적재)은 ingest 잡 설계 시 별도 ID 로 결정합니다.

## 5. 신뢰 경계(RTB-1~6) 대응 — PPT 21장

| 경계 | PPT 통제 | IaC 반영 | IaC 밖(다른 계층) |
|---|---|---|---|
| RTB-1 사용자 ↔ API | Entra 인증 · 세션 소유 · 레이트 · 입력 가드 | Web App `httpsOnly` · TLS 1.2 · FTPS 끔 · 기본 게시 인증 끔 · 접근 제한(X7): 운영 슬롯 공개·SCM 거부, staging 앱·SCM 기본 거부(스모크 동안만 러너 IP 임시 허용) · 헬스 경로 `/v1/healthz` | Easy Auth/Entra 앱 등록, 레이트·입력 가드(앱) |
| RTB-2 루프 ↔ 결과 | 결과 = 데이터 · 트리밍 | — | 앱 코드(가드레일) |
| RTB-3 앱 ↔ 모델 | APIM · 민감 라우팅 · 콘텐츠 필터 · MI | APIM(조건부) · OpenAI 로컬 인증 끔 · uami 역할 3번 · PE | APIM 정책, 민감 라우팅(RI-06 결정 후), 콘텐츠 필터(모델 배포 시) |
| RTB-4 앱 ↔ 데이터 | rfc_reader SELECT 만 · SQL 가드 | PG Entra 만 · 비밀번호 인증 끔 · 공용 접근 끔 · Search/Blob 읽기 역할만 | `rfc_reader` 생성 마이그레이션, SQL 가드 · 5 s · LIMIT 200(앱) |
| RTB-5 VNet ↔ 인터넷 | PE 5개 · 공용 접근 0 · 아웃바운드 통제 | PE 6(PPT 5 + ACR, X8) · DNS 7 · 8개 리소스 publicNetworkAccess Disabled(ACR 포함) · route all · NSG 5 · 러너 서브넷만 NAT | 앱·잡 서브넷 아웃바운드 통제(NAT/Firewall) 결정 대기 |
| RTB-6 개발 ↔ 운영 | OIDC 연합 · 환경 보호 · 게이트 · 시크릿 스캔 | 키 없는 배포 전제(게시 자격 증명 끔 · ACR 관리자 끔) · 이미지 푸시는 VNet 러너에서 OIDC 주체 AcrPush 로만(X8) · 러너 VM 에 Azure 권한 없음 · 환경별 배포 관리 ID + environment 단위 연합 자격 증명 · 리소스 단위 최소 역할 4개(X9, §4.1) | GitHub Environment 보호 규칙 · 변수 등록(CI 설정) |

## 6. 만들지 않은 것과 이유

| 항목 | 이유 | 다음 단계 |
|---|---|---|
| RI-06 자체 호스팅 VM(민감 요청 전용 모델) | 결정 D5(모델·호스팅) 대기 | D5 확정 후 별도 모듈 추가 |
| RI-04 Azure OpenAI 모델 배포(deployments) | 모델 이름·버전·용량이 D5 · P7 대기 | 결정 후 `accounts/deployments` 추가 |
| RI-05 Azure OpenAI 보조 리전 | APIM 백엔드 풀(429·5xx 폴백 ≤ 3) 설계와 함께 결정 | D5 이후 |
| RI-03 APIM 내부(VNet) 모드 · API · 정책 | 내부 모드는 SKU·비용 결정 대기, 정책은 모델 배포 이후 | 외부 모드로 조건부 생성(`enableApim`) |
| AMPLS(App Insights 사설 수집) | DNS 영역 추가가 필요해 PPT 범위 밖 | 결정 대기 |
| RI-16 경보 규칙(가용성 · 오류율) | 임계값이 SLO(08_nonfunctional) 확정 대기 | 예산만 생성 |
| Container Apps 앱 · 잡(retrieval · alert · ingest) | 앱/잡 정의는 배포 파이프라인 범위 | 환경까지만 생성 |

## 7. 실행 명령

| 구분 | 명령 | 조건 |
|---|---|---|
| 로컬 빌드 | `az bicep build --file infra/main.bicep` (생성된 `infra/main.json` 은 커밋하지 않고 삭제) | 자유 |
| 로컬 린트 | `az bicep lint --file infra/main.bicep` | 자유 |
| 파라미터 빌드 | `az bicep build-params --file infra/main.dev.bicepparam --outfile <임시 경로>` | 자유 |
| what-if | `az deployment group what-if -g <rg> --parameters infra/main.dev.bicepparam` | **사용자 승인 후**(구독 접속) |
| 배포 | `az deployment group create …` / `azd provision` | **사용자 승인 후**, what-if 결과 검토 뒤 |
| 배포 주체 | `az deployment group create -g <rg> --template-file infra/bootstrap/deploy-identity.bicep --parameters env=<env> githubRepo=<owner>/<repo> acrName=… webAppName=… appInsightsName=… tags=…` | **사용자 승인 후**, main 배포 뒤 환경마다 1회(Owner 또는 User Access Administrator) |
| 외부 원천 키 | `python -I -X utf8 infra/scripts/kv_put_secret.py <rg> rone-api-key RONE_API_KEY`(ARM 관리 경로, 값 비출력) → 파라미터 `roneKeySecretName` | **사용자 승인 후**(런북 "외부 원천 키 등록") |
| 러너 등록 | `az vm run-command create … --script @infra/runner/register-runner.sh --protected-parameters RUNNER_TOKEN=…` | **사용자 승인 후**, 배포 뒤(런북 "러너 등록") |

Windows 콘솔(cp949)에서 `--stdout` 을 쓰면 한글 설명 때문에 Azure CLI 가 `UnicodeEncodeError` 로 실패합니다. `PYTHONUTF8=1` · `PYTHONIOENCODING=utf-8` 을 설정하거나 파일 출력(`--outfile`)을 씁니다.
배포 전에 채울 값: `apimPublisherEmail`(enableApim 이 true 일 때), `budgetContactEmails`(선택), `pgEntraAdminObjectId` · `pgEntraAdminName`(선택), `monthlyBudgetAmount`(임시 500), `runnerSshPublicKey`(공개 키만, enableRunner 가 true 일 때). CI 배포 주체는 main 파라미터가 아니라 `infra/bootstrap` 배포로 만든다(X9).

## 8. 게이트 결과(로컬, 2026-11-30, Bicep CLI 0.49.2)

| 게이트 | 명령 | 결과 |
|---|---|---|
| 빌드 | `az bicep build --file infra/main.bicep` | 종료 코드 0, 출력 없음(오류 0 · 경고 0) |
| 린트 | `az bicep lint --file infra/main.bicep` | 종료 코드 0, 출력 없음(경고 0 · 오류 0). `bicepconfig.json` 없음(린터 기본 규칙 그대로) |
| 파라미터 | `az bicep build-params --file infra/main.dev.bicepparam` · `az bicep lint --file infra/main.dev.bicepparam` | 종료 코드 0, 경고 0 |
| 비밀 검사 | `python sdd/99_toolchain/01_automation/secret_scan.py infra` | `secret_scan: 0 finding(s)` |
| 인코딩 | `infra/` 12개 파일 | UTF-8(BOM 없음) · LF |

과정 기록: 첫 빌드에서 `BCP037`(ACR `anonymousPullEnabled` 가 API 2023-07-01 에 없음) 경고 1건 → 속성 제거(기본값이 꺼짐)로 해결. 이후 경고 0.
### what-if(Azure, 2026-11-30, 사용자 승인)
- 대상: 리소스 그룹 `rfc-dev-rg`(koreacentral, 태그 team·week·owner — what-if 를 위해 빈 그룹만 사용자 승인으로 생성) · `infra/main.dev.bicepparam` + 명령줄 `enableApim=false`(게시자 이메일 미정이라 이번 범위에서 제외)
- 결과: `status Succeeded` · Create 53 · Delete 0 · Modify 0 · **Unsupported 6** → `whatif_gate.py` PASS(삭제 0건)
- Unsupported 6건 = §4 역할 할당 6개. 이름이 배포 시점의 uami `principalId` 로 정해져 what-if 가 미리 계산하지 못한다(Azure what-if 의 알려진 한계). 실제 배포 후 `az role assignment list --assignee <uami>` 로 6개를 확인한다.
- 속성 확인(what-if after 값): Redis·OpenAI·ACR·PostgreSQL·Key Vault·Search·Storage 7개 모두 공용 접근 Disabled, OpenAI·Search 로컬 인증 끔, Storage 공유 키 끔, ACR 관리자 끔, Key Vault RBAC. Web App·스테이징 슬롯 httpsOnly · TLS 1.2 · FTPS 끔 · route all · ACR 관리 ID pull. Container Apps 환경은 내부(internal) VNet. 태그 누락은 태그를 지원하지 않는 확장 자원(diagnosticSettings 3·budget 1)뿐.
- what-if 로 드러난 열린 경로: ① Web App 운영·staging·SCM 이 모두 인터넷 공개 → **결정 X7 로 조치**(아래 재실행) ② App Insights·Log Analytics 공용 수집(AMPLS 결정 대기, `04_verify/gates_status.md` 잔여 위험).
- 같은 점검에서 헬스 경로 불일치 발견: Bicep `healthCheckPath: '/health'` ↔ 서버 `/v1/healthz` → `/v1/healthz` 로 고치고 `tests/test_workflows.py` 가 서버 라우트·스모크와 같은지 판정한다.
- X7 반영 후 재실행(2026-12-01): `Succeeded` · Create 53 · Delete 0 · Unsupported 6 → PASS. staging after 값 = 앱 Deny · SCM Deny · SCM 별도 규칙 · 헬스 `/v1/healthz`. 운영 슬롯 siteConfig 는 what-if 출력에서 가려져(`*******`) 미리보기로 못 봤다 → `test_app_service_access_restrictions_and_health_path` 로 정적 판정, 실제 배포 후 `az webapp config access-restriction show` 로 확인.
- 원본 what-if JSON 은 구독 ID 가 들어 있어 저장소에 남기지 않았다.

- X8(D-ACR) 반영 후 재실행(2026-12-01): `Succeeded` · Create 62(+9: ACR PE · DNS 영역 · 링크 · 영역 그룹 · NAT · 공인 IP · 러너 NSG · NIC · VM) · Delete 0 · Unsupported 6 → PASS. after 값: ACR 공용 접근 Disabled · 관리자 끔 / 러너 VM TrustedLaunch · 비밀번호 끔 · 자동 패치 / NAT 는 snet-runner 에만. 러너 SSH 공개 키는 일회용 키를 만들어 공개 키만 넘기고 바로 삭제했다. `deployPrincipalId` 가 비어 AcrPush 는 미리보기에 없다.

- X9 반영 후(2026-12-01): main what-if 를 CI 와 같은 `--validation-level ProviderNoRbac` 로 실행 → Create 62 · Delete 0 · Unsupported 6, 기본 검증과 같은 결과 → PASS. `infra/bootstrap/deploy-identity.bicep` what-if(env=dev, 저장소·리소스 이름은 자리표시값) → `Succeeded` · Create 7(관리 ID 1 · 연합 자격 증명 1 · 사용자 지정 역할 1 · 역할 할당 4). 대상 리소스가 아직 없어도 미리보기는 통과하므로, 실제 배포는 main 배포 뒤에만 한다.

### DEV 배포(2026-12-01, 사용자 승인 — 외부 접속 데모)
- 1차·2차 실패: `data` 모듈 — PostgreSQL B2s·B1ms `SkuNotAvailable`(X11), Redis `BadRequest`(Azure Cache for Redis 신규 생성 불가 — X10). 나머지 모듈은 성공.
- 3차 성공: `enableApim=false enableRunner=false` + dev 파라미터 `enablePostgres=false` · `enableRedis=false`. 출력 웹 앱 `rfc-dev-app-chatapi-<suffix>` · ACR `rfcdevacr<suffix>`.
- 이미지: 로컬 Docker 빌드 → ACR 을 현재 공인 IP /32 로 몇 분만 열고 푸시 → `publicNetworkAccess Disabled` · IP 규칙 0 복구 확인(X8 일회성 예외). App Service 는 PE 로 관리 ID pull 성공.
- 확인: staging 스모크 PASS → 스왑 → 운영 URL 스모크 PASS, staging·SCM 외부 403, 화면 `04_verify/evidence/SC-15`.

미실행: 배포 주체 생성(bootstrap) · GitHub Environment·변수 등록 · 러너 등록 · APIM 포함 what-if(게시자 이메일 결정 후).
