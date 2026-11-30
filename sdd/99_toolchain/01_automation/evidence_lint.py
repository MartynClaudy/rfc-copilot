"""evidence_lint - 화면 캡처 검증 산출물 판정기 (.claude/rules/capture-evidence.md).

기능 테스트·프로세스 검증은 화면을 캡처하고, Claude Code 가 캡처 이미지를 직접 열어 읽은 내용을
review.md 에 남긴다. 이 도구는 그 산출물이 빠짐없이 갖춰졌는지 기계로 판정한다.

산출물 위치: sdd/04_verify/evidence/<시나리오ID>/
  NN_<단계>.png   캡처 원본(수정 금지)
  review.md       필수 절: '## 결론' · '## 시나리오' · '## 단계별 확인' · '## 남은 확인'
                  단계별 확인 표의 행마다: 단계 · 캡처(파일명) · 기대 · 화면에서 읽은 내용 · 판정(PASS|FAIL|판독 불가)

판정 규칙
  - review.md 가 참조한 캡처 파일이 모두 있어야 한다(없는 캡처를 근거로 PASS 금지)
  - 폴더 안 캡처 파일은 모두 review.md 에 등장해야 한다(읽지 않은 캡처 금지)
  - 판정 칸이 PASS 인 행은 '화면에서 읽은 내용' 칸이 비어 있으면 안 된다
  - 결론이 PASS 인데 FAIL·판독 불가 행이 있으면 실패

사용: python evidence_lint.py [evidence_root]   (기본: sdd/04_verify/evidence)
종료 코드 0 = PASS, 1 = FAIL. 출력은 UTF-8 한글.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REQUIRED = ("## 결론", "## 시나리오", "## 단계별 확인", "## 남은 확인")
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
IMG_REF = re.compile(r"([\w\-.가-힣]+\.(?:png|jpe?g|webp))", re.IGNORECASE)
VERDICTS = {"PASS", "FAIL", "판독 불가"}


def use_utf8_console() -> None:
    """표준 출력·오류를 UTF-8로 고정한다(한글 출력 기본)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _step_rows(text: str) -> list[list[str]]:
    """'## 단계별 확인' 절의 표 본문 행을 칸 목록으로 돌려준다(머리행·구분행 제외)."""
    m = re.search(r"^## 단계별 확인\s*$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    if not m:
        return []
    rows = []
    for line in m.group(1).splitlines():
        s = line.strip()
        if not s.startswith("|") or set(s) <= set("|-: "):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if cells and cells[0] in ("단계", "#"):
            continue
        rows.append(cells)
    return rows


def lint_scenario(folder: Path) -> list[str]:
    """시나리오 폴더 1개를 판정한다."""
    errors: list[str] = []
    name = folder.name
    review = folder / "review.md"
    if not review.is_file():
        return [f"{name}: review.md 없음 — 캡처만 있고 Claude Code 확인 기록이 없음"]
    text = review.read_text(encoding="utf-8")
    for sec in REQUIRED:
        if sec not in text:
            errors.append(f"{name}: 필수 절 없음 '{sec}'")
    images = {p.name for p in folder.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES}
    referenced = set(IMG_REF.findall(text))
    for ref in sorted(referenced - images):
        errors.append(f"{name}: review.md 가 참조한 캡처가 없음 — {ref}")
    for img in sorted(images - referenced):
        errors.append(f"{name}: 확인 기록이 없는 캡처 — {img}")
    rows = _step_rows(text)
    if not rows:
        errors.append(f"{name}: 단계별 확인 표가 비어 있음")
    bad_rows = 0
    for cells in rows:
        if len(cells) < 5:
            errors.append(f"{name}: 단계 행의 칸이 5개 미만 — {' | '.join(cells)}")
            continue
        verdict, seen = cells[4], cells[3]
        if verdict not in VERDICTS:
            errors.append(f"{name}: 판정 값이 PASS|FAIL|판독 불가 가 아님 — '{verdict}'")
        if verdict == "PASS" and not seen:
            errors.append(f"{name}: PASS 행에 '화면에서 읽은 내용'이 비어 있음 — {cells[0]}")
        if verdict != "PASS":
            bad_rows += 1
    concl = re.search(r"^## 결론\s*$\s*\**\s*(PASS|FAIL|부분|보류)", text, re.MULTILINE)
    if not concl:
        errors.append(f"{name}: 결론 첫 줄이 PASS|FAIL|부분|보류 로 시작하지 않음")
    elif concl.group(1) == "PASS" and bad_rows:
        errors.append(f"{name}: 결론은 PASS 인데 FAIL·판독 불가 단계가 {bad_rows}개")
    return errors


def lint(root: Path) -> tuple[int, list[str]]:
    """evidence 루트 아래 모든 시나리오 폴더를 판정한다. (시나리오 수, 오류 목록)"""
    if not root.is_dir():
        return 0, []
    folders = sorted(p for p in root.iterdir() if p.is_dir())
    errors: list[str] = []
    for f in folders:
        errors += lint_scenario(f)
    return len(folders), errors


def main(argv=None) -> int:
    """명령행 진입점."""
    use_utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?",
                    default=str(Path(__file__).resolve().parents[2] / "04_verify" / "evidence"))
    a = ap.parse_args(argv)
    n, errors = lint(Path(a.root))
    for e in errors:
        print(f"FAIL evidence: {e}")
    print(f"{'PASS' if not errors else 'FAIL'} evidence: 시나리오 {n}개, 오류 {len(errors)}개")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
