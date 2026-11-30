# RealField Copilot(RFC) — 팀 규칙 (project CLAUDE.md)

> 근거로 답하는 부동산 챗봇. 이 파일은 **권고**다. 반드시 지켜야 하는 것은
> `.claude/settings.json`의 permissions·hooks가 **강제**한다("보장하려면 hooks/deny, 권하려면 CLAUDE.md").
> 개발 순서·프롬프트: `C:\dev\RFC-chatbot\prompt\02_RFC_SDD_개발_프롬프트.md` (P0~P8)

## 출력 언어·인코딩 (기본값)
- 기본 출력은 **한국어**다: 응답·중간 메모·문서·주석·커밋 본문. 식별자·명령·경로·오류 코드는 영문 그대로. 상세: `.claude/rules/output-language.md`
- 파일은 UTF-8(BOM 없음)·LF. 콘솔은 UTF-8(`settings.json` env + `use_utf8_console()`). 한글을 `\uXXXX`로 이스케이프해 출력하지 않는다.

## 환경별 주석 · 화면 캡처 검증 (기본값)
- DEV·STG: 모든 소스에 한국어 docstring(모듈·공개 클래스·공개 함수) — `comment_tool.py check`. PROD: 소스는 그대로 두고 릴리스 빌드가 주석·docstring을 제거한 `build/prod/`만 배포 — `comment_tool.py strip` → `verify-stripped`. 상세: `.claude/rules/comments-by-env.md`
- 기능 테스트·프로세스 검증: 단계마다 화면 캡처 → **Claude Code가 캡처를 직접 열어 읽고** 기대값과 대조 → `sdd/04_verify/evidence/<시나리오ID>/`(캡처 + review.md) 산출물. 스킬 `/capture-verify`, 판정 `evidence_lint.py`. 상세: `.claude/rules/capture-evidence.md`

## 서비스 원칙 (PPT 3·43장)
1. 근거가 있을 때만 답한다. 근거가 없으면 기권하고, 2회 연속이면 상담원에게 넘긴다(GR-19).
2. 답변의 숫자는 정형 저장소 SQL(`deal_facts`) 값만 쓴다. 검색 문서·카드에서 숫자를 뽑지 않는다(ADR-104).
3. 위험한 일(권한 확대·배포·삭제·인프라 변경)은 사람이 승인한다(A1~A6).

## 작업 방식 (SDD)
- 모든 개발 요청은 `sdd/01_planning`부터 읽는다. 구현이 명세와 다르면(drift) 코드보다 **명세 갱신을 먼저 제안**하고 사람 승인을 기다린다.
- 순서: `00_sources → 01_planning → 02_plan → 03_build → 04_verify → 05_operate`. 정책 정본은 `sdd/99_toolchain/02_policies`.
- AC ID(`AC-n`)는 저장소 전체에서 유일하고 EARS 문장 ID와 1:1. 각 AC 행에 기능 코드 `RFC-Fnnn`을 병기한다. 테스트 함수 이름은 `test_acN_…`.
- 완료 주장은 증거와 함께: `python proof/run_proof.py`(→ `tmp/proof-results.json`)와 `python sdd/99_toolchain/01_automation/trace_lint.py`. 증거 없는 "다 됐습니다" 금지.
- 문서는 current-state overwrite. 날짜·버전 사본 파일 금지(Final-Only Rule). `docs/` 병렬 트리 금지.
- `sdd/00_sources/`는 원문 보존 — 수정하지 않는다.
- 회귀 범위는 4분면(direct·upstream·downstream·shared)으로 `04_verify`에 기록한다.

## 데이터·약관
- 색인·RAG 입력은 `ALLOWED_SOURCES`(국토부 실거래가 매매·전월세, 한국부동산원 R-ONE + 승인된 확장 출처)만. 네이버 검색 결과·네이버 부동산·한방 데이터는 넣지 않는다.
- 정합 규칙(금액 만원→원 정수, ㎡/3.305785 평, 해제·토지임대부 제외, 지역코드)은 `services/common` 한 곳에만 둔다.
- 실거래가 오류 코드는 `sdd/01_planning/07_integration` 표를 따른다(22 = 일 한도 → 수집 중단, 재시도 아님).

## 아키텍처 작업
- 다중 대안·다파일 변경은 plan mode로 시작한다. 결정은 사람이 하고 ADR(결정·근거·기각 대안·결과)로 남긴다.
- 멀티에이전트는 지역 비교 보고서에만 쓴다(ADR-103). 나머지는 단일 툴 루프.

## 코드 규칙
- Python 3.12. 로컬 코드는 표준 라이브러리 + pytest만(운영 어댑터는 별도 모듈).
- 외부 호출은 재시도(지수 백오프·지터)·타임아웃. 실패는 구조화 에러 `{code, message, retryable, hint, trace_id}`로, **빈 결과와 접근 실패를 구분**한다.
- 시간·난수·네트워크·모델은 주입 가능하게(테스트 결정성). 시험은 `FakeModel` 사용.
- 코드 주석·docstring 설명은 한국어, 식별자는 영문.

## 보안·비용
- 시크릿은 환경변수/Key Vault만. `.env*`는 읽지 않는다(settings deny). `.mcp.json`은 `${ENV}` 확장만.
- `serviceKey`가 든 요청 URL을 로그·예외 메시지에 남기지 않는다. 키는 앞 4자 + `****`로만 표시.
- Azure 리소스에는 `team`·`week`·`owner` 태그 필수. what-if 전에는 리소스를 만들지 않는다.
- DB는 읽기 전용 계정(`rfc_reader`)으로 접속한다. DDL·DML은 마이그레이션 파일 + 사람 승인으로만.

## 역할 에이전트
- `@architect` 설계 정본·SBOM · `@data-dev` 원천·수집 · `@db-dev` 스키마·정합 규칙(services/common) · `@ai-dev` RAG·가드레일·런타임 · `@backend-dev` API·채널 · `@infra-dev` IaC·CI/CD·운영 · `@test-dev` 시험·평가·검증 · `@sec-reviewer` 보안·라이선스 검토(읽기 전용).
- 파일마다 소유 역할은 정확히 1개다(정본 `sdd/01_planning/03_architecture/sbom_inventory.json` roles.owns, 최장 접두사). 소유 밖 파일은 고치지 말고 변경 요청으로 돌려준다. 새 의존성·모델·데이터 원천은 SBOM 등록 후 쓴다(`sbom.py check`).
- 서브에이전트는 이 대화를 상속하지 않는다 → 위임 시 관련 findings·파일 경로·AC를 프롬프트에 명시한다.
