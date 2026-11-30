# guard_feature_spec — 가드레일 L0~L6·구조화 에러 (GUARD)

> 출처: PPT 7·13·19·21·57장 · 계획: `02_plan/01_feature/guard_todos.md`
> 신뢰는 모델이 아니라 결정적 장치로 지킨다. 막을 때는 이유와 복구 방법을 돌려준다.

## Acceptance Criteria (EARS)

- **AC-26** (Unwanted) RFC-F008 If the input exceeds 4,000 characters, then the input guard shall reject it with code guardrail_blocked and rule GR-01. (pending: T8 — 슬라이스 S3)
- **AC-27** (Unwanted) RFC-F008 If the input matches a prompt-injection pattern, then the input guard shall block 100% of the red-team injection set with rule GR-02. (pending: T8 — 슬라이스 S3)
- **AC-28** (Event) RFC-F008 When the input contains a phone number, e-mail or resident registration number, the input guard shall mask 100% of them before the model call (GR-03). (pending: T8 — 슬라이스 S3)
- **AC-29** (Unwanted) RFC-F008 If a tool argument contains a SQL statement other than 1 SELECT, then the tool guard shall block it with rule GR-09. (pending: T8 — 슬라이스 S3)
- **AC-30** (Unwanted) RFC-F008 If a final answer has 0 citations, then the output guard shall re-search 1 time and then abstain with no_evidence (GR-11). (pending: T8 — 슬라이스 S3)
- **AC-31** (Ubiquitous) RFC-F008 The guard shall return blocked results as a structured error with 6 fields: code, rule, layer, retryable, hint and trace_id. (pending: T8 — 슬라이스 S3)

## Out of scope
- 콘텐츠 필터 분류기 모델 자체의 학습
