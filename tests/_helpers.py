"""시험 공용 도우미(표준 라이브러리만): 경로 상수·모듈 로드·frontmatter 파싱·훅 실행.

Shared helpers for rfc-copilot tests (stdlib only)."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUTOMATION = ROOT / "sdd" / "99_toolchain" / "01_automation"
HOOKS = ROOT / ".claude" / "hooks"


def load(path: Path, name: str | None = None):
    spec = importlib.util.spec_from_file_location(name or path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def frontmatter(path: Path) -> dict:
    """Parse the small YAML subset used in .claude frontmatter (key: value, - list items)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines and lines[0].strip() == "---", f"{path.name}: no frontmatter"
    data: dict = {}
    key = None
    for line in lines[1:]:
        if line.strip() == "---":
            return data
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.startswith((" ", "\t")) and line.strip().startswith("- ") and key:
            data.setdefault(key, [])
            data[key].append(line.strip()[2:].strip().strip('"'))
            continue
        k, _, v = line.partition(":")
        key = k.strip()
        v = v.split(" #")[0].strip()
        data[key] = v.strip('"') if v else []
    raise AssertionError(f"{path.name}: unterminated frontmatter")


def run_hook(script: Path, payload: dict) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script)], input=json.dumps(payload),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
