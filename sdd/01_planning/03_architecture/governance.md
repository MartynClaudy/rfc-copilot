# RFC 거버넌스 — 6개 영역 · RACI · 사람 승인 지점 A1~A6

| 문서 ID | 주차·단계 | 작성일 | 입력(근거) | 상태 |
|---|---|---|---|---|
| RFC-GOV-01 | P7-S3 · 거버넌스(슬라이스 S6) | 2026-11-30 | PPT 67장 · `.claude/settings.json` · `services/registry` · `.github/workflows` | 초안 |

> 원칙: 변경은 항상 정본(`sdd/`)에서 시작하고, 사람이 결정해야 하는 지점은 **장치가 강제**한다(권고만으로 두지 않는다).

## 1. 6개 영역

| 영역 | 정본 | 판정 장치 |
|---|---|---|
| G1 명세 | `01_planning`·`02_plan` | EARS lint(RG-01) · 추적성(RG-14) |
| G2 설계 | ADR-101~105(작성 예정) · ARB | ADR lint(RG-02 — 미구현) |
| G3 모델·에이전트 | `services/registry/agents.yaml` · `routing_rules.yaml` | 레지스트리 lint · 릴리스 컨트롤러(AC-44·45·46) |
| G4 데이터 | `04_data/source_assessment.md` · `services/common/sources.py` | 출처 레지스트리 기본 거부(AC-8·9) · SBOM C8 |
| G5 규제·윤리 | `04_verify/01_feature/rfc_ai_impact.md` | 영향평가 lint · 가드레일 GR-04(투자 권유·예측 거절) |
| G6 운영 | `05_operate/01_runbooks/rfc.md` | 스모크(RG-09) · 카나리(RG-10) · 예산(RG-11) |

## 2. RACI (R 수행 · A 최종 책임 · C 협의 · I 공유)

| 활동 | PM | 아키텍트 | AI | 데이터 | BE·인프라 | QA | 컴플라이언스 |
|---|---|---|---|---|---|---|---|
| 정본 변경(drift) | A | R | C | C | C | C | I |
| ADR 작성·승인 | C | A/R | C | C | C | I | I |
| 프롬프트·모델 승격 | I | C | A/R | I | C | R | I |
| 데이터 계약·원천 | I | C | C | A/R | C | I | C |
| 가드레일 규칙 변경 | I | C | R | I | C | R | A |
| 배포·롤백 | I | C | C | I | A/R | C | I |
| 고영향 AI 판단 | C | C | C | I | I | I | A/R |
| 예산·비용 조치 | A | C | R | I | R | I | I |

## 3. 사람 승인 지점과 강제 장치

| 지점 | 무엇을 | 강제 장치(실제 구현) | 상태 |
|---|---|---|---|
| A1 spec 갱신 | 정본 AC 의 문장·범위 변경(drift) | CLAUDE.md 규칙 + PR 리뷰. AC-33 개정은 사용자 승인 기록(`00_sources/decision_log.md` X6) | 권고 + 기록 |
| A2 도구 권한 확대 | 에이전트 tools 추가 | 레지스트리 lint — `tools_reviewed` 밖의 도구면 실패(`registry.lint`, PR 게이트 RG-14) | **강제** |
| A3 모델·프롬프트 승격 | evaluated → approved | `ReleaseController.approve` — 평가 기준 + 승인자(approver) 없으면 거부, approved 아니면 배포 0(AC-45) | **강제** |
| A4 운영 배포(스왑) | PROD 슬롯 스왑 | GitHub Environment `prod` 보호 규칙(승인자) — 워크플로 `deploy` 잡. prod 배포 관리 ID 의 연합 subject 가 `environment:prod` 하나뿐이라 보호 규칙을 거치지 않은 잡은 Azure 토큰을 받지 못한다(결정 X9) | 작성됨·GitHub 미등록 |
| A5 게이트 예외(Sev1) | 실패한 게이트를 건너뛰는 배포 | 예외 경로 없음(워크플로에 건너뛰기 입력 없음). 예외가 필요하면 사람 승인 기록 후 별도 핫픽스 PR | **강제**(경로 부재) |
| A6 IaC 삭제 변경 | what-if Delete | `whatif_gate.py` — 삭제 1건이라도 실패, `--allow-delete` 명시 + 승인 기록으로만 통과 | **강제** |

개발 하네스 쪽 강제(참고): `.claude/settings.json` deny(`.env*` 읽기·`rm -rf`) · 훅 exit 2(파괴적 SQL·강제 push 차단, 커밋 전 시크릿 스캔) · `git push`·`azd deploy`·`az group delete` 는 ask.

## 4. 고영향 AI 판단

부동산 시세·정책 안내는 채용·신용·의료 같은 고영향 AI 영역이 아닐 가능성이 높다. 다만 투자 판단에 영향을 줄 수 있어 보수적으로 영향평가서(`04_verify/01_feature/rfc_ai_impact.md`)를 두고, 투자 권유·가격 예측을 가드레일로 막는다(GR-04).
