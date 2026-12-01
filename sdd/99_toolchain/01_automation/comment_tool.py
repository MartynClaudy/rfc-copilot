"""comment_tool - 환경별 주석 정책 도구 (.claude/rules/comments-by-env.md).

원칙: 소스 저장소는 하나다(DEV·STG 기준, 한국어 주석 포함). PROD 는 배포 산출물을 만들 때
주석과 docstring 을 기계적으로 제거한다. 그래서 DEV·STG 에서 검증한 코드와 PROD 코드는 같은
동작을 한다(제거는 AST 기반이라 실행 의미를 바꾸지 않는다).

  python comment_tool.py check  <src_dir>...         # DEV·STG 게이트: 모듈·공개 클래스·공개 함수에 한국어 docstring
  python comment_tool.py check --modules-only tests  # 시험 파일: 모듈 docstring 만
  python comment_tool.py strip  <src_dir> <out_dir>  # PROD 빌드: 주석·docstring 제거 → 컴파일 확인
  python comment_tool.py verify-stripped <out_dir>   # PROD 게이트: 주석 0 · docstring 0

종료 코드 0 = PASS, 1 = FAIL. 출력은 UTF-8 한글.
제약: __doc__ 를 실행 중에 읽는 코드는 PROD 에서 값이 None 이 된다 → 그런 코드를 쓰지 않는다.
"""
from __future__ import annotations

import argparse
import ast
import io
import re
import shutil
import sys
import tokenize
from pathlib import Path

HANGUL = range(0xAC00, 0xD7A4)
SKIP_DIRS = {"__pycache__", ".venv", "venv", "tmp"}


