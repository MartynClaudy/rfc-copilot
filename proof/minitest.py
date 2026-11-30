"""minitest - a tiny, stdlib-only runner for pytest-style tests.

Why: the lab must run on a fresh Python 3.11 without extra packages.
Tests are written in plain pytest style (``def test_x():`` + ``assert``),
so learners can also run them with ``pytest`` if it is installed.

Supported:
  * discovery of ``test_*.py`` files and ``test_*`` functions
  * the ``tmp_path`` fixture (a fresh pathlib.Path per test)
  * skipping via ``raise unittest.SkipTest("reason")`` (pytest honours it too)
  * AC mapping: a test named ``test_ac3_...`` is reported as ``AC-3``

출력은 UTF-8 한글이 기본이다(use_utf8_console 로 콘솔 인코딩을 고정).

Usage:
  python minitest.py <target_dir> [--json out.json] [--tests-dir tests]
Exit code: 0 if no test failed and at least one passed, 1 otherwise.
"""
from __future__ import annotations

import argparse
import importlib.util
import inspect
import json
import re
import shutil
import sys
import tempfile
import time
import traceback
import unittest
from datetime import datetime, timezone
from pathlib import Path

AC_RE = re.compile(r"test_ac(\d+)", re.IGNORECASE)


def use_utf8_console() -> None:
    """표준 출력·오류를 UTF-8로 고정한다(한글 출력 기본, cp949 콘솔에서도 깨지지 않게)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _msg(text: str) -> str:
    """메시지는 원문 그대로(UTF-8) 둔다. 예전 ASCII 이스케이프는 한글을 역슬래시-u 코드로 바꿔 읽을 수 없었다."""
    return text


def _load_module(path: Path, index: int):
    name = f"_minitest_{index}_{path.stem}"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


def run(target: Path, tests_dir: str = "tests") -> dict:
    """target/tests 아래 test_*.py 를 찾아 실행하고 결과 보고서(dict)를 돌려준다. SKIP 은 PASS 로 세지 않는다."""
    target = target.resolve()
    test_root = target / tests_dir
    for p in (str(target), str(test_root)):
        if p not in sys.path:
            sys.path.insert(0, p)

    results = []
    files = sorted(test_root.rglob("test_*.py")) if test_root.is_dir() else []
    for idx, path in enumerate(files):
        rel = path.relative_to(target).as_posix()
        try:
            module = _load_module(path, idx)
        except Exception as exc:  # import error = every test in file fails
            results.append({"id": f"{rel}::<import>", "ac": None, "status": "FAIL",
                            "message": _msg(f"{type(exc).__name__}: {exc}"), "seconds": 0.0})
            continue
        funcs = [(n, f) for n, f in vars(module).items()
                 if n.startswith("test_") and inspect.isfunction(f) and f.__module__ == module.__name__]
        for name, func in sorted(funcs, key=lambda nf: nf[1].__code__.co_firstlineno):
            m = AC_RE.match(name)
            entry = {"id": f"{rel}::{name}", "ac": f"AC-{m.group(1)}" if m else None}
            tmp = None
            kwargs = {}
            params = inspect.signature(func).parameters
            if "tmp_path" in params:
                tmp = Path(tempfile.mkdtemp(prefix="minitest_"))
                kwargs["tmp_path"] = tmp
            start = time.perf_counter()
            try:
                func(**kwargs)
                entry.update(status="PASS", message="")
            except unittest.SkipTest as exc:
                entry.update(status="SKIP", message=_msg(str(exc)))
            except AssertionError as exc:
                tb = traceback.extract_tb(exc.__traceback__)[-1]
                detail = str(exc) or (tb.line or "").strip()   # plain `assert x` has no message
                entry.update(status="FAIL", message=_msg(f"AssertionError at line {tb.lineno}: {detail}"))
            except NotImplementedError as exc:
                entry.update(status="FAIL", message=_msg(f"NotImplementedError: {exc}"))
            except Exception as exc:
                entry.update(status="FAIL", message=_msg(f"{type(exc).__name__}: {exc}"))
            finally:
                entry["seconds"] = round(time.perf_counter() - start, 4)
                if tmp is not None:
                    shutil.rmtree(tmp, ignore_errors=True)
            results.append(entry)

    summary = {k: sum(1 for r in results if r["status"] == k) for k in ("PASS", "FAIL", "SKIP")}
    summary["total"] = len(results)
    status = "PASS" if summary["FAIL"] == 0 and summary["PASS"] > 0 else "FAIL"
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "runner": "minitest (stdlib)",
        "target": target.name,
        "status": status,
        "summary": summary,
        "results": results,
    }


def print_report(report: dict) -> None:
    """결과를 한 줄씩 출력하고 마지막에 요약 줄을 붙인다."""
    for r in report["results"]:
        ac = r["ac"] or "-"
        line = f"{r['status']:<5} {ac:<6} {r['id']}"
        if r["message"]:
            line += f"\n             -> {r['message'][:300]}"
        print(_msg(line))
    s = report["summary"]
    print(f"== {report['status']}: {s['PASS']} passed, {s['FAIL']} failed, {s['SKIP']} skipped "
          f"(total {s['total']})")


def main(argv=None) -> int:
    """명령행 진입점: 시험을 실행하고 --json 경로가 있으면 보고서를 저장한다."""
    ap = argparse.ArgumentParser()
    ap.add_argument("target", nargs="?", default=".")
    ap.add_argument("--tests-dir", default="tests")
    ap.add_argument("--json", dest="json_out")
    args = ap.parse_args(argv)
    use_utf8_console()
    report = run(Path(args.target), args.tests_dir)
    print_report(report)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
