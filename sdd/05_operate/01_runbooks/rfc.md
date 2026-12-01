# Runbook: RFC chat-api (RealField Copilot)

| 문서 ID | 주차·단계 | 작성일 | 입력(근거) | 상태 |
|---|---|---|---|---|
| RFC-OPS-01 | P7-S3 · 운영 런북(슬라이스 S6) | 2026-11-30 | PPT 8·22·55·60·62장 · `.github/workflows/release.yml` · `services/registry/release.py` · `infra/main.bicep` | 초안 |

> current-state 문서다. **아직 실제 배포가 없다** — Delivery State 는 "없음"으로 둔다(배포를 안 했으면 안 했다고 적는다).

## Delivery State
| 환경 | 이미지 태그 / 에이전트 버전 | 배포 시각(UTC) | 배포자 | 검증 결과 |
|---|---|---|---|---|
| DEV | `chat-api:11eb655`(DEV 이미지 — 실거래·R-ONE 실데이터, 0건 역산 deal_lookback) · 에이전트 버전 없음(FakeModel) — 이전 `2787a5e` 은 staging 슬롯(롤백용) | 2026-12-01 | 수동 배포(사람 계정 — CI 미사용, GitHub 원격 없음) | Key Vault 참조 `RONE_API_KEY`·`DATA_GO_KR_API_KEY` Resolved(두 슬롯) → staging 수집 ready(실거래 6,708건 · 지수 297행) + 구 단위·역산·지수 질문 판정 PASS → 자동 스왑 → 운영 동일 · 화면 SC-18 PASS · staging·SCM 외부 403. 제외: APIM · 러너 · PostgreSQL(X11) · Redis(X10). 저장소는 메모리(재시작 시 다시 수집) |
| STG | 없음 | — | — | — |
| PROD | 없음 | — | — | — |

에이전트 버전: 레지스트리(`services/registry/agents.yaml`) AGT-01~09 모두 `eval.status = draft` → 릴리스 컨트롤러가 배포 0건으로 막는다(AC-45). 평가 하네스(P6) 결과로 approved 가 되기 전에는 어떤 버전도 운영에 올라가지 않는다.

DEV 데모 배포(2026-12-01)는 아래 표준 절차가 아니라 예외 경로로 했다: GitHub 원격·러너·OIDC 주체가 없어 사람 계정으로 로컬 Docker 빌드 → ACR 을 현재 공인 IP /32 로만 몇 분 열어 푸시 → 즉시 `publicNetworkAccess Disabled`·IP 규칙 0 으로 복구(결정 X8 의 일회성 예외, 사용자 승인). 다음 배포부터는 표준 절차를 쓴다.

이미지 푸시 주의(2026-12-01 실패 사례): ACR 방화벽 규칙은 추가 직후 바로 적용되지 않을 수 있다 — 로그인이 돼도 푸시가 "client with IP … is not allowed" 로 거부됐다. 푸시는 재시도하고 `az acr repository show --image "chat-api:$SHA"` 로 태그가 생긴 것을 확인한 뒤에만 슬롯에 지정한다(확인 없이 지정하면 staging 이 없는 이미지를 가리킨다).

## Deployment Procedure
1. **main 병합**: PR 게이트(`.github/workflows/pr-gates.yml`) 전부 통과(RG-01·04·06·07·08 build·lint·14, 주석·증거·PROD 빌드).
2. **릴리스 실행**: `release` 워크플로를 환경(dev → stg → prod)을 골라 수동 실행. OIDC 로그인(키 없음).
3. **RG-08 what-if**: `whatif_gate.py` 가 삭제(Delete) 변경 0건을 확인. 삭제가 있으면 멈추고 A6(IaC 삭제 변경) 사람 승인 기록과 `--allow-delete` 로만 진행.
4. **이미지**: VNet 자체 호스팅 러너(레이블 `rfc-vnet`, 결정 X8)에서 `az acr login` → `docker build` → `docker push`(ACR 은 공용 접근 Disabled · PE 로만, 관리자 계정 끔). 끝나면 이미지·로그인 정보를 지운다. PROD 는 주석·docstring 을 제거한 `build/prod` 이미지(`infra/docker/chat-api.prod.Dockerfile`).
5. **스테이징 슬롯 배포 → RG-09 스모크**: staging 은 기본 거부라(결정 X7) 러너 IP /32 를 임시 허용 → `proof/smoke_dev.py --url https://${WEBAPP_NAME}-staging.azurewebsites.net`(healthz 200 · 첫 이벤트 2초 미만 · 종료 이벤트 1개) → 허용 규칙 제거(실패해도 항상). 남은 규칙이 보이면 `az webapp config access-restriction show --slot staging` 으로 확인 후 `gha-smoke-*` 를 지운다.
6. **PROD 승인(RG-12·A4)**: GitHub Environment `prod` 보호 규칙의 승인자 승인 후에만 스왑.
7. **슬롯 스왑 → 5분 관찰(RG-10)**: 실패 요청 비율 1% 초과면 자동 재스왑.
8. **에이전트 카나리**: 새 프롬프트·모델 등급은 `ReleaseController` 판정 — approved 만 10% 카나리, 24 h 기준 충족 시 승격.
9. **PROD 검증은 DEV 와 같은 범위**로 다시 실행한다(회귀 범위 축소 금지 — `02_policies/regression-verification-policy.md`).

