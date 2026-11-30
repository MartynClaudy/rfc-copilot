# 정책브리핑 보도자료 픽스처(시험용 가상 데이터)

정책브리핑 보도자료 페이지의 **구조**(제목 `div.view_title > h1`, 발행일 `div.info > span`, 본문 `div.view_cont`, 공공누리 표시)를 흉내 낸 가상 문서다. 내용은 실제 정부 발표가 아니며 제목에 `[시험용 가상]`을 붙였다. 실제 페이지는 본문이 문서 뷰어 iframe 이라 운영 수집에서는 본문을 한 번 더 받아야 한다(웹크롤링에이전트 detail.py·attachments.py 방식 이식 — 남은 일).

| 파일 | URL(가상 newsId) | 공공누리 | 기대 |
|---|---|---|---|
| press_kogl1_jeonse.html | `https://www.korea.kr/briefing/pressReleaseView.do?newsId=900000001` | 제1유형 | 색인(전세사기 예방 — 문의처 전화·이메일은 마스킹) |
| press_kogl1_dsr.html | `…newsId=900000002` | 제1유형 | 색인(DSR) |
| press_kogl4_sample.html | `…newsId=900000003` | 제4유형 | 거부(제1유형만 허용) |
| press_nomark_sample.html | `…newsId=900000004` | 표시 없음 | 거부(유형 판독 실패) |
