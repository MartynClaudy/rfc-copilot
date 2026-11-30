# 03_build — INDEX

지금의 구현 상태(current-state). 실행 로그 금지. 서술 순서: Absorbed Planning → entry → router → leaf → modules → behavior.

- 현재: 하네스(.claude·contract·proof·doc_lint·trace_lint·secret_scan)만 있다. `services/`는 빈 패키지이며 서비스 코드는 P4(T1)부터 채운다.
- PPT 23장과 같은 상태: 정본 lint 도구는 동작하지만 서비스 AC 시험은 0개.
- [sbom/](sbom/SBOM.md) — 구성요소 명세서(생성물, CycloneDX 1.6 `rfc-copilot.cdx.json` + 요약 `SBOM.md`). 현재 present 는 하네스·출처 레지스트리·공통 패키지·참조 코드표뿐이고 서비스 구성요소(RC-01~16)는 planned 다.
