# chat_feature_spec — 대화 런타임·chat-api·화면 (CHAT)

> 출처: PPT 6·12·13·19·20·59·63·65·66장 · 계획: `02_plan/01_feature/chat_todos.md` · 화면 시나리오: `10_test/README.md` §2
> 슬라이스 S1 = "개포동 30평대 요즘 매매가" 한 질문이 화면까지 끝까지 도는 범위.

## Acceptance Criteria (EARS)

- **AC-32** (Event) RFC-F001 When a user sends a price question to POST /v1/chat/stream, the chat-api shall emit the first token event within 2 seconds in local mode.
- **AC-33** (Ubiquitous) RFC-F009 The chat-api shall emit SSE events only in the order (tool_start tool_result)* token* followed by exactly 1 done or 1 error, and every done event whose answer contains an amount or a count shall carry at least 1 citation. (2026-11-30 승인 개정: 되묻기·안내처럼 숫자가 없는 답은 근거 0개 허용)
- **AC-34** (Event) RFC-F003 When the model requests the deal_facts tool, the agent loop shall append the tool result as data and the next model turn shall use it within 1 additional turn.
- **AC-35** (Unwanted) RFC-F001 If a price answer contains numbers but deal_facts was not called in that turn, then the output guard shall block it with rule GR-12.
- **AC-36** (State) RFC-F004 While the agent loop runs, the runtime shall stop with code loop_limit after 8 iterations.
- **AC-37** (Unwanted) RFC-F004 If the same tool is called with the same arguments 3 times in a row, then the runtime shall stop with code spinning.
- **AC-38** (Ubiquitous) RFC-F009 The chat-api shall answer GET /v1/healthz with HTTP 200 within 1 second.
- **AC-39** (Event) RFC-F001 When the chat page receives a done event, the page shall show the answer text and at least 1 citation with source and base month, verified from a screen capture (scenario SC-01).
- **AC-40** (Unwanted) RFC-F010 If no evidence is found 2 times in a row, then the chat agent shall escalate with code escalated and create 1 handoff ticket (GR-19).
- **AC-41** (Optional) RFC-F005 Where a request is marked sensitive, the router shall use only the self-hosted model and make 0 external fallback calls.
- **AC-42** (State) RFC-F003 While a conversation continues for 20 turns, the memory shall keep 100% of identifiers, amounts and dates from case facts in the model input.
- **AC-43** (Event) RFC-F014 When the budget reaches its cap, the router shall downgrade reasoning requests to the mid tier in 100% of cases.
- **AC-49** (Ubiquitous) RFC-F001 The chat page shall show, below the input, a guide that lists for each district (구) with stored deals its legal-dong (법정동) names and exactly 1 example question.
- **AC-50** (Event) RFC-F001 When the guide is built, 100% of its example questions shall return a deal_facts count of 1 or more, because the guide lists only legal dongs that have stored deals.
- **AC-51** (Unwanted) RFC-F001 If a legal-dong name exists in 2 or more districts and the question names no district, then the chat agent shall ask which district is meant and return 0 numbers.
- **AC-52** (Event) RFC-F011 When a user posts a valid subscription to /v1/alerts/subscriptions, the chat-api shall answer HTTP 201 with 1 subscription id, and shall answer 400 invalid_request for a region code that is not 5 digits.
- **AC-53** (Event) RFC-F011 When the latest monthly median of a subscribed district changes by the threshold percent or more against the previous month, the alert worker shall create exactly 1 alert whose before and after medians equal the deal_facts results.
- **AC-67** (Event) RFC-F001 When a price question names a district (시군구) but no legal-dong, the decomposer shall query the whole district with an empty legal-dong, and shall ask back with 0 numbers if that district name exists in 2 or more provinces without a province name.

## Out of scope
- 실제 LLM 품질 평가(정답도·근거성)는 P6 평가셋에서 판정
