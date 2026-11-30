# RealField Copilot (RFC) — 근거로 답하는 부동산 챗봇

근거가 있을 때만 답하고, 숫자는 데이터베이스 값만 쓰며, 위험한 일은 사람이 승인하는 챗봇입니다.
설계 원문은 `RFQ/RFC_챗봇_발표자료_Martin Kim.pptx`(68장)이고, SDD(Spec-Driven Development) 순서로 개발합니다.

| 항목 | 위치 |
|---|---|
| 개발 프롬프트(P0~P8) · PPT 대조표 · 대조 결과 | `C:\dev\RFC-chatbot\prompt\` |
| 원문 · 요구 분석 | `sdd/00_sources/` (INDEX · analysis) |
| 정본 명세 10섹션 | `sdd/01_planning/` |
| 계획 · 작업 분할 | `sdd/02_plan/` |
| 팀 규칙(권고) / 강제 장치 | `CLAUDE.md` / `.claude/settings.json`·`.claude/hooks/` |
| 계약(build·proof·deploy_dev·verify_dev) | `.agentic-dev/contract.json` |

## 현재 상태

- **P0(하네스·계약) 완료, P1-S1(원문 보존·MECE 분석) 완료.** 서비스 코드는 아직 없습니다(P4부터).
- 다음 단계: P1-S2 결정 로그(plan mode) → P1-S3 EARS AC.

## 실행

```bash
python -m compileall -q services proof .claude/hooks sdd/99_toolchain/01_automation   # build
python proof/run_proof.py                                                              # proof → tmp/proof-results.json
python sdd/99_toolchain/01_automation/trace_lint.py                                    # AC↔테스트 추적성
python sdd/99_toolchain/01_automation/secret_scan.py .                                 # 시크릿 0건 확인
```

Python 3.12, 표준 라이브러리만 사용합니다(pytest가 있으면 `pytest tests`로도 돌아갑니다).
시크릿은 환경변수/Key Vault에만 둡니다. `.env.example`에 변수 이름만 있습니다.