def use_utf8_console() -> None:
    """표준 출력·오류를 UTF-8로 고정한다(한글 출력 기본)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _py_files(root: Path):
    """root 아래 .py 파일을 정렬해 돌려준다(캐시·가상환경 제외)."""
    for p in sorted(root.rglob("*.py")):
        if not any(part in SKIP_DIRS for part in p.relative_to(root).parts):
            yield p


def _has_hangul(text: str | None) -> bool:
    """문자열에 한글 음절이 하나라도 있으면 True."""
    return bool(text) and any(ord(ch) in HANGUL for ch in text)


def check_source(text: str, rel: str, modules_only: bool = False) -> list[str]:
    """DEV·STG 규칙: 모듈 docstring, 공개(밑줄로 시작하지 않는) 클래스·함수 docstring 이 한국어로 있어야 한다.

    modules_only=True 는 시험 파일용이다(시험 함수 이름이 곧 설명이므로 모듈 docstring 만 요구).
    """
    errors: list[str] = []
    tree = ast.parse(text)
    if not _has_hangul(ast.get_docstring(tree)):
        errors.append(f"{rel}: 모듈 docstring(한국어) 없음")
    if modules_only:
        return errors
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name.startswith("_"):
                continue
            if not _has_hangul(ast.get_docstring(node)):
                kind = "클래스" if isinstance(node, ast.ClassDef) else "함수"
                errors.append(f"{rel}:{node.lineno}: 공개 {kind} '{node.name}' docstring(한국어) 없음")
    return errors


class _DocstringRemover(ast.NodeTransformer):
    """모듈·클래스·함수 본문 첫 문장의 문자열 상수(docstring)를 지운다. 본문이 비면 pass 를 넣는다."""

    def _strip(self, node):
        body = getattr(node, "body", None)
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                and isinstance(body[0].value.value, str):
            body.pop(0)
            if not body:
                body.append(ast.Pass())
        self.generic_visit(node)
        return node

    visit_Module = _strip
    visit_ClassDef = _strip
    visit_FunctionDef = _strip
    visit_AsyncFunctionDef = _strip


def strip_source(text: str) -> str:
    """주석과 docstring 을 제거한 소스를 돌려준다. ast.unparse 는 주석을 출력하지 않는다."""
    tree = _DocstringRemover().visit(ast.parse(text))
    ast.fix_missing_locations(tree)
    out = ast.unparse(tree)
    return out + "\n" if out else ""


def count_leftovers(text: str) -> tuple[int, int]:
    """(주석 토큰 수, docstring 수)를 센다 — PROD 게이트 판정용."""
    comments = sum(1 for t in tokenize.generate_tokens(io.StringIO(text).readline)
                   if t.type == tokenize.COMMENT)
    tree = ast.parse(text)
    docs = sum(1 for n in ast.walk(tree)
               if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
               and ast.get_docstring(n) is not None)
    return comments, docs


def cmd_check(src: Path, modules_only: bool = False) -> list[str]:
    """DEV·STG 게이트를 디렉터리 전체에 적용한다."""
    errors: list[str] = []
    for p in _py_files(src):
        errors += check_source(p.read_text(encoding="utf-8"), p.relative_to(src.parent).as_posix(),
                               modules_only)
    return errors


def cmd_strip(src: Path, out: Path) -> list[str]:
    """PROD 산출물을 만든다. 출력 폴더는 매번 새로 만들고, 결과가 컴파일되는지 확인한다."""
    errors: list[str] = []
    if out.exists():
        shutil.rmtree(out)
    for p in _py_files(src):
        target = out / p.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        stripped = strip_source(p.read_text(encoding="utf-8"))
        target.write_text(stripped, encoding="utf-8", newline="\n")
        try:
            compile(stripped, str(target), "exec")
        except SyntaxError as exc:
            errors.append(f"{target}: 제거 후 컴파일 실패 — {exc}")
    # .py 가 아닌 실행 자산(화면·도구 계약·레지스트리·라우팅 규칙)도 옮긴다 — 빠지면 PROD 가 돌지 않는다(S6 에서 발견).
    # HTML 은 <!-- --> 주석과 <style> 안의 CSS 주석(/* */)을 지운다. JSON 형식 YAML·JSON 은 그대로(주석 문법이 없고 _note 는 데이터).
    for p in sorted(src.rglob("*")):
        if not p.is_file() or p.suffix in (".py", ".pyc") or any(part in SKIP_DIRS for part in p.relative_to(src).parts):
            continue
        target = out / p.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        if p.suffix == ".html":
            target.write_text(strip_html_comments(p.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
        else:
            shutil.copyfile(p, target)
    return errors


_HTML_COMMENT = re.compile(r"<!--.*?-->\s*", re.DOTALL)


_STYLE_BLOCK = re.compile(r"(<style[^>]*>)(.*?)(</style>)", re.DOTALL | re.IGNORECASE)
_CSS_COMMENT = re.compile(r"[ \t]*/\*.*?\*/", re.DOTALL)


def strip_html_comments(html: str) -> str:
    """HTML 주석(<!-- -->)과 <style> 안의 CSS 주석(/* */)을 지운다. 스크립트 안의 코드는 건드리지 않는다(다크 테마 도입 때 CSS 주석이 PROD 에 남던 것을 막음)."""
    html = _HTML_COMMENT.sub("", html)
    return _STYLE_BLOCK.sub(lambda m: m.group(1) + _CSS_COMMENT.sub("", m.group(2)) + m.group(3), html)


def css_comment_left(html: str) -> bool:
    """<style> 블록 안에 CSS 주석이 남았는지 본다(verify-stripped 용)."""
    return any("/*" in m.group(2) for m in _STYLE_BLOCK.finditer(html))


def cmd_verify_stripped(out: Path) -> list[str]:
    """PROD 게이트: 산출물에 주석·docstring 이 하나라도 남아 있으면 실패(파이썬 주석·docstring, HTML 주석)."""
    errors: list[str] = []
    files = list(_py_files(out))
    if not files:
        errors.append(f"{out}: PROD 산출물이 없습니다(strip 먼저 실행)")
    for p in files:
        c, d = count_leftovers(p.read_text(encoding="utf-8"))
        if c or d:
            errors.append(f"{p.relative_to(out).as_posix()}: 주석 {c}개 · docstring {d}개 남음")
    for p in sorted(out.rglob("*.html")):
        text = p.read_text(encoding="utf-8")
        if "<!--" in text:
            errors.append(f"{p.relative_to(out).as_posix()}: HTML 주석이 남음")
        if css_comment_left(text):
            errors.append(f"{p.relative_to(out).as_posix()}: CSS 주석이 남음")
    return errors


def main(argv=None) -> int:
    """명령행 진입점."""
    use_utf8_console()
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("src", nargs="+")
    c.add_argument("--modules-only", action="store_true")
    s = sub.add_parser("strip")
    s.add_argument("src")
    s.add_argument("out")
    sub.add_parser("verify-stripped").add_argument("out")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        errors = [e for s in a.src for e in cmd_check(Path(s), a.modules_only)]
    elif a.cmd == "strip":
        errors = cmd_strip(Path(a.src), Path(a.out))
    else:
        errors = cmd_verify_stripped(Path(a.out))
    for e in errors:
        print(f"FAIL {a.cmd}: {e}")
    if not errors:
        print(f"PASS {a.cmd}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
