# Runbook: RFC chat-api (RealField Copilot)

| 문서 ID | 주차·단계 | 작성일 | 입력(근거) | 상태 |
|---|---|---|---|---|
| RFC-OPS-01 | P7-S3 · 운영 런북(슬라이스 S6) | 2026-11-30 | PPT 8·22·55·60·62장 · `.github/workflows/release.yml` · `services/registry/release.py` · `infra/main.bicep` | 초안 |

> current-state 문서다. **아직 실제 배포가 없다** — Delivery State 는 "없음"으로 둔다(배포를 안 했으면 안 했다고 적는다).

## Delivery State
| 환경 | 이미지 태그 / 에이전트 버전 | 배포 시각(UTC) | 배포자 | 검증 결과 |
|---|---|---|---|---|
| DEV | 없음(배포 전) | — | — | 로컬 스모크 리허설만 PASS(`tests/test_smoke.py`) |
| STG | 없음 | — | — | — |
| PROD | 없음 | — | — | — |

에이전트 버전: 레지스트리(`services/registry/agents.yaml`) AGT-01~09 모두 `eval.status = draft` → 릴리스 컨트롤러가 배포 0건으로 막는다(AC-45). 평가 하네스(P6) 결과로 approved 가 되기 전에는 어떤 버전도 운영에 올라가지 않는다.

## Deployment Procedure
1. **main 병합**: PR 게이트(`.github/workflows/pr-gates.yml`) 전부 통과(RG-01·04·06·07·08 build·lint·14, 주석·증거·PROD 빌드).
2. **릴리스 실행**: `release` 워크플로를 환경(dev → stg → prod)을 골라 수동 실행. OIDC 로그인(키 없음).
3. **RG-08 what-if**: `whatif_gate.py` 가 삭제(Delete) 변경 0건을 확인. 삭제가 있으면 멈추고 A6(IaC 삭제 변경) 사람 승인 기록과 `--allow-delete` 로만 진행.
4. **이미지**: `az acr build`(관리자 계정 끔). PROD 는 주석·docstring 을 제거한 `build/prod` 이미지(`infra/docker/chat-api.prod.Dockerfile`).
5. **스테이징 슬롯 배포 → RG-09 스모크**: staging 은 기본 거부라(결정 X7) 러너 IP /32 를 임시 허용 → `proof/smoke_dev.py --url https://${WEBAPP_NAME}-staging.azurewebsites.net`(healthz 200 · 첫 이벤트 2초 미만 · 종료 이벤트 1개) → 허용 규칙 제거(실패해도 항상). 남은 규칙이 보이면 `az webapp config access-restriction show --slot staging` 으로 확인 후 `gha-smoke-*` 를 지운다.
6. **PROD 승인(RG-12·A4)**: GitHub Environment `prod` 보호 규칙의 승인자 승인 후에만 스왑.
7. **슬롯 스왑 → 5분 관찰(RG-10)**: 실패 요청 비율 1% 초과면 자동 재스왑.
8. **에이전트 카나리**: 새 프롬프트·모델 등급은 `ReleaseController` 판정 — approved 만 10% 카나리, 24 h 기준 충족 시 승격.
9. **PROD 검증은 DEV 와 같은 범위**로 다시 실행한다(회귀 범위 축소 금지 — `02_policies/regression-verification-policy.md`).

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
