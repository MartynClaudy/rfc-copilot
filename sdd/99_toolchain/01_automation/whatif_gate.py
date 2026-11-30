"""whatif_gate - IaC 게이트 RG-08 의 what-if 판정기: 삭제(Delete) 변경 0건이어야 통과.

입력: `az deployment group what-if … --no-pretty-print` 의 JSON 출력 파일.
  python whatif_gate.py whatif.json [--allow-delete <리소스 ID 일부>]...
삭제 변경은 사람 승인 지점 A6(IaC 삭제 변경)이다. 허용하려면 승인 기록과 함께 --allow-delete 로 대상을 명시한다.
종료 코드 0 = PASS, 1 = FAIL, 2 = 입력 오류. 출력은 UTF-8 한글.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path


def use_utf8_console() -> None:
    """표준 출력·오류를 UTF-8로 고정한다(한글 출력 기본)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def judge(doc: dict, allow_delete: list[str] | None = None) -> dict:
    """변경 종류별 개수와 허용되지 않은 삭제 목록을 돌려준다."""
    allow = allow_delete or []
    changes = doc.get("changes") or doc.get("properties", {}).get("changes") or []
    kinds = Counter(c.get("changeType", "Unknown") for c in changes)
    deletes = [c.get("resourceId", "?") for c in changes if c.get("changeType") == "Delete"]
    blocked = [r for r in deletes if not any(a in r for a in allow)]
    return {"counts": dict(sorted(kinds.items())), "deletes": deletes, "blocked": blocked,
            "status": "PASS" if not blocked else "FAIL"}


def main(argv=None) -> int:
    """명령행 진입점."""
    use_utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--allow-delete", action="append", default=[])
    a = ap.parse_args(argv)
    try:
        doc = json.loads(Path(a.file).read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR what-if 결과를 읽지 못했습니다: {exc}")
        return 2
    r = judge(doc, a.allow_delete)
    print(f"변경: {r['counts']}")
    for rid in r["blocked"]:
        print(f"FAIL 승인되지 않은 삭제(A6): {rid}")
    print(f"{r['status']} whatif: 삭제 {len(r['deletes'])}건(허용 {len(r['deletes']) - len(r['blocked'])}건)")
    return 0 if r["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
