# Data Contract: stat_facts (한국부동산원 R-ONE 아파트 가격 지수)

> 생산자와 소비자 사이의 약속. 답변의 지수·변동률은 이 표의 SQL 값만 쓴다(ADR-104 — 문서·카드에서 숫자를 뽑지 않는다).
> 근거: `07_integration/README.md` §2.1(2026-12-01 실제 호출 검증) · `00_sources/decision_log.md` D8 · 기능 명세 `01_feature/stats_feature_spec.md`(AC-54~63) · 상태: **승인·구현**(결정 X12, 2026-12-01)

## Owner
- 생산자: R-ONE 수집기(`services/ingest/rone.py`, 소유 data-dev) · 소비자: `stat_facts` 도구(에이전트 루프) · 통계 카드(검색 색인) · 변경 승인: db-dev(스키마·정합 규칙) + architect

## Schema
| 필드 | 타입 | nullable | 설명 | 예시 |
|---|---|---|---|---|
| statbl_id | text | no | R-ONE 통계표 ID | `A_2024_00045` |
| stat_key | text | no | 내부 이름(통계표 ID 를 직접 노출하지 않음) | `apt_trade_index` |
| cls_id | integer | no | R-ONE 분류 ID(`SttsApiTblItm.ITM_ID` = 데이터 조회 `CLS_ID`) | `530038` |
| cls_fullnm | text | no | R-ONE 분류 전체 이름(원문 그대로) | `서울>강남지역>동남권>강남구` |
| region_code | text | yes | 매핑한 5자리 법정 시군구 코드. 전국·권역은 비움(`region_level` 로 구분) | `11680` |
| region_level | text | no | `nation` · `sido` · `zone`(권역) · `sgg` | `sgg` |
| ym | text | no | 시점 YYYYMM(`WRTTIME_IDTFR_ID`) | `202610` |
| value | real | no | 지수 값(원문 그대로, 반올림하지 않고 저장) | `96.7323…` |
| unit | text | no | 단위(`UI_NM`) | `지수` |
| base_note | text | yes | 기준시점(값이 100 인 시점). 통계표 설명·데이터로 확인 | `2026년 6월=100` |
| batch_id | text | no | 수집 1회 계보 ID(원본 응답 보관 경로와 같음) | `rone-20261201-…` |
| fetched_at | text | no | 조회 시각(ISO 8601, KST) | `2026-12-01T06:10:00+09:00` |
| source | text | no | 출처 레지스트리 ID — `rone` 만 허용 | `rone` |

자연키: (`statbl_id`, `cls_id`, `ym`). 재수집은 같은 키를 덮어쓰고(upsert) 이전 값과 다르면 개정 이력(`stat_revisions`)에 남긴다 — R-ONE 은 과거 시점 값을 개정할 수 있다.

## Quality Rules
- 필수 필드 결측 0% · `value` 는 유한한 실수(> 0)
- 자연키 중복 0건
- `source` 는 `rone` 만(`ALLOWED_SOURCES` 밖이면 적재 단계에서 예외 — 조용히 건너뛰지 않음)
- 서울 25개 구 `region_code` 매핑률 100%. 매핑 실패·동명(예: 여러 시도의 `중구`) 모호는 격리하고 건수로 보고(격리율 ≤ 1% — RG-13)
- 통계표 메타데이터의 `DATA_END_YY` 는 믿지 않는다(실측: 2024 표기, 실제 2026-10 까지) — 최신 시점은 적재된 `ym` 최댓값으로 판단

## Freshness / SLA
- 월간 통계(약 1개월 지연 공표 — 2026-12-01 조회 시 최신 2026-10). 매일 1회 최근 3개월을 다시 조회(개정 반영), 새 시점이 생기면 적재
- 최신 `ym` 이 오늘 기준 2개월보다 오래되면 stale — 답변에 최신성 고지, 수집 상태 경보(AC-62)
- 호출 예산: R-ONE 일일 한도는 문서에서 확인하지 못함 → 결정 전 보수값 일 1,000회(결정 X12)

## Personal Data
- 없음(시군구 이상 집계 지수). 단지·개인 식별 정보 없음

## Change Policy
- 스키마 진화: 필드 추가는 하위호환. 삭제·타입 변경은 버전업 + 소비자(도구·카드) 동시 변경
- 새 통계표(예: 전세가격지수) 추가는 `stat_key` 를 늘리는 것으로 하고, 출처 판정(`04_data/source_assessment.md`)과 SBOM 갱신 후에만 적재
- 출처 표시·이용 조건(R-ONE Open API 약관)은 확인 전 — 결정 X12. 확인 전에는 DEV 에서만 쓴다
