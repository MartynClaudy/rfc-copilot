# Verify: 검증 게이트 RG-01~14 현재 판정표

> 위치: `sdd/04_verify/gates_status.md` · current-state overwrite · 게이트 정의는 PPT 54·60장(`00_sources/ppt/RFC_발표자료_원문.md`)
> "작성됨"과 "실행됨"을 나눠 적는다. 실제 Azure·GitHub 에서 돌지 않은 게이트는 PASS 로 적지 않는다.

## Status
- 결과: partial — 로컬에서 판정 가능한 게이트(RG-01·04·06·07 시크릿·08 build·lint·14)는 PASS, 운영 게이트 중 RG-09 는 DEV 실배포에서 PASS(2026-12-01), RG-10·11·12 는 작성만 되고 실행 전(RG-08 what-if 는 2026-11-30 실행 PASS), RG-02·03·05·13 은 판정 도구 미구현
- 근거 명령: `python proof/run_proof.py` → `tmp/proof-results.json` · `python sdd/99_toolchain/01_automation/trace_lint.py` · `python sdd/99_toolchain/01_automation/sbom.py check` · `az bicep build/lint --file infra/main.bicep`
- 검증 환경: local(2026-11-30, 슬라이스 S6 후). DEV·STG·PROD 배포 없음

## 게이트 판정
| 게이트 | 기준(PPT) | 판정 장치 | 상태 | 증거·사유 |
|---|---|---|---|---|
| RG-01 | 정본 lint — EARS | `doc_lint.py ears` · PR 게이트 | **PASS** | `01_planning/01_feature/*_spec.md` AC 53개 |
| RG-02 | 정본 lint — ADR | ADR lint | **미구현** | ADR-101~105 미작성(P2-S1). `03_architecture/INDEX.md` |
| RG-03 | 정본 lint — NFR | NFR lint | **미구현** | NFR·SEC 정본 미작성(P1-S4) |
| RG-04 | proof — 시험 전부 PASS | `proof/run_proof.py` | **PASS** | `tmp/proof-results.json`(FAIL 0) |
| RG-05 | 품질 회귀 — 정답도 ≥ 0.85 · 근거성 ≥ 0.90 | `evals/run_eval.py`(골든셋) | **미구현** | 평가 하네스(P6) 없음 → 레지스트리 AGT-01~09 모두 draft, 릴리스 컨트롤러가 배포 0건(AC-45) |
| RG-06 | 레드팀 — 주입 차단 100% · 과잉 거절 ≤ 2% | `tests/test_redteam.py` | **PASS(주의)** | 차단 100% · 과잉 거절 0%. 세트를 규칙과 같은 작성자가 만들어 과적합 위험 — 독립 세트 필요(P6-S2) |
| RG-07 | 보안 스캔 — 시크릿 · CVE 0 | `secret_scan.py` · pip-audit·Trivy | **시크릿 PASS / CVE 미실행** | 시크릿 0건. pip-audit(DEV-15)·Trivy(DEV-16)는 SBOM planned |
| RG-08 | IaC — build · lint 0 · what-if Delete 0 | `az bicep build/lint` · `whatif_gate.py` | **PASS(APIM 제외)** | build exit 0 · lint 경고 0 · what-if(rfc-dev-rg, 사용자 승인) Create 53 · Delete 0 · Unsupported 6(역할 할당 — principalId 런타임 값) → `whatif_gate.py` PASS(X7 접근 제한 반영 후 2026-12-01 재실행도 PASS). APIM 은 게시자 이메일 미정으로 `enableApim=false`. 상세 `01_planning/06_iac/README.md` §8 |
| RG-09 | verify_dev — healthz 200 · 첫 이벤트 < 2 s | `proof/smoke_dev.py` | **DEV PASS** | 2026-12-01 Azure DEV: staging 슬롯 스모크 PASS(healthz 0.087 s · 첫 이벤트 0.055 s · 종료 이벤트 1개) → 스왑 → 운영 URL 스모크 PASS(0.076 s · 0.058 s). 화면 `evidence/SC-15`. 수동 데모 배포(CI 경로 아님) |
| RG-10 | 카나리·관찰 — 오류율 < 1% · 24 h / 5 min | `release.yml` 5분 관찰 · `ReleaseController.observe` | **판정 로직 PASS / 실제 미실행** | `tests/test_release.py`(AC-45·46) |
| RG-11 | 비용 — 예산 80% 경보 | `infra/modules/budget.bicep` | **DEV 배포됨 · 경보 미발생** | 예산 리소스는 2026-12-01 DEV 에 배포(금액 500 은 임시값, 알림은 RG Owner 역할 — 이메일 비어 있음). 추정 월 고정비 296.55 USD(59%), 미배포분 포함 641.20 USD(128%) — `05_operate/02_delivery_status/dev_cost.md`. Cost Management 실측은 반영 대기(0행) |
| RG-12 | 사람 승인 — spec · 권한 · 고위험 | GitHub Environment `prod` 보호 규칙 · 레지스트리 lint · `approve(approver)` | **부분** | 도구 권한(A2)·승격(A3)·IaC 삭제(A6)는 코드로 강제. Environment 보호 규칙(A4)은 워크플로에 작성됐으나 GitHub 저장소 미등록 |
| RG-13 | 데이터 품질 — 실패율 ≤ 1% | 수집 격리 비율 판정 | **미구현** | 파서가 격리 행을 세지만 비율 게이트 없음 |
| RG-14 | 추적성 · 레지스트리 — 고아 0 · 필수 6항목 | `trace_lint.py` · `sbom.py check` · `registry.lint` | **PASS** | AC 53 · covered 53 · pending 0 · 고아 0. SBOM C1~C10 PASS |

