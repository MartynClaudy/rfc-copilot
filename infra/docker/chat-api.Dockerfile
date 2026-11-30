# DEV·STG 이미지 — 저장소 소스 그대로(한국어 주석 포함, comments-by-env 규칙). PPT 21장: 비루트 이미지.
# 지금은 운영 저장소 어댑터(PostgreSQL)가 없어 시험용 가상 데이터로 도는 시연 서버다(evals/fixtures).
FROM python:3.12-slim

ENV PYTHONUTF8=1 \
    PYTHONIOENCODING=utf-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
RUN useradd --create-home --uid 10001 app

COPY services/ services/
COPY prompts/ prompts/
COPY evals/fixtures/ evals/fixtures/
COPY sdd/00_sources/reference/lawd_sgg.csv sdd/00_sources/reference/lawd_sgg.csv

USER 10001
EXPOSE 8000
CMD ["python", "-m", "services.api.server", "--host", "0.0.0.0", "--port", "8000"]
