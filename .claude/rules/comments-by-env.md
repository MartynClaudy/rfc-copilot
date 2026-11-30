---
paths:
  - "services/**"
  - "proof/**"
  - "sdd/99_toolchain/01_automation/**"
  - ".claude/hooks/**"
---

# 환경별 주석 규칙 — DEV·STG 는 주석, PROD 는 주석 제거

- **소스 저장소는 하나다.** 저장소의 모든 소스는 DEV·STG 기준이다. 모듈 docstring, 공개 클래스·함수 docstring을 **한국어**로 쓴다. 무엇을 하는지만이 아니라 왜 그렇게 하는지(근거 장·AC·ADR)도 적는다.
- **PROD 는 배포 산출물에서 주석을 없앤다.** 사람이 따로 지운 PROD 소스를 두지 않는다. 릴리스 빌드가 `comment_tool.py strip`으로 `build/prod/`를 만든다. 이 제거는 AST 기반이라 실행 의미가 같다. 그래서 DEV·STG에서 검증한 코드와 PROD에 나가는 코드가 같다.
- 게이트
  - DEV·STG(PR): `python sdd/99_toolchain/01_automation/comment_tool.py check services` → 한국어 docstring 누락 0
  - PROD(릴리스): `comment_tool.py strip services build/prod/services` 후 `verify-stripped build/prod/services` → 주석 0 · docstring 0. 그다음 PROD 산출물로 proof 를 다시 돌린다(동작 동일성).
- 실행 중에 `__doc__`를 읽는 코드는 쓰지 않는다. PROD에서는 값이 None이 된다.
- `build/`는 생성물이라 커밋하지 않는다(`.gitignore`).
