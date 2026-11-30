---
name: smoke
description: Run read-only smoke checks (GET /healthz and one /chat/stream request) against a deployed chat-api URL or localhost. Use when the user says smoke, 스모크, 배포 확인, 헬스체크, or after a deploy/slot swap/rollback.
argument-hint: "<base-url>  (e.g. https://app-realfield-dev.azurewebsites.net or http://localhost:8000)"
allowed-tools: Bash(curl *), Read, Grep
disallowed-tools: Write, Edit, NotebookEdit
disable-model-invocation: false
---

# /smoke — 배포 스모크 검사 (1-2 S7)

대상: `$ARGUMENTS` (비어 있으면 사용자에게 base URL을 묻는다. 추측하지 않는다).

## 절차
1. `curl -s -o /dev/null -w "%{http_code} %{time_total}\n" $ARGUMENTS/healthz` → `200`이고 1초 이내인지 확인(AC-5).
2. `curl -s -N -m 10 -X POST -H "Content-Type: application/json" -d '{"message":"강남구 2025-06 실거래 요약"}' $ARGUMENTS/chat/stream`
   → 첫 `event: token`이 나오는지, 마지막에 `event: final`이 오는지 확인(AC-1).
3. 결과를 아래 표로만 보고한다. 실패하면 원인 후보(슬롯 미스왑, MI ACR pull 실패, 환경변수 누락)를 제시한다.

| check | expected | actual | result |
|---|---|---|---|
| GET /healthz | 200, < 1s | | |
| POST /chat/stream | token → final | | |

## 금지
- 파일 수정, 배포·스왑·롤백 명령 실행. `allowed-tools`는 curl·Read·Grep을 **사전 승인**할 뿐 다른 툴을 막지 않는다 → 막는 것은 `disallowed-tools`(Write·Edit 제외)와 settings.json의 deny·hooks다.
- 결과를 `sdd/05_operate`에 기록하는 것은 사용자가 요청할 때만.
