# 출력 언어·인코딩 규칙 (모든 경로)

- **기본 출력 언어는 한국어다.** 사용자 응답, 진행 중 중간 메모, 문서·보고서·계획, 코드 주석·docstring 설명, 커밋 메시지 본문을 모두 한국어로 쓴다. 사용자가 다른 언어를 요청할 때만 바꾼다.
- 도구 출력·코드·로그를 영어로 오래 다룬 뒤에도 사용자에게 쓰는 문장은 한국어로 돌아온다(중간 메모가 영어로 바뀌는 것이 가장 흔한 실수다).
- 영문 그대로 두는 것: 코드 식별자, API 경로, 명령어, 설정 키, 오류 코드, 파일 경로, 커밋 접두어(`feat:`, `fix:` 등), 규격 키워드(EARS의 When/While/Where/If…then/shall).
- 텍스트 파일은 **UTF-8(BOM 없음) · LF**로 저장한다(`.gitattributes`, `.editorconfig`). 파일을 읽고 쓸 때 인코딩을 `utf-8`로 명시한다.
- 콘솔 출력은 UTF-8 한글이 기본이다. 프로젝트 설정 `env`가 `PYTHONUTF8=1`·`PYTHONIOENCODING=utf-8`·`LANG=ko_KR.UTF-8`을 고정하고, 하네스 스크립트는 `use_utf8_console()`로 표준 출력을 UTF-8로 바꾼다. 한글을 `\uXXXX`로 이스케이프해 출력하지 않는다.
- PowerShell에서 직접 실행할 때는 `[Console]::OutputEncoding = [Text.Encoding]::UTF8`을 먼저 실행한다.
- 강제 장치: `tests/test_encoding.py`가 모든 텍스트 파일이 UTF-8(BOM 없음)·LF인지, 하네스 스크립트가 한글을 이스케이프하지 않는지 proof에서 판정한다.
