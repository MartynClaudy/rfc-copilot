# 01_planning — INDEX

정본 명세(canonical spec) 10섹션. 코딩 전에 먼저 읽는다.

- [01_feature/](01_feature/INDEX.md) — 기능 명세(EARS AC). 한 도메인 = `<domain>_feature_spec.md` 1개.
- [02_screen/](02_screen/INDEX.md) — 화면 구조·디자인 계약(4-3 스트리밍 UI에서 사용).
- [03_architecture/](03_architecture/INDEX.md) — 아키텍처 설계서와 ADR(결정·근거·기각 대안·결과). 템플릿: `99_toolchain/03_templates/ADR.md`.
- [04_data/](04_data/INDEX.md) — 데이터 스키마·데이터 계약·Origin & Lineage(AI 기본법 산출물).
- [05_api/](05_api/README.md) — API 계약(엔드포인트·툴 스키마·구조화 에러 형식).
- [06_iac/](06_iac/README.md) — IaC 명세(Bicep/azd, k8s). 실제 코드는 `infra/`.
- [07_integration/](07_integration/README.md) — 외부 연계(data.go.kr 실거래가 API, MCP 서버) 명세와 회복력 규칙.
- [08_nonfunctional/](08_nonfunctional/README.md) — 비기능 요구(SLO·용량·비용). 모든 항목은 수치로 쓴다("빠르게" 금지 → "p95 3초").
- [09_security/](09_security/README.md) — 보안·통제 매핑(OWASP·개인정보·금융보안), 강제 장치 지도(gates.md).
- [10_test/](10_test/README.md) — 테스트 전략·평가셋 위치·AC↔테스트 추적표.