## Retained Checks
| suite | runner | 대상 AC | artifact |
|---|---|---|---|
| `tests/test_release.py` | minitest | AC-44·45·46 | `tmp/proof-results.json` |
| `tests/test_smoke.py` | minitest | RG-09 | `tmp/proof-results.json` |
| `tests/test_whatif_gate.py` | minitest | RG-08 | `tmp/proof-results.json` |
| `tests/test_workflows.py` | minitest | RG-08~12 순서·OIDC | `tmp/proof-results.json` |
| `tests/test_env_policies.py` | minitest | 주석 정책(PROD 자산 포함) | `tmp/proof-results.json` |

### Regression Scope (회귀 4분면)
| 분면 | 대상 | 확인 방법 |
|---|---|---|
| direct | `services/registry/release.py` · `whatif_gate.py` · `proof/smoke_dev.py` · `.github/workflows/` · `infra/` | 위 Retained Checks |
| upstream | `services/registry/agents.yaml`(eval.status) · `routing_rules.yaml`(가중치) | `tests/test_registry.py` · `test_router.py` |
| downstream | PROD 빌드(`build/prod`) · 컨테이너 이미지 | `comment_tool.py verify-stripped` · `test_workflows.py` 비루트·주석 제거본 |
| shared | `comment_tool.py`(자산 복사·HTML 주석 제거) · SBOM 인벤토리 | `test_env_policies.py` · `sbom.py check` |

## Residual Risk
- 운영 게이트(RG-09·10·11·12)는 Azure·GitHub 에서 한 번도 돌지 않았다(RG-08 what-if 만 로컬 CLI 로 실행). 워크플로 문법·권한 오류는 첫 실행에서 드러난다. 담당: BE·인프라.
- D-ACR 은 결정 X8 로 경로를 만들었다(ACR PE 로 풀, VNet 자체 호스팅 러너에서 푸시). 남은 위험: 러너가 아직 등록되지 않았고(런북 "러너 등록" 미실행), CI 배포 주체(결정 X9, `infra/bootstrap`)가 아직 만들어지지 않아 지금 릴리스는 Azure 로그인에서 멈춘다. 러너 VM 은 상시 켜진 VM 이라 비용·패치 대상이 하나 늘었다. 담당: BE·인프라.
- what-if Unsupported 6건(역할 할당)은 미리보기로 검증되지 않았다 → 실제 배포 후 uami 역할 6개를 조회로 확인한다. 담당: BE·인프라.
- Web App 공용 접근은 결정 X7 로 조치했다(운영 슬롯만 공개 · SCM 거부 · staging 기본 거부 + 스모크 동안 러너 IP 임시 허용). 남은 위험: 운영 슬롯에 WAF·레이트 제한이 없고 Entra 인증(Easy Auth)도 아직 없다(RTB-1 은 앱 가드 L1 만). App Insights·Log Analytics 공용 수집은 AMPLS 결정 대기. 담당: 아키텍트.
- CI 배포 주체(X9)는 what-if 를 `ProviderNoRbac` 로 돌린다. 사용자 지정 역할(읽기 + 배포 기록)만으로 what-if 가 되는지는 첫 CI 실행 전에는 확인되지 않았다 — 안 되면 what-if 를 사람 단계로 옮기거나 역할을 다시 정한다(권한을 넓히는 쪽은 A2 승인). 담당: BE·인프라.
- RG-05 평가 하네스가 없어 모든 에이전트 버전이 draft 다 → 릴리스 컨트롤러가 배포를 막는 것은 의도된 동작이다. 담당: AI·QA.
- 이미지는 시험용 가상 데이터 시연 서버다(운영 저장소 어댑터 없음, 실키 D4 미해결). 담당: 데이터.
