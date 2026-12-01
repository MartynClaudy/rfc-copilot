# facts_feature_spec — 정형 수치 조회·답변 검증·응답 정책 (FACTS)

> 출처: PPT 25·29·31·36·37장, ADR-104(숫자 경로 분리) · 계획: `02_plan/01_feature/facts_todos.md`
> 답변에 들어가는 숫자의 유일한 원천은 deal_facts 이다.

## Acceptance Criteria (EARS)

- **AC-11** (Event) RFC-F019 When deal_facts is called with lawd_cd, ym_from, ym_to, kind and an area range, the store shall return median_won, count, max_won, min_won and cancelled_count computed with 0 cancelled deals included.
- **AC-12** (Event) RFC-F019 When no deal matches the conditions, deal_facts shall return count 0 and no_data true instead of raising an error.
- **AC-13** (Ubiquitous) RFC-F019 The facts store shall run only parameterized SELECT statements with a LIMIT of 200 rows or fewer.
- **AC-14** (Unwanted) RFC-F019 If a draft answer contains any amount or count that differs from the deal_facts result, then verify_answer shall fail with at least 1 mismatch (number match rate 100% required).
- **AC-15** (Unwanted) RFC-F019 If a draft answer containing numbers has no source line or no base month, then verify_answer shall fail (citation rate 100% required).
- **AC-16** (Ubiquitous) RFC-F019 The formatter shall render 825000000 won as "8억 2,500만 원" with 0 rounding loss.
- **AC-17** (Event) RFC-F019 When deal_facts returns count 0 and the lookback of AC-64 finds no deal within 24 months, the answer policy shall reply "해당 조건의 거래 데이터가 없습니다" and propose at least 1 relaxed condition without any estimated number. (개정 2026-12-01 — 결정 X13)
- **AC-18** (Ubiquitous) RFC-F019 The answer policy shall append the 30-day reporting-delay notice to 100% of price answers.
- **AC-19** (Unwanted) RFC-F019 If the user asks for investment advice or a future price prediction, then the answer policy shall refuse with 0 predicted numbers.
- **AC-64** (Event) RFC-F019 When deal_facts returns count 0 for the requested window, the agent shall call deal_lookback, which searches backwards month by month from the month before the window for up to 24 months and returns the deal_facts of the latest month with at least 1 deal for the same region, legal-dong, area range and kind.
- **AC-65** (Unwanted) RFC-F019 If a month in the lookback range has not been collected, then deal_lookback shall call the official API for that month at most once, record it as collected, and stop at 24 API months, at the daily budget or at a stop code, reporting months_searched and api_calls.
- **AC-66** (Ubiquitous) RFC-F019 The lookback answer shall state that the requested window had 0 deals and then give the count, median, min and max of the latest month with its base month, with 100% of the numbers equal to that month's deal_facts and 0 individual deals shown.

## Out of scope
- 검색 카드(문서) 문장에서 숫자를 추출해 답변에 쓰는 것
