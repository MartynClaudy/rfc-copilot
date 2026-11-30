# delivery_feature_spec — 레지스트리·릴리스·보고서·PROD 빌드 (DELIVERY)

> 출처: PPT 8·16·17·22·54·55·60장, `.claude/rules/comments-by-env.md` · 계획: `02_plan/01_feature/delivery_todos.md`

## Acceptance Criteria (EARS)

- **AC-44** (Ubiquitous) RFC-F016 The registry lint shall fail any agent entry that lacks 1 or more of the 6 required fields: id, prompt_ref, model_tier, tools, owner and eval.status. (pending: T12 — 슬라이스 S5)
- **AC-45** (Unwanted) RFC-F016 If an agent version has eval.status other than approved, then the release controller shall deploy 0 instances of it. (pending: T12 — 슬라이스 S6)
- **AC-46** (Event) RFC-F017 When a canary at 10% weight shows an error rate above 1% within 24 hours, the release controller shall roll back within 10 minutes. (pending: 슬라이스 S6)
- **AC-47** (Event) RFC-F013 When a user asks to compare N regions, the report orchestrator shall delegate with a 4-element envelope and run at most 20 region analysts concurrently. (pending: 슬라이스 S5)
- **AC-48** (Event) RFC-F015 When a PROD build is produced, the build shall contain 0 comments and 0 docstrings while behaving the same as the DEV source on the proof suite.

## Out of scope
- 실제 Azure 슬롯 스왑·카나리 실행(P7, 과금)
