# stats_feature_spec — R-ONE 아파트 가격 지수 정형 조회·답변 (STATS)

> 출처: PPT 25장(실거래가·R-ONE 통계를 지역·월 단위 요약으로), PPT 27장 외부 R-ONE 통계 Open API, ADR-104(숫자 경로 분리)
> 근거 실측: `07_integration/README.md` §2.1(2026-12-01 — `A_2024_00045` "(월) 매매가격지수_아파트", 강남구 2026-10 = 96.73) · 데이터 계약 `04_data/stat_facts_contract.md`
> 상태: **초안(승인 대기, 결정 X12)** — 구현 전이라 모든 AC 가 pending 이다. 지수·변동률도 숫자이므로 deal_facts 와 같은 규칙(정형 저장소 SQL 값만)을 따른다.

## 설계 요약

```
R-ONE Open API ──(rone 수집기: 키 마스킹·JSON 본문 해석·코드 분류)──> stat_facts(SQL) ──> stat_facts 도구 ──> 답변(지수·기준시점·출처·기준월)
      │                                                     │                                    └─ verify_answer(지수 숫자 대조)
      └─ 원본 보관 raw/{batch_id}/                          └─ 통계 카드(검색 색인 — 문장 설명용, 숫자 근거 아님)
```

- 시세 질문(얼마에 거래됐나)은 그대로 `deal_facts`, 추세 질문(지수·동향·올랐나·내렸나)은 `stat_facts` 를 부른다. 둘 다 나오면 숫자마다 출처를 따로 붙인다.
- 지수를 원(₩) 가격으로 바꾸지 않는다. 미래 방향(오를까·내릴까)은 기존 GR-04(AC-19)로 거절한다.

## Acceptance Criteria (EARS)

- **AC-54** (Event) RFC-F020 When the R-ONE collector syncs a statistic table for a month range, the store shall keep exactly 1 stat_facts row per (statbl_id, cls_id, ym) with value, unit, cls_fullnm, batch_id and fetched_at, with 0 duplicate natural keys. (pending: 구현 전 — 결정 X12 승인 후)
- **AC-55** (Unwanted) RFC-F020 If R-ONE returns INFO-200, then the collector shall record an empty result with no_data true and shall count 0 access failures for that request. (pending: 구현 전 — 결정 X12 승인 후)
- **AC-56** (Unwanted) RFC-F020 If R-ONE returns ERROR-290, then the collector shall stop the whole sync with 0 retries and report the masked key only. (pending: 구현 전 — 결정 X12 승인 후)
- **AC-57** (Ubiquitous) RFC-F020 The R-ONE collector shall parse every response body as JSON regardless of Content-Type and shall write 0 KEY values or request URLs into logs, errors or raw files. (pending: 구현 전 — 결정 X12 승인 후)
- **AC-58** (Event) RFC-F020 When an R-ONE class full name is mapped, the mapper shall assign the 5-digit region_code from lawd_sgg.csv using the sido prefix and sgg name for 100% of the 25 Seoul districts, and shall quarantine every unmapped or ambiguous class. (pending: 구현 전 — 결정 X12 승인 후)
- **AC-59** (Event) RFC-F020 When stat_facts is called with region_code, stat_key and a month range, the store shall return the monthly values, the latest month, the base-period note and the month-over-month change computed from stored values, with 0 values taken from documents. (pending: 구현 전 — 결정 X12 승인 후)
- **AC-60** (Unwanted) RFC-F020 If a draft answer contains an index value or a change rate that differs from the stat_facts result, then verify_answer shall fail with at least 1 mismatch (number match rate 100% required). (pending: 구현 전 — 결정 X12 승인 후)
- **AC-61** (Ubiquitous) RFC-F020 The answer policy shall label 100% of index answers with the base period, the source "한국부동산원 R-ONE", the base month and the fetched date, and shall convert 0 index values into won prices. (pending: 구현 전 — 결정 X12 승인 후)
- **AC-62** (State) RFC-F020 While the latest stored month is more than 2 months older than today, the answer policy shall add a freshness notice to 100% of index answers and the collector health shall report stale. (pending: 구현 전 — 결정 X12 승인 후)
- **AC-63** (Optional) RFC-F020 Where the R-ONE source is disabled or has no key, stat_facts shall return no_data with reason source_disabled and the agent shall answer with deal_facts only. (pending: 구현 전 — 결정 X12 승인 후)

## 도구 계약(구현 시 `services/agent/tools.schema.json` 에 추가)

| 항목 | 값 |
|---|---|
| 이름 | `stat_facts` |
| 입력 | `region_code`(5자리, 또는 `nation`·시도 2자리) · `stat_key`(`apt_trade_index` — 처음엔 이것 하나) · `ym_from` · `ym_to`(YYYYMM, 기본 최근 6개월) |
| 출력 | `values[{ym, value}]` · `latest{ym, value}` · `mom_change_pct`(직전 달 대비, 소수 둘째 자리) · `base_note` · `unit` · `source` · `base_month` · `fetched_at` · `batch_ids` · `no_data` · `reason` |
| SQL | 매개변수 SELECT + LIMIT ≤ 200(AC-13 과 같은 규칙) |

## 답변 원칙(예시 — 구현 시 policy 문장으로)

- "서울 강남구 아파트 매매가격지수는 2026년 10월 96.73으로 전월(98.50)보다 1.79% 내렸습니다(기준 2026년 6월=100). 출처: 한국부동산원 R-ONE, 기준월 2026년 10월, 조회일 2026-12-01" — 숫자는 모두 `stat_facts` 출력과 같아야 한다(AC-60).
- 지수는 가격이 아니다 → "몇 억 원" 으로 바꾸지 않는다(AC-61). 가격이 궁금하면 `deal_facts` 로 실거래를 따로 답한다.

## 열린 결정(X12 — 사람 승인 필요)

| 항목 | 기본안 | 이유 |
|---|---|---|
| 첫 통계표 | `A_2024_00045` (월) 매매가격지수_아파트 하나 | 실측 확인됨. 전세가격지수 등은 다음 |
| 지역 범위 | 전국 · 서울 · 서울 25개 구 | 실거래 수집 범위(D6)와 맞춤 |
| 호출 예산 | 일 1,000회(보수값) | R-ONE 일일 한도 문서 미확인 |
| 이용 조건 | 출처 표시 "한국부동산원 R-ONE" 고정, 약관 확인 전 DEV 만 | 약관 원문 미확인 |
| 통계 카드 | 지역·월 요약 문장 카드를 검색 색인에 추가(숫자는 설명용) | PPT 25장. 답의 숫자는 도구 값만 |

## Out of scope
- 지수로 가격을 추정·예측하는 것(GR-04)
- 통계 카드 문장에서 숫자를 뽑아 답에 쓰는 것
- 주간 지수·시세(호가) 통계 — 다음 단계에서 별도 결정
