# 01_planning/01_feature

기능 명세(EARS AC). 한 도메인 = `<domain>_feature_spec.md` 1개. AC-n 은 저장소 전체에서 유일, 행마다 RFC-Fnnn 병기.

| spec | 범위 | AC |
|---|---|---|
| [ingest_feature_spec.md](ingest_feature_spec.md) | 수집·정규화·출처 판정 | AC-1~10 |
| [facts_feature_spec.md](facts_feature_spec.md) | 정형 수치·답변 검증·응답 정책 · 0건 시 마지막 거래 역산(X13) | AC-11~19 · AC-64~66 |
| [retrieval_feature_spec.md](retrieval_feature_spec.md) | 하이브리드 검색 | AC-20~25 |
| [guard_feature_spec.md](guard_feature_spec.md) | 가드레일·구조화 에러 | AC-26~31 |
| [chat_feature_spec.md](chat_feature_spec.md) | 대화 런타임·chat-api·화면 · 구 단위 시세 질문(X13) | AC-32~43 · AC-49~53 · AC-67 |
| [delivery_feature_spec.md](delivery_feature_spec.md) | 레지스트리·릴리스·보고서·PROD 빌드 | AC-44~48 |
| [stats_feature_spec.md](stats_feature_spec.md) | R-ONE 아파트 가격 지수 정형 조회·답변(초안, 결정 X12 승인 대기) | AC-54~63(pending) |

EARS lint: `python sdd/99_toolchain/01_automation/doc_lint.py ears sdd/01_planning/01_feature/*_feature_spec.md --min 40 --all-patterns`