### 배포 주체 준비(환경마다 1회, 사람 승인 — 결정 X9)
1. 사람이 자기 계정(해당 RG 의 Owner 또는 User Access Administrator)으로 `infra/main.bicep` 을 배포한 뒤, 출력 `acrName` · `webAppName` · `appInsightsName` 을 확인한다.
2. `az deployment group create -g "$RG" --template-file infra/bootstrap/deploy-identity.bicep --parameters env=$ENV githubRepo=$REPO acrName=$ACR webAppName=$WEB appInsightsName=$APPI tags=@tags.json` — 실행 전 같은 인자로 what-if 를 먼저 본다.
3. 출력 `clientId` 를 GitHub Environment `$ENV` 의 변수 `AZURE_CLIENT_ID` 로 넣는다(Secrets 아님 — 비밀이 아니다). `AZURE_TENANT_ID` · `AZURE_SUBSCRIPTION_ID` · `AZ_RG` · `ACR_NAME` · `WEBAPP_NAME` · `APPINSIGHTS_APP_ID` 도 같은 Environment 변수로.
4. GitHub Environment `prod` 에 보호 규칙(필수 승인자 · 배포 브랜치 main 만)을 건다 — A4. dev·stg 도 배포 브랜치를 main 으로 제한한다.
5. 확인: `az role assignment list --assignee "$CLIENT_ID" --all -o table` 에 역할 4개(What-If Reader · AcrPush · Website Contributor · Monitoring Reader)만 보여야 한다.
- 이 템플릿은 역할 정의·할당을 만들므로 CI 주체가 스스로 배포할 수 없다(권한 상승 차단). 주체를 바꿀 때도 사람이 다시 배포한다.

### 외부 원천 키 등록(Key Vault, 사람 승인 — 결정 X12)
값은 IaC·저장소·명령줄에 두지 않는다. 볼트는 공용 접근이 꺼져 있어 ARM 관리 경로로 넣는다.
1. 키를 사용자 환경변수로 등록(입력값은 명령 기록에 남지 않음): `[Environment]::SetEnvironmentVariable("RONE_API_KEY", (Read-Host "R-ONE 인증키"), "User")`
2. `python -I -X utf8 infra/scripts/kv_put_secret.py rfc-dev-rg rone-api-key RONE_API_KEY` → `PASS … 응답에 값 포함 False · 키 앞4자****` (실거래가 키: `… molit-api-key DATA_GO_KR_API_KEY`, 파라미터 `molitKeySecretName`)
3. Bicep 파라미터 `roneKeySecretName = 'rone-api-key'`(dev 기본값)로 배포 — **현재 운영 이미지 태그를 `chatApiImage` 로 지정**(안 하면 이미지가 bootstrap 으로 돌아간다)
4. 확인: `az rest --method get --url …/sites/$WEB/config/configreferences/appsettings/RONE_API_KEY?api-version=2023-12-01` → status `Resolved`(두 슬롯) · 앱 `/v1/readyz` → `stats.mode=live`, `sync_state=ready`
5. 키를 바꿀 때: 1~2 를 다시 하고 앱을 재시작(참조는 최신 버전을 따른다). 키가 대화·캡처에 노출됐으면 원천 포털에서 재발급부터
6. **예정 — 실거래가(공공데이터포털) 인증키 재발급: 2026-12-03 데모 시연 이후.** 사유: 작업 중 화면 캡처로 키 원문이 대화에 노출됨(저장소·이력에는 없음 — 2026-12-01 이력 전체 검사 0건). 순서: 포털에서 재발급 → 1번으로 사용자 환경변수 갱신 → 2번으로 Key Vault `molit-api-key` 갱신 → 앱 재시작 → `/v1/readyz` 실거래 live·ready 확인 → 옛 키 폐기 확인

