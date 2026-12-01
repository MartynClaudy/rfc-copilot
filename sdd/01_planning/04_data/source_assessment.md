# 데이터 출처 판정 — 웹크롤링에이전트(ea-intel-agent) 추가 검증

| 문서 ID | 주차·단계 | 작성일 | 입력(근거) | 상태 |
|---|---|---|---|---|
| RFC-DATA-SRC-01 | P1·P2 · 데이터 출처 판정 | 2026-11-30 | `C:\dev\웹크롤링에이전트`(ea-intel-agent `6db350a` 2026-11-28) · PPT 27·33·38장 · D1 판정(`00_sources/rfq/부동산_하이브리드RAG_검토.md`) · 대상 사이트 robots.txt·공공누리 표시 실측 | 결정 |

> 원칙(PPT 27·33장, D1 승인): RAG 근거 저장소에는 **저장·가공·AI 입력이 허용된 데이터만** 넣고, 검색 결과·크롤링 데이터는 넣지 않습니다. 이 문서는 그 원칙을 웹크롤링에이전트에 적용한 결과입니다. 법률 자문은 아니며, 운영 전 법무 검토를 받습니다.
> 출처 등록 규칙은 코드 `services/common/sources.py`(`ALLOWED_SOURCES` 레지스트리)에 같은 내용으로 강제합니다.

## 결론

**조건부 PASS.** 판단은 크롤러 시스템과 폴더 안 데이터로 나뉩니다.

- **수집 도구로는 쓸 수 있습니다.** 크롤러(ea-intel-agent)의 수집 방식을 PPT 33장 ② "공공 서술 문서" 경로의 수집기로 씁니다. robots.txt 준수, SSRF 차단, 도메인 간격 통제는 이미 구현되어 있습니다. 대상은 지금 **정책브리핑(korea.kr) 보도자료 중 공공누리 제1유형 문서**만입니다.
- **폴더 안의 수집 데이터는 쓸 수 없습니다.** 크롤링 CSV는 부동산과 관계없는 시험 데이터이고, 크롤러 DB에 쌓인 문서에는 라이선스 기록이 없습니다.
- **참조 자료 1종은 채택합니다.** 시군구 코드표 `lawd_sgg.csv`(269행)는 이미 보존한 코드표와 코드·이름이 모두 같고, 생성일자·일반구 정보가 더 있습니다.

## 실행한 명령

```bash
# 1) 인벤토리 — .env·.env.azure 는 열지 않음
find /c/dev/웹크롤링에이전트 -maxdepth 2 ; find … -iname '*.csv' -size +1k
# 2) 크롤러 준법 통제 확인
backend/app/crawler/policy.py · docs/02_분석/03_수집대상_및_법적검토.md · 04_정기수집_주제확장_검토서_부동산.md · backend/app/models.py
# 3) 대상 사이트 robots.txt 실측 (2026-11-30)
curl -s https://{www.molit.go.kr,www.korea.kr,www.reb.or.kr,www.fsc.go.kr,www.law.go.kr}/robots.txt
# 4) 공공누리 표시 실측 — 보도자료 목록 → 샘플 1건 본문
curl -s https://www.korea.kr/briefing/pressReleaseList.do ; …/pressReleaseView.do?newsId=156791603
curl -s https://www.fsc.go.kr/no010101 ; …/no010101/88269
# 5) 코드표 대조
python: lawd_sgg.csv(269) ↔ sgg_codes.csv(269) 코드·이름 비교
```

## 결과

### 1. 폴더 자산별 판정 (MECE: 수집 도구 / 수집된 데이터 / 참조 자료)

| 구분 | 자산 | 기준 | 실측 | 판정 |
|---|---|---|---|---|
| 수집 도구 | ea-intel-agent 크롤러(`crawler/policy.py`) | robots.txt 준수·SSRF 차단·도메인 간격 | robots 강제(RFC 9309: 5xx·리다이렉트 초과 = 전체 금지), 사설 IP 차단, 도메인 최소 간격 2초·Crawl-delay, Redis 공유 레이트 | **PASS(조건부)** |
| 수집 도구 | 도메인 허용목록 `CRAWLER_ALLOWED_DOMAINS` | 허용 출처만 | 기본값이 빈 문자열이고, **비어 있으면 전체 허용** | **보완 필요** → RFC 수집기는 허용목록을 비우지 못하게 함 |
| 수집 도구 | 문서 모델 `Document` | 출처별 라이선스 기록(PPT 38장 license 메타) | `topic`·`body_source`·`content_hash`는 있지만 **license 필드 없음** | **보완 필요** → 카드 메타 `license` 필수 |
| 수집 도구 | 본문·첨부 수집(FR-47·48: HTML·HWPX·PDF) | 개인정보 최소 수집 | 보도자료 샘플 페이지에 전화번호 2건·이메일 1건(문의처·바닥글) | **보완 필요** → 색인 전 PII 마스킹(GR-03 규칙 재사용) |
| 수집된 데이터 | `대외협력과제영상/crawl_…_20261127_023915.csv` | 부동산 관련·허용 출처 | 8행, `quotes.toscrape.com` 인용구(크롤링 연습용 사이트) | **불가**(부동산 무관 시험 데이터) |
| 수집된 데이터 | `대외협력과제영상/대외협력과제영상.txt` | 데이터 여부 | YouTube 링크 1줄 | **해당 없음** |
| 수집된 데이터 | 크롤러 DB 문서(연동 검증보고서 기준 korea.kr 60건·quotes 56건) | 문서별 라이선스 확인 가능 | 파일로 없음(PostgreSQL), license 기록 없음 | **불가(이관 금지)** → RFC 수집기로 다시 수집하며 license 기록 |
| 참조 자료 | `ea-intel-agent/infra/data/lawd_sgg.csv` | 코드 정합 | 269행, `sgg_codes.csv`와 코드 차집합 0·이름 차이 0, 일반구 39행, 최근 신설(인천 영종·서해·검단구 2026-06-30) 포함 | **PASS** → `00_sources/reference/`에 보존 |
| 참조 자료 | `ea-intel-agent/backend/app/official/molit.py` | 최신 오류 코드표 | 이 사본에는 MOLIT-1 변경(ERROR_CODES·일일 예산)이 없음 | **불가** → `D:\ncentinal\.worktrees\ea-molit` 판을 기준으로 유지 |

