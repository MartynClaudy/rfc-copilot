"""trace_lint - AC ↔ 테스트 추적성 판정기 (게이트 RG-14, PPT 22·23장 "고아 0 · 미정의 0").

정본(sdd/01_planning/**/*.md)의 AC-n 과 테스트(tests/**/test_*.py)의 test_acN_ 함수를 대조한다.

  covered   : 정본에 있고 테스트가 1개 이상 있음
  pending   : 정본 AC 행에 "(pending: 사유)" 가 있고 테스트가 없음 — 실패는 아니지만 숨기지 않고 집계
  uncovered : 정본에 있는데 테스트도 pending 표시도 없음      -> FAIL
  orphan    : 테스트가 참조하는데 정본에 없는 AC              -> FAIL
  duplicate : 같은 AC-n 이 정본 두 곳 이상에 정의됨           -> FAIL

사용: python trace_lint.py [root] [--json out.json]
종료 코드 0 = PASS, 1 = FAIL. 출력은 UTF-8 한글이 기본이다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

AC_LINE = re.compile(r"^\s*(?:[-*]|\|)\s*\**\s*(AC-(\d+))\b(.*)$", re.MULTILINE)
FEATURE = re.compile(r"\bRFC-F\d{3}\b")
PENDING = re.compile(r"\(pending:\s*[^)]+\)", re.IGNORECASE)
TEST_AC = re.compile(r"^\s*def\s+test_ac(\d+)_\w*\s*\(", re.MULTILINE | re.IGNORECASE)


def use_utf8_console() -> None:
    """표준 출력·오류를 UTF-8로 고정한다(한글 출력 기본, cp949 콘솔에서도 깨지지 않게)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def collect_spec(root: Path) -> tuple[dict, list[str]]:
    """정본에서 AC 정의를 모은다. 반환: ({AC-n: info}, 중복 오류 목록)"""
    acs: dict[str, dict] = {}
    dups: list[str] = []
    planning = root / "sdd" / "01_planning"
    for path in sorted(planning.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        for m in AC_LINE.finditer(text):
            ac_id, rest = m.group(1), m.group(3)
            # 표의 별칭 열(예: "| RFC-F006-AC4 | AC-12 |")처럼 AC가 정의가 아닌 참조로 쓰인 행은
            # 정의로 세지 않는다: 정의 행에는 반드시 shall 이 있다.
            if not re.search(r"\bshall\b", rest, re.IGNORECASE):
                continue
            rel = path.relative_to(root).as_posix()
            if ac_id in acs:
                dups.append(f"{ac_id} defined in {acs[ac_id]['file']} and {rel}")
                continue
            feat = FEATURE.search(rest)
            acs[ac_id] = {"file": rel, "feature": feat.group(0) if feat else None,
                          "pending": bool(PENDING.search(rest))}
    return acs, dups


def collect_tests(root: Path) -> dict[str, list[str]]:
    """tests/ 의 test_acN_ 함수를 AC 별로 모은다."""
    found: dict[str, list[str]] = {}
    tests = root / "tests"
    for path in sorted(tests.rglob("test_*.py")) if tests.is_dir() else []:
        rel = path.relative_to(root).as_posix()
        for m in TEST_AC.finditer(path.read_text(encoding="utf-8")):
            found.setdefault(f"AC-{int(m.group(1))}", []).append(rel)
    return found


def lint(root: Path) -> dict:
    """정본 AC 와 시험을 대조해 상태별 행과 오류 목록을 만든다."""
    acs, dups = collect_spec(root)
    tests = collect_tests(root)
    rows = []
    for ac_id in sorted(acs, key=lambda a: int(a.split("-")[1])):
        info = acs[ac_id]
        n = len(tests.get(ac_id, []))
        status = "covered" if n else ("pending" if info["pending"] else "uncovered")
        rows.append({"ac": ac_id, "feature": info["feature"], "file": info["file"], "tests": n,
                     "status": status})
    orphans = sorted((a for a in tests if a not in acs), key=lambda a: int(a.split("-")[1]))
    missing_feature = [r["ac"] for r in rows if not r["feature"]]
    errors = list(dups)
    errors += [f"{r['ac']}: uncovered (no test, not pending)" for r in rows if r["status"] == "uncovered"]
    errors += [f"{a}: orphan test ({', '.join(tests[a])})" for a in orphans]
    errors += [f"{a}: no feature code RFC-Fnnn on AC line" for a in missing_feature]
    summary = {k: sum(1 for r in rows if r["status"] == k) for k in ("covered", "pending", "uncovered")}
    summary.update(total=len(rows), orphan=len(orphans), duplicate=len(dups))
    return {"status": "FAIL" if errors else "PASS", "summary": summary, "rows": rows,
            "errors": errors}


def main(argv=None) -> int:
    """명령행 진입점."""
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[3]))
    ap.add_argument("--json", dest="json_out")
    a = ap.parse_args(argv)
    use_utf8_console()
    report = lint(Path(a.root).resolve())
    for r in report["rows"]:
        print(f"{r['status']:<9} {r['ac']:<6} {str(r['feature']):<9} tests={r['tests']}")
    for e in report["errors"]:
        print("FAIL " + e)
    s = report["summary"]
    print(f"== {report['status']}: total {s['total']}, covered {s['covered']}, pending {s['pending']}, "
          f"uncovered {s['uncovered']}, orphan {s['orphan']}, duplicate {s['duplicate']}")
    if a.json_out:
        out = Path(a.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
