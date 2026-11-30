# Verify: harness integrity (rfc-copilot)

## Status
- 결과: `python proof/run_proof.py` 의 결과를 따른다 → `tmp/proof-results.json` (이 문서에 수치를 손으로 적지 않는다)
- 검증 환경: local

## Retained Checks
| suite | runner | 대상 | artifact |
|---|---|---|---|
| tests/test_harness_integrity.py | minitest | contract 5블록, settings deny·hooks, agents·skills·rules frontmatter, .mcp.json `${ENV}`, sdd 폴더 진입점 | tmp/proof-results.json |
| tests/test_hooks.py | minitest | guard_destructive 차단(exit 2)·확인(ask)·통과 | 同 |
| tests/test_doc_lint.py | minitest | 템플릿 8종 구조, EARS lint, nfr lint | 同 |
| tests/test_secret_scan.py | minitest | 시크릿 탐지 규칙, 레포 무시크릿 | 同 |

### Regression Scope (회귀 4분면)
| 분면 | 대상 | 확인 방법 |
|---|---|---|
| direct | `.claude/`, `proof/`, `sdd/99_toolchain/01_automation/` | 위 4개 suite |
| upstream | Python 3.11 표준 라이브러리 | `lab.sh doctor` |
| downstream | 차시 테스트(w*/init·complete)가 doc_lint·minitest를 재사용 | `lab.sh verify wX-Y` |
| shared | `contract.json`, 템플릿 | test_harness_integrity, test_doc_lint |

## Residual Risk
- 훅은 Claude Code가 실제로 호출할 때의 동작(설정 로드·`${CLAUDE_PROJECT_DIR}` 확장)을 이 proof가 재현하지 않는다 → 팀원이 처음 클론한 뒤 `claude` 세션에서 `rm -rf tmp` 시도로 1회 확인.
- secret_scan은 정규식 기반이라 미탐 가능 → CI에 전용 스캐너 병행.
