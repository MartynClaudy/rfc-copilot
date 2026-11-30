# 01_planning/03_architecture

아키텍처 설계서와 ADR(결정·근거·기각 대안·결과). 템플릿: `99_toolchain/03_templates/ADR.md`.

- [sbom_inventory.json](sbom_inventory.json) — SBOM 정본: 구성요소 6층(SVC·LIB·AI·DAT·PLT·DEV) + 역할 9개와 소유 경로(최장 접두사 1개). 판정·생성 `sbom.py check|generate` → 산출물 `sdd/03_build/sbom/`
- [governance.md](governance.md) — 거버넌스 6영역·RACI·사람 승인 지점 A1~A6과 강제 장치
- 아키텍처 정의서·ADR-101~105 는 아직 없다(P2-S1 — RG-02 ADR lint 미구현의 원인)
