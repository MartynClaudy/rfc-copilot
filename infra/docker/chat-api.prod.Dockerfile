# PROD 이미지 — 릴리스 빌드가 주석·docstring 을 제거한 build/prod 만 담는다(comments-by-env 규칙).
# 빌드 전: comment_tool.py strip services build/prod/services && verify-stripped build/prod/services (release 워크플로).
FROM python:3.12-slim

ENV PYTHONUTF8=1 \
    PYTHONIOENCODING=utf-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
RUN useradd --create-home --uid 10001 app

COPY build/prod/services/ services/
COPY prompts/ prompts/
COPY evals/fixtures/ evals/fixtures/
COPY sdd/00_sources/reference/lawd_sgg.csv sdd/00_sources/reference/lawd_sgg.csv

USER 10001
EXPOSE 8000
CMD ["python", "-m", "services.api.server", "--host", "0.0.0.0", "--port", "8000"]
