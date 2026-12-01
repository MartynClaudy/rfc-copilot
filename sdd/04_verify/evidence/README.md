# 화면 캡처 검증 산출물

시나리오별 폴더 `<시나리오ID>/` 에 캡처(`NN_<단계>.png`)와 Claude Code 판독 기록(`review.md`)을 둔다. 규칙: `.claude/rules/capture-evidence.md` · 판정: `evidence_lint.py`.

- 시나리오 SC-01~18(SC-03 제외 — 화면 재현 불가) — 목록·상태는 `01_planning/10_test/README.md` §2. SC-15 는 Azure DEV 외부 접속 데모(배포 → 스모크 → 스왑 → 외부 화면), SC-16 은 다크 테마·한글 UTF-8 화면 회귀, SC-17 은 R-ONE 지수 답, SC-18 은 0건 역산·구 단위 질문(실거래 실데이터). SC-01~14 캡처는 테마 변경 전 화면
