---
name: capture-verify
description: 기능 테스트·프로세스 검증 시나리오를 실행하며 단계마다 화면을 캡처하고, 캡처 이미지를 직접 읽어 기대값과 대조한 결과를 sdd/04_verify/evidence/<시나리오ID>/review.md 산출물로 남긴다.
argument-hint: "<시나리오ID> [대상 URL]"
---

# /capture-verify — 화면 캡처 기반 검증 산출물 만들기

규칙 정본: `.claude/rules/capture-evidence.md`. 시나리오 정의: `sdd/01_planning/10_test/README.md`의 시나리오 표.

## 절차

1. **시나리오 확인**: `$ARGUMENTS`의 시나리오ID로 10_test 시나리오 표에서 단계·기대값을 읽는다. 기대 수치가 있으면 `deal_facts` 시험 픽스처에서 기대값을 먼저 계산해 둔다.
2. **대상 준비**: 로컬 서버(`python -m services.api.server`, 시험 모드 FakeModel)나 DEV/STG URL을 연다. PROD는 이 스킬로 조작하지 않는다(조회 캡처만, 사람 승인 후).
3. **단계 실행·캡처**: 단계마다 화면 상태를 만든 뒤 캡처를 `sdd/04_verify/evidence/<ID>/NN_<단계>.png`로 저장한다.
   - 내장 브라우저: `mcp__Claude_Browser__navigate` → 조작 → `mcp__Claude_Browser__computer`(screenshot). 파일 저장이 필요하면 Playwright 스크립트를 쓴다.
   - Playwright: `page.screenshot(path="sdd/04_verify/evidence/<ID>/01_질문입력.png", full_page=True)`
4. **캡처 판독(필수)**: 저장한 이미지를 **Read 도구로 직접 열어** 화면에 보이는 문구·숫자·출처 표시를 읽는다. 읽은 내용을 그대로 옮기고, 읽을 수 없으면 `판독 불가`로 적는다.
5. **대조·판정**: 읽은 내용을 기대값과 비교해 단계별로 PASS·FAIL·판독 불가를 정한다. 숫자는 한 자리라도 다르면 FAIL.
6. **산출물 작성**: 템플릿 `sdd/99_toolchain/03_templates/capture_review.md`를 복사해 `review.md`를 채운다.
7. **게이트**: `python sdd/99_toolchain/01_automation/evidence_lint.py` 가 PASS일 때만 완료로 보고한다.

## 금지

- 캡처를 열어 보지 않고 review.md를 쓰는 것
- 기대값을 '화면에서 읽은 내용' 칸에 복사하는 것
- 실제 개인정보·키가 보이는 캡처를 커밋하는 것
