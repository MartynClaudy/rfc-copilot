---
paths:
  - "sdd/**"
---

# SDD document rules

- 새 문서 = 해당 폴더 `INDEX.md`(01~04) 또는 `README.md`(05~10)에 한 줄 + 본문 파일.
- 날짜·버전 접미사 파일 금지. 덮어쓰고 히스토리는 git에 맡긴다.
- 템플릿은 `sdd/99_toolchain/03_templates/`에서 복사하고, `doc_lint.py <kind> <file> --strict`로 확인한다.
- `00_sources/`는 원문 보존 — 수정하지 않는다.
- 03_build는 실행 로그가 아니라 현재 구현 상태만 쓴다.
