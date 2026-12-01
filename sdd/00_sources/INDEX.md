# 00_sources — INDEX

요구사항 원문(raw). **손대지 않는다.** 해석은 [analysis.md](analysis.md)에만 쓰고, 정제 결과는 01_planning으로 보낸다.

| 원문 | 출처 | 날짜 | 라이선스·취급 |
|---|---|---|---|
| `ppt/RFC_발표자료_원문.md`(비공개 — 공개 저장소 미포함) | `RFQ/RFC_챗봇_발표자료_Martin Kim.pptx` 68장 텍스트·발표자 노트 기계 추출 | 2026-11-28 | 사내 자료 |
| `rfq/부동산_하이브리드RAG_검토.md`(비공개 — 공개 저장소 미포함) | RFQ 보고서 — 출처 판정(D1 승인)·API·정규화·참조 구현 알고리즘 | 2026-11-22 | 사내 자료 |
| `rfq/실거래가_API_수집_검증보고서.md`(비공개 — 공개 저장소 미포함) | RFQ 보고서 MOLIT-1 — 오류 코드표·호출 통제 | 2026-11 | 사내 자료 |
| `rfq/부동산RAG_기초자료_임포트_보고서.md`(비공개 — 공개 저장소 미포함) | RFQ 보고서 SEED-1 — 기초 자료 적재·우선순위 | 2026-11 | 사내 자료 |
| `rfq/서비스챗봇_부동산RAG_연동_정확도_검증보고서.md`(비공개 — 공개 저장소 미포함) | RFQ 보고서 — 리테일 챗봇 연동 정확도(미연동) | 2026-11 | 사내 자료 |
| [reference/sgg_codes.csv](reference/sgg_codes.csv) | 참조 구현 `D:\ncentinal\산출물\rfc-collector\data\sgg_codes.csv` — 시군구 코드 269행 | 2026-11 | 공공 행정구역 코드(확인 필요: 원 출처 표기) |
| [reference/lawd_sgg.csv](reference/lawd_sgg.csv) | `C:\dev\웹크롤링에이전트\ea-intel-agent\infra\data\lawd_sgg.csv` — 시군구 코드 269행 + 상위시·일반구·생성일자(sgg_codes.csv와 코드·이름 일치) | 2026-11-28 | 공공 행정구역 코드 |

- 개발 프롬프트·PPT 대조: `C:\dev\RFC-chatbot\prompt\` (01 대조표 · 02 프롬프트 · 03 대조 결과)

> 공개 저장소 전환(2026-12-01): 원문 보존 규칙의 예외로, 개인정보만 마스킹했다 — 발표자 이름·개인 GitHub 계정 → `Martin Kim`. 그 밖의 원문 내용은 바꾸지 않았다.
> 고객 자료 제외(2026-12-01 결정): RFQ 보고서(`rfq/`)와 PPT 원문(`ppt/`)은 고객 자료라 공개 저장소에 올리지 않는다 — 이력 전체에서 제외했고 `.gitignore` 로 막는다. 원본은 프로젝트 담당자의 로컬에만 있다. 다른 문서의 `00_sources/rfq/…`·`00_sources/ppt/…` 언급은 그 로컬 원본을 가리킨다.