### 러너 등록(배포 후 1회, 사람 승인)
결정 X8 의 러너 VM(`rfc-dev-runner-vm` 꼴, main.bicep 출력 `runnerVmName`)은 배포만으로는 러너가 아니다. 등록 토큰은 IaC·저장소에 두지 않는다.
1. 변수 준비: `RG`·`RUNNER_VM`(배포 출력), `REPO`(owner/repo), GitHub 릴리스 페이지에서 확인한 `actions/runner` 버전 `RUNNER_VERSION` 과 `linux-x64` tar.gz SHA-256 `RUNNER_SHA256`.
2. 등록 토큰(1시간 유효)을 변수로만 받는다 — 화면에 찍지 않는다: `TOKEN=$(gh api -X POST repos/$REPO/actions/runners/registration-token --jq .token)`
3. `az vm run-command create -g "$RG" --vm-name "$RUNNER_VM" --name register-runner --script @infra/runner/register-runner.sh --parameters RUNNER_VERSION=$RUNNER_VERSION RUNNER_SHA256=$RUNNER_SHA256 RUNNER_URL=https://github.com/$REPO --protected-parameters RUNNER_TOKEN=$TOKEN` 후 `unset TOKEN`.
4. GitHub 저장소 Settings → Actions → Runners 에서 레이블 `rfc-vnet` 러너가 Idle 인지 확인하고, 이 문서 Delivery State 에 등록 일시를 적는다.
- 아직 한 번도 실행하지 않은 절차다. Run Command 가 이름 붙은 파라미터를 스크립트 환경 변수로 넘기는지 첫 실행에서 확인한다(안 넘기면 스크립트가 "입력 누락"으로 멈춘다 — 토큰은 노출되지 않음).
- 러너 패치: OS 는 플랫폼 자동 패치. 러너 바이너리는 자동 업데이트(GitHub 는 오래된 러너를 거부한다). 디스크 정리는 cron 일일 `docker system prune`(24 h 지난 것만).
- 러너를 내릴 때: GitHub 에서 러너 제거 → `enableRunner=false` 로 what-if(삭제 대상 확인, A6 승인) → 배포.

## Rollback
- **Trigger**
  - 슬롯 스왑 후 5분 실패 요청 비율 > 1%(RG-10) — 워크플로가 자동 재스왑
  - 에이전트 카나리 중 오류율 > 1% · TTFT p95 > 2 s · 근거성이 승인 평가값보다 0.02 넘게 하락 — `ReleaseController.observe` 가 자동 롤백
- **절차**
  - 앱: `az webapp deployment slot swap --slot staging --target-slot production`(재스왑)
  - 에이전트: 레지스트리 포인터를 이전 active 로 + 라우터 가중치 0 — **탐지부터 10분 이내**(AC-46). 넘으면 `rollback_sla_breached` 경보
- **롤백 후**: 스모크 재실행 → 이 문서 Delivery State 갱신 → 원인 이슈 생성 → 실패 버전은 `deprecated`(재승인 전 재배포 불가)

## Monitoring Baseline
| 지표 | 기준 | 알림 | 근거 |
|---|---|---|---|
| 첫 토큰 TTFT p95 | < 2 s | App Insights 경보 | NFR · AC-32 |
| 실패 요청 비율 | < 1%(5분) | 재스왑 · 경보 | RG-10 |
| 근거 없음(no_evidence) 비율 | 기준선 대비 급증 시 검토 | 대시보드 | PPT 36장 운영 모니터링 |
| 상담원 이관(escalated) 건수 | 기준선 대비 급증 시 검토 | 대시보드 | GR-19 |
| 출처별 최신 수집일 | 실거래 ≤ 1일 · 보도자료 ≤ 24 h | 경보 | AC-25 · 07_integration |
| 실거래가 API 오류율·일일 호출 수 | 일일 예산 5,000 이내 | 80% 경보 | 07_integration |
| 데이터 품질 실패율(격리 비율) | ≤ 1% | 경보 | RG-13 |
| 월 비용 | 예산 50·80·100% | 이메일(파라미터) | RG-11 · `infra` budget |
| 보존 | 텔레메트리 90일 · 감사 1년+ · 대화 보관 1년 | — | PPT 62장 |

정기 점검: 분기마다 데이터 출처 약관·robots.txt 재점검(`04_data/source_assessment.md`).
