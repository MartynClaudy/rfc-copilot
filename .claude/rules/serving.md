---
paths:
  - "**/Dockerfile"
  - "services/**/serving/**"
---

# Serving container rules (4-1)

이 규칙은 위 경로의 파일을 다룰 때만 로드된다(경로별 규칙 — 디렉터리 CLAUDE.md보다 흩어진 파일 타입에 적합).

- 멀티스테이지 빌드, 최종 스테이지는 slim/distroless 베이스, **비루트 사용자**(`USER app`).
- 모델 아티팩트 전략을 주석으로 명시: 이미지에 포함 / 런타임 다운로드 / 볼륨 마운트 — 선택 근거는 ADR 링크.
- `HEALTHCHECK`와 k8s startup·readiness·liveness 프로브를 분리한다. readiness는 **모델 로딩 완료 후에만** 200.
- 그레이스풀 셧다운(SIGTERM 처리), 배치 크기·동시성 상한은 환경변수로.
- 설정·시크릿은 환경변수로만(이미지에 굽지 않는다). 베이스 이미지는 태그+다이제스트 고정.
- 변경 후: Trivy 스캔(Critical 0) + SBOM 생성 + 벤치마크 결과를 Evidence Sidecar로 갱신.