### 2. 크롤러로 수집할 후보 사이트 판정

| 사이트 | robots.txt(실측) | 공공누리 표시(실측) | 다른 경로 | 판정 |
|---|---|---|---|---|
| 정책브리핑 `www.korea.kr` 보도자료 | `User-Agent: *` · `Allow: /` | 샘플 1건에 **제1유형(출처표시)** 표시와 기계 판독 표식 `open_type_01` | — | **사용(조건부)**: 문서마다 제1유형일 때만 색인 |
| 국토교통부 `www.molit.go.kr` | `/robots.txt`가 **307을 반복** → 크롤러 정책상 전체 금지 | 확인 불가 | 국토부 보도자료는 정책브리핑에도 실림 | **크롤링 불가** → korea.kr 경유 |
| 한국부동산원 `www.reb.or.kr` | `/r-one/statistics/` 등 Disallow | 확인 안 함 | R-ONE 통계 Open API(D8 승인 대기 — 키 없는 호출은 샘플 모드, `07_integration` §2.1) | **크롤링 불가**(통계) / 보고서 본문은 보류 |
| 금융위원회 `www.fsc.go.kr` | `User-agent: *` · `Allow: /` | 목록·샘플 본문에 **유형 표시 없음**(kogl 사이트 링크만) | — | **보류**: 유형 확인 전에는 색인 금지 |
| 국가법령정보 `www.law.go.kr` | `Allow: /` | 법령 본문은 저작권 보호 대상이 아님(저작권법 제7조, PPT 33장) | 국가법령정보 Open API(PPT 37장) | **크롤링 대신 API**(P2-S4) |
| 포털 뉴스·네이버 부동산·한방 | — | — | — | **불가**(D1·PPT 27장) |

### 3. RFC에 적용한 규칙

| # | 규칙 | 적용 위치 |
|---|---|---|
| 1 | `ALLOWED_SOURCES`에 `korea_kr_press` 추가. 도메인 `www.korea.kr`, 경로 `/briefing/pressReleaseView.do`, 공공누리 제1유형만 허용 | `services/common/sources.py` |
| 2 | 공공누리 유형을 문서마다 HTML에서 판독(`open_type_0N` 또는 "공공누리 제N유형"). 판독 실패 = 색인 거부(조용히 넘기지 않고 사유 반환) | 같은 모듈 `detect_kogl_type` |
| 3 | 거부 출처를 명시 등록(molit 웹·reb 통계·fsc 보도자료·포털·크롤링 시험 데이터). 거부 사유를 그대로 돌려줌 | 같은 모듈 `DENIED_SOURCES` |
| 4 | 허용목록이 비어 있으면 전체 허용하는 크롤러 기본값은 쓰지 않음. 레지스트리에 없는 출처는 거부 | `admit()` |
| 5 | 서술 문서 카드: 절 단위 300~500자, 앞뒤 1문장 겹침, 메타 `source · doc_type=press · period(발행일) · fetched_at · license=KOGL-1 · url` | 프롬프트 P4-S7 |
| 6 | 색인 전 PII 마스킹(문의처 전화·이메일·담당자명) | 프롬프트 P4-S7 · GR-03 |
| 7 | 서술 문서에서 숫자를 답변에 쓰지 않음(설명용). 수치는 `deal_facts`만(ADR-104) | 기존 규칙 유지 |

## 실패·재시도 기록

| 회차 | 내용 | 원인 | 조치 |
|---|---|---|---|
| 1 | `www.molit.go.kr/robots.txt`가 307을 반복해 내용을 읽지 못함 | 서버의 봇 차단 또는 리다이렉트 정책으로 추정 | 크롤러 정책(리다이렉트 5회 초과 = 전체 금지)대로 크롤링 불가로 판정, korea.kr 경유로 대체 |
| 2 | `www.r-one.co.kr` 접속 실패(000) | 도메인이 운영되지 않거나 접속 차단 | R-ONE은 Open API(D8)로만 사용 |

## 남은 확인

- 공공누리 유형 판정은 **korea.kr 샘플 1건**에서 확인했습니다. 보도자료마다 유형이 다를 수 있으므로 문서 단위로 판독하도록 코드에서 강제합니다(제1유형이 아니면 거부).
- 정책브리핑 이용 정책(약관) 원문은 읽지 않았습니다. robots.txt와 문서별 공공누리 표시를 근거로 판정했습니다 → 운영 전 법무 확인.
- 이 판정은 PPT 40장의 결정 요청 "벡터 출처 확장 승인(보도자료)" 중 **korea.kr 제1유형 보도자료에 한한 사용자 요청(2026-11-30)** 으로 적용했습니다. 법령·사내 FAQ 확장은 여전히 미결정입니다.
- `C:\dev\RFC-chatbot\웹크롤링에이전트` 사본에는 경기부동산포털 실거래가 CSV가 있지만 이번 검증 대상(`C:\dev\웹크롤링에이전트`)에는 없습니다. 이 CSV는 SEED-1 기초 자료 판정(결정 로그)에서 따로 다룹니다.
