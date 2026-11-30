"""proof — 계약(contract.json)의 commands.proof. 모든 시험을 실행해 요약과 원본 증거를 남긴다.

proof - the contract's `commands.proof` (see .agentic-dev/contract.json).

Runs every test under rfc-copilot/tests with the stdlib runner (minitest)
and writes the result as Evidence Sidecar:
  * tmp/proof-results.json              durable summary (overwritten each run)
  * tmp/proof-runs/<UTC timestamp>.json raw evidence (accumulated)

Exit 0 only when every test passed. A skipped test is never counted as a pass.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import minitest  # noqa: E402


def main() -> int:
    """시험을 돌려 요약·원본 증거 파일을 쓰고, 전부 PASS 일 때만 0 을 돌려준다."""
    minitest.use_utf8_console()
    contract = json.loads((ROOT / ".agentic-dev" / "contract.json").read_text(encoding="utf-8"))
    out = ROOT / contract["artifacts"]["proof_output"]
    report = minitest.run(ROOT, "tests")
    report["contract"] = {"proof": contract["commands"]["proof"]}
    minitest.print_report(report)

    out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    out.write_text(text, encoding="utf-8")
    runs = out.parent / "proof-runs"
    runs.mkdir(exist_ok=True)
    stamp = report["generated_at"].replace(":", "").replace("+0000", "Z")
    (runs / f"{stamp}.json").write_text(text, encoding="utf-8")
    print(f"proof output: {out.relative_to(ROOT).as_posix()}")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
