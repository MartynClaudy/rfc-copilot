# 01_planning/03_architecture

아키텍처 설계서와 ADR(결정·근거·기각 대안·결과). 템플릿: `99_toolchain/03_templates/ADR.md`.

- [sbom_inventory.json](sbom_inventory.json) — SBOM 정본: 구성요소 6층(SVC·LIB·AI·DAT·PLT·DEV) + 역할 9개와 소유 경로(최장 접두사 1개). 판정·생성 `sbom.py check|generate` → 산출물 `sdd/03_build/sbom/`
- (ADR 등은 차시 진행에 따라 채운다)
