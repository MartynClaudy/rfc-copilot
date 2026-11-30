"""sbom - RFC 구성요소 명세서(SBOM) 생성·판정기 (CycloneDX 1.6 · 역할 소유 MECE 판정).

정본: sdd/01_planning/03_architecture/sbom_inventory.json — 구성요소 6층 + 역할 9개 + 소유 경로
산출: sdd/03_build/sbom/rfc-copilot.cdx.json (CycloneDX 1.6 JSON)
      sdd/03_build/sbom/SBOM.md           (사람이 읽는 요약 — 손으로 고치지 않는다)

층(배타적 결정 트리 — 위에서부터 처음 맞는 층 하나에만 넣는다):
  DEV  배포물에 들어가지 않고 개발·검증·전달에만 쓰는 도구
  SVC  우리가 작성(또는 이식)해 배포하는 서비스 소스
  LIB  패키지로 설치되는 서드파티 코드
  AI   모델·프롬프트·라우팅/레지스트리 설정처럼 모델 동작을 정하는 자산
  DAT  답의 재료가 되는 데이터 원천·참조 데이터
  PLT  네트워크 너머에서 운영되는 클라우드·외부 서비스

판정 C1~C10 (하나라도 FAIL 이면 exit 1):
  C1 스키마·참조      필수 필드, ID 유일, 층·상태·소유 역할 유효, depends_on 참조 존재
  C2 역할 실체        kind=agent 역할마다 .claude/agents/<이름>.md 가 있고 name 이 같다
  C3 소유 MECE        저장소 파일마다 소유 역할이 정확히 1개(같은 접두사 중복 0 · 무소유 0)
  C4 SBOM↔소유 일치   SVC·AI·DEV 구성요소 경로의 소유 역할 = 구성요소 owner, services/·db/·prompts/ 파일은 모두 구성요소에 속함
  C5 상태 현행성      present 는 경로가 있고, planned·decision-pending·forbidden 은 경로가 아직 없다
  C6 의존성 등록      코드의 서드파티 import 는 모두 LIB·DEV 구성요소(import_names, status=present)로 등록됐다
  C7 금지 구성요소    status=forbidden 구성요소의 detect 정규식이 코드에서 0건
  C8 데이터 원천 정합 ALLOWED_SOURCES ↔ DAT(허용) 1:1, DENIED_SOURCES ↔ DAT(forbidden) 1:1, 라이선스 문구 일치
  C9 라이선스         SVC·LIB·AI·DAT 의 라이선스가 비어 있지 않고, LIB 는 purl 필수, 카피레프트는 검토 기록 필수
  C10 산출물 최신     디스크의 cdx.json·SBOM.md 가 지금 정본으로 생성한 결과와 같다(check 명령에서만)

사용:
  python sbom.py check    [root] [--json out.json]   # 판정만
  python sbom.py generate [root]                     # 산출물 갱신 후 판정
종료 코드 0 = PASS, 1 = FAIL. 출력은 UTF-8 한글. 표준 라이브러리만 사용한다.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import os
import re
import sys
import uuid
from pathlib import Path

INVENTORY = "sdd/01_planning/03_architecture/sbom_inventory.json"
OUT_JSON = "sdd/03_build/sbom/rfc-copilot.cdx.json"
OUT_MD = "sdd/03_build/sbom/SBOM.md"
SOURCES = "services/common/sources.py"

LAYERS = ("DEV", "SVC", "LIB", "AI", "DAT", "PLT")
LAYER_TITLE = {
    "SVC": "자체 서비스 코드", "LIB": "서드파티 라이브러리·런타임", "AI": "AI 모델·프롬프트·설정",
    "DAT": "데이터 원천·참조 데이터", "PLT": "클라우드·외부 서비스", "DEV": "개발·검증·전달 도구",
}
STATUSES = ("present", "planned", "decision-pending", "forbidden")
REQUIRED = ("id", "layer", "name", "status", "owner", "supplier", "license", "stage")
COPYLEFT = {"LGPL-2.1-only", "LGPL-3.0-only", "LGPL-3.0-or-later", "GPL-2.0-only", "GPL-3.0-only",
            "AGPL-3.0-only", "MPL-2.0"}
SPDX_IDS = {"MIT", "Apache-2.0", "BSD-3-Clause", "BSD-2-Clause", "PSF-2.0", "ISC"} | COPYLEFT
SHIPPED = ("SVC", "LIB", "AI", "DAT")
OWNED_LAYERS = ("SVC", "AI", "DEV")
CODE_ROOTS = ("services/", "db/", "prompts/")
CODE_DIRS = ("services", "proof", "tests", ".claude/hooks", "sdd/99_toolchain/01_automation")
DETECT_DIRS = ("services", "db", "prompts", "infra", "evals")
DETECT_EXCLUDE = {SOURCES}
SKIP_DIRS = {".git", "tmp", "build", "__pycache__", ".venv", "venv", ".pytest_cache", "node_modules"}
CDX_TYPE = {"SVC": "application", "LIB": "library", "AI": "machine-learning-model", "DAT": "data",
            "DEV": "application"}
CHECK_NAMES = {
    "C1": "스키마·참조", "C2": "역할 실체", "C3": "소유 MECE", "C4": "SBOM↔소유 일치",
    "C5": "상태 현행성", "C6": "의존성 등록", "C7": "금지 구성요소", "C8": "데이터 원천 정합",
    "C9": "라이선스", "C10": "산출물 최신",
}


def use_utf8_console() -> None:
    """표준 출력·오류를 UTF-8로 고정한다(한글 출력 기본, cp949 콘솔에서도 깨지지 않게)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def load_inventory(root: Path) -> dict:
    """정본 inventory JSON 을 읽는다."""
    return json.loads((root / INVENTORY).read_text(encoding="utf-8"))


def repo_files(root: Path) -> list[str]:
    """저장소 파일 목록(상대 경로, 정렬). 생성·캐시 폴더와 .env 계열은 뺀다(내용은 읽지 않는다)."""
    out: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in filenames:
            if name.endswith(".pyc") or (name.startswith(".env") and name != ".env.example"):
                continue
            if name == ".git":   # git worktree·submodule 의 .git 은 폴더가 아니라 포인터 파일 — 저장소 파일이 아니다
                continue
            out.append((Path(dirpath) / name).relative_to(root).as_posix())
    return sorted(out)


def _matches(rel: str, prefix: str) -> bool:
    """접두사가 '/'로 끝나면 폴더 접두사, 아니면 정확한 파일 경로로 비교한다."""
    return rel.startswith(prefix) if prefix.endswith("/") else rel == prefix


def longest_match(rel: str, entries: list[tuple[str, str]]) -> list[str]:
    """가장 긴(가장 구체적인) 접두사를 가진 항목의 키 목록. 정상이면 길이 1."""
    best, keys = -1, []
    for prefix, key in entries:
        if _matches(rel, prefix):
            if len(prefix) > best:
                best, keys = len(prefix), [key]
            elif len(prefix) == best:
                keys.append(key)
    return keys


def owner_entries(inv: dict) -> list[tuple[str, str]]:
    """역할 소유 접두사 목록 (접두사, 역할)."""
    return [(p, role) for role, spec in inv.get("roles", {}).items() for p in spec.get("owns", [])]


def component_entries(inv: dict) -> list[tuple[str, str]]:
    """구성요소 경로 접두사 목록 (경로, 구성요소 ID)."""
    return [(p, c["id"]) for c in inv.get("components", []) for p in c.get("paths", [])]


def path_exists(root: Path, p: str) -> bool:
    """파일이 있거나, 폴더 안에 파일이 1개 이상 있으면 존재로 본다(빈 폴더는 없음)."""
    target = root / p
    if p.endswith("/"):
        return target.is_dir() and any(f.is_file() and "__pycache__" not in f.parts
                                       for f in target.rglob("*"))
    return target.is_file()


def load_sources(root: Path):
    """services/common/sources.py 를 경로로 읽어 모듈을 돌려준다. 없으면 None."""
    path = root / SOURCES
    if not path.is_file():
        return None
    name = "_rfc_sbom_sources"
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # dataclass 가 모듈을 찾을 수 있게 잠시 등록
    try:
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
    finally:
        sys.modules.pop(name, None)
    return mod


def third_party_imports(root: Path, files: list[str]) -> dict[str, list[str]]:
    """코드 폴더의 import 중 표준 라이브러리·1st-party 가 아닌 최상위 모듈 → 사용 파일 목록."""
    first_party = {Path(f).stem for f in files if f.endswith(".py")}
    first_party |= {f.split("/")[0] for f in files if f.count("/") == 1 and f.endswith("/__init__.py")}
    stdlib = set(sys.stdlib_module_names) | {"__future__"}
    found: dict[str, list[str]] = {}
    for rel in files:
        if not rel.endswith(".py") or not any(rel.startswith(d + "/") for d in CODE_DIRS):
            continue
        try:
            tree = ast.parse((root / rel).read_text(encoding="utf-8"))
        except SyntaxError:
            found.setdefault("<구문 오류>", []).append(rel)
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            else:
                continue
            for n in names:
                top = n.split(".")[0]
                if top not in stdlib and top not in first_party:
                    found.setdefault(top, [])
                    if rel not in found[top]:
                        found[top].append(rel)
    return found


def _agent_name(path: Path) -> str | None:
    """에이전트 정의 frontmatter 의 name 값."""
    m = re.search(r"^name:\s*(\S+)\s*$", path.read_text(encoding="utf-8"), re.MULTILINE)
    return m.group(1) if m else None


def run_checks(root: Path, inv: dict | None = None, freshness: bool = True) -> dict:
    """C1~C10 판정을 실행해 {status, checks, summary} 를 돌려준다."""
    inv = inv if inv is not None else load_inventory(root)
    roles = inv.get("roles", {})
    comps = inv.get("components", [])
    by_id = {c.get("id"): c for c in comps}
    files = repo_files(root)
    errs: dict[str, list[str]] = {k: [] for k in CHECK_NAMES}

    # C1 스키마·참조
    seen: set[str] = set()
    for c in comps:
        cid = c.get("id", "<id 없음>")
        missing = [k for k in REQUIRED if not str(c.get(k, "")).strip()]
        if missing:
            errs["C1"].append(f"{cid}: 필수 필드 비어 있음 {missing}")
        if cid in seen:
            errs["C1"].append(f"{cid}: ID 중복")
        seen.add(cid)
        if c.get("layer") not in LAYERS:
            errs["C1"].append(f"{cid}: 알 수 없는 층 {c.get('layer')}")
        elif not cid.startswith(c["layer"] + "-"):
            errs["C1"].append(f"{cid}: ID 접두사가 층({c['layer']})과 다름")
        if c.get("status") not in STATUSES:
            errs["C1"].append(f"{cid}: 알 수 없는 상태 {c.get('status')}")
        if c.get("owner") not in roles:
            errs["C1"].append(f"{cid}: 정의되지 않은 소유 역할 {c.get('owner')}")
        for dep in c.get("depends_on", []):
            if dep not in by_id:
                errs["C1"].append(f"{cid}: depends_on 참조 없음 {dep}")
    for role, spec in roles.items():
        if spec.get("kind") not in ("main", "agent"):
            errs["C1"].append(f"역할 {role}: kind 는 main|agent")

    # C2 역할 실체
    for role, spec in roles.items():
        if spec.get("kind") != "agent":
            continue
        path = root / ".claude" / "agents" / f"{role}.md"
        if not path.is_file():
            errs["C2"].append(f"역할 {role}: .claude/agents/{role}.md 없음")
        elif _agent_name(path) != role:
            errs["C2"].append(f"역할 {role}: frontmatter name 불일치")

    # C3 소유 MECE
    owners = owner_entries(inv)
    claimed: dict[str, str] = {}
    for prefix, role in owners:
        if prefix in claimed and claimed[prefix] != role:
            errs["C3"].append(f"접두사 {prefix}: {claimed[prefix]}·{role} 중복 소유")
        claimed.setdefault(prefix, role)
    for rel in files:
        who = longest_match(rel, owners)
        if not who:
            errs["C3"].append(f"무소유 파일: {rel}")
        elif len(set(who)) > 1:
            errs["C3"].append(f"중복 소유 파일: {rel} {sorted(set(who))}")

    # C4 SBOM↔소유 일치 + 서비스 코드 포괄성
    centries = component_entries(inv)
    for c in comps:
        if c.get("layer") not in OWNED_LAYERS:
            continue
        for p in c.get("paths", []):
            who = sorted(set(longest_match(p, owners)))
            if who != [c.get("owner")]:
                errs["C4"].append(f"{c['id']}: 경로 {p} 소유 {who or '없음'} ≠ owner {c.get('owner')}")
    for rel in files:
        if rel.startswith(CODE_ROOTS) and not longest_match(rel, centries):
            errs["C4"].append(f"구성요소 미등록 소스: {rel}")

    # C5 상태 현행성
    for c in comps:
        for p in c.get("paths", []):
            exists = path_exists(root, p)
            if c.get("status") == "present" and not exists:
                errs["C5"].append(f"{c['id']}: present 인데 경로 없음 {p}")
            if c.get("status") in ("planned", "decision-pending") and exists:
                errs["C5"].append(f"{c['id']}: 경로가 이미 있음 {p} → status 를 present 로 갱신")
            if c.get("status") == "forbidden" and exists:
                errs["C5"].append(f"{c['id']}: 금지 구성요소 경로가 있음 {p}")

    # C6 의존성 등록
    registry: dict[str, list[dict]] = {}
    for c in comps:
        if c.get("layer") in ("LIB", "DEV"):
            for n in c.get("import_names", []):
                registry.setdefault(n, []).append(c)
    for top, users in sorted(third_party_imports(root, files).items()):
        regs = registry.get(top, [])
        if not regs:
            errs["C6"].append(f"미등록 의존성 '{top}' — 사용: {', '.join(users[:3])}")
        elif not any(r.get("status") == "present" for r in regs):
            errs["C6"].append(f"'{top}' 사용 중인데 {[r['id'] for r in regs]} status 가 present 아님")

    # C7 금지 구성요소
    scan = [f for f in files if f.startswith(tuple(d + "/" for d in DETECT_DIRS)) and f not in DETECT_EXCLUDE]
    for c in comps:
        pattern = c.get("detect")
        if c.get("status") != "forbidden" or not pattern:
            continue
        rx = re.compile(pattern)
        for rel in scan:
            try:
                text = (root / rel).read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            if rx.search(text):
                errs["C7"].append(f"{c['id']} 금지 구성요소 흔적: {rel}")

    # C8 데이터 원천 정합
    mod = load_sources(root)
    if mod is None:
        errs["C8"].append(f"{SOURCES} 없음")
    else:
        allowed = getattr(mod, "ALLOWED_SOURCES", {})
        denied = getattr(mod, "DENIED_SOURCES", {})
        dat_ok = {c["source_id"]: c for c in comps
                  if c.get("layer") == "DAT" and c.get("source_id") and c.get("status") != "forbidden"}
        dat_no = {c["source_id"]: c for c in comps
                  if c.get("layer") == "DAT" and c.get("source_id") and c.get("status") == "forbidden"}
        for sid in sorted(set(allowed) - set(dat_ok)):
            errs["C8"].append(f"ALLOWED_SOURCES '{sid}' 가 SBOM(DAT)에 없음")
        for sid in sorted(set(dat_ok) - set(allowed)):
            errs["C8"].append(f"{dat_ok[sid]['id']}: source_id '{sid}' 가 ALLOWED_SOURCES 에 없음")
        for sid in sorted(set(denied) - set(dat_no)):
            errs["C8"].append(f"DENIED_SOURCES '{sid}' 가 SBOM(DAT forbidden)에 없음")
        for sid in sorted(set(dat_no) - set(denied)):
            errs["C8"].append(f"{dat_no[sid]['id']}: 금지 source_id '{sid}' 가 DENIED_SOURCES 에 없음")
        for sid in sorted(set(dat_no) & set(allowed)):
            errs["C8"].append(f"금지 출처 '{sid}' 가 ALLOWED_SOURCES 에 들어 있음")
        for sid in sorted(set(dat_ok) & set(allowed)):
            lic = getattr(allowed[sid], "license", None)
            if lic != dat_ok[sid].get("license"):
                errs["C8"].append(f"{dat_ok[sid]['id']}: 라이선스 문구가 sources.py 와 다름")

    # C9 라이선스
    for c in comps:
        if c.get("layer") not in SHIPPED or c.get("status") == "forbidden":
            continue
        if c.get("layer") == "LIB" and not c.get("purl"):
            errs["C9"].append(f"{c['id']}: LIB 는 purl 필수")
        if c.get("license") in COPYLEFT:
            review = str(c.get("license_review", "")).strip()
            if not review:
                errs["C9"].append(f"{c['id']}: 카피레프트 {c['license']} — license_review 기록 없음")
            elif c.get("status") == "present" and "승인" not in review:
                errs["C9"].append(f"{c['id']}: present 인 카피레프트 의존성은 license_review 에 '승인' 기록 필요")

    # C10 산출물 최신
    if freshness:
        report_wo = _report(errs, comps, skip=("C10",))
        expected = {OUT_JSON: dump_json(build_cdx(root, inv, files)),
                    OUT_MD: render_md(inv, report_wo)}
        for rel, text in expected.items():
            path = root / rel
            if not path.is_file():
                errs["C10"].append(f"{rel} 없음 → sbom.py generate")
            elif path.read_text(encoding="utf-8") != text:
                errs["C10"].append(f"{rel} 이 정본과 다름 → sbom.py generate")
        return _report(errs, comps)
    return _report(errs, comps, skip=("C10",))


def _report(errs: dict[str, list[str]], comps: list[dict], skip: tuple[str, ...] = ()) -> dict:
    """판정 결과 묶음을 만든다. skip 의 판정은 '미실행'으로 표시한다."""
    checks = []
    for code, name in CHECK_NAMES.items():
        if code in skip:
            checks.append({"code": code, "name": name, "status": "SKIP", "errors": []})
        else:
            checks.append({"code": code, "name": name, "status": "FAIL" if errs[code] else "PASS",
                           "errors": errs[code]})
    summary: dict[str, dict[str, int]] = {}
    for c in comps:
        row = summary.setdefault(str(c.get("layer")), {s: 0 for s in STATUSES})
        if c.get("status") in row:
            row[c["status"]] += 1
    status = "FAIL" if any(ch["status"] == "FAIL" for ch in checks) else "PASS"
    return {"status": status, "checks": checks, "summary": summary}


def _files_by_component(inv: dict, files: list[str]) -> dict[str, list[str]]:
    """저장소 파일을 가장 구체적인 경로를 가진 구성요소 하나에 배정한다."""
    entries = component_entries(inv)
    out: dict[str, list[str]] = {}
    for rel in files:
        ids = longest_match(rel, entries)
        if len(ids) == 1:
            out.setdefault(ids[0], []).append(rel)
    return out


def _license(lic: str) -> list[dict]:
    """CycloneDX 라이선스 표기: SPDX ID 면 id, 아니면 name."""
    return [{"license": {"id": lic}}] if lic in SPDX_IDS else [{"license": {"name": lic}}]


def _props(c: dict) -> list[dict]:
    """RFC 고유 메타데이터를 CycloneDX properties 로 옮긴다."""
    keys = [("rfc:layer", "layer"), ("rfc:status", "status"), ("rfc:owner", "owner"), ("rfc:stage", "stage"),
            ("rfc:sdd_ref", "sdd_ref"), ("rfc:rc", "rc"), ("rfc:decision", "decision"),
            ("rfc:source_id", "source_id"), ("rfc:data_egress", "data_egress"),
            ("rfc:license_review", "license_review")]
    props = [{"name": n, "value": str(c[k])} for n, k in keys if str(c.get(k, "")).strip()]
    if c.get("paths"):
        props.append({"name": "rfc:paths", "value": ", ".join(c["paths"])})
    return props


def build_cdx(root: Path, inv: dict, files: list[str] | None = None) -> dict:
    """정본으로 CycloneDX 1.6 문서를 만든다(결정적: 시각 없음, serialNumber 는 내용 해시 기반)."""
    files = files if files is not None else repo_files(root)
    owned = _files_by_component(inv, files)
    product = inv.get("product", {})
    components, services, deps = [], [], []
    for c in inv.get("components", []):
        if c.get("layer") == "PLT":
            services.append({"bom-ref": c["id"], "provider": {"name": c["supplier"]}, "name": c["name"],
                             **({"version": c["version"]} if c.get("version") else {}),
                             "licenses": _license(c["license"]), "properties": _props(c)})
            continue
        item: dict = {"type": c.get("cdx_type") or CDX_TYPE[c["layer"]], "bom-ref": c["id"], "name": c["name"]}
        if c.get("version"):
            item["version"] = c["version"]
        item["supplier"] = {"name": c["supplier"]}
        if c.get("description"):
            item["description"] = c["description"]
        item["scope"] = "excluded" if c["layer"] == "DEV" or c["status"] == "forbidden" else "required"
        item["licenses"] = _license(c["license"])
        if c.get("purl"):
            item["purl"] = c["purl"]
        if c.get("status") == "present" and owned.get(c["id"]):
            h = hashlib.sha256()
            for rel in owned[c["id"]]:
                h.update(rel.encode("utf-8") + b"\0" + (root / rel).read_bytes() + b"\0")
            item["hashes"] = [{"alg": "SHA-256", "content": h.hexdigest()}]
        if c.get("ported_from"):
            item["pedigree"] = {"ancestors": [{"type": "file", "name": s} for s in c["ported_from"]],
                                "notes": "이식 원천(읽기 전용). 가져온 요소만 표기한다."}
        item["properties"] = _props(c)
        components.append(item)
        if c.get("depends_on"):
            deps.append({"ref": c["id"], "dependsOn": list(c["depends_on"])})
    root_ref = product.get("name", "rfc-copilot")
    top = [c["id"] for c in inv.get("components", []) if c.get("layer") == "SVC" and c.get("status") != "forbidden"]
    deps.insert(0, {"ref": root_ref, "dependsOn": top})
    body = {
        "bomFormat": "CycloneDX", "specVersion": "1.6", "version": 1,
        "metadata": {
            "tools": {"components": [{"type": "application", "name": "sbom.py",
                                      "group": "rfc-copilot/sdd/99_toolchain"}]},
            "component": {"type": "application", "bom-ref": root_ref, "name": root_ref,
                          "version": product.get("version", ""), "description": product.get("description", "")},
            "properties": [{"name": "rfc:inventory", "value": INVENTORY}],
        },
        "components": components, "services": services, "dependencies": deps,
    }
    digest = hashlib.sha256(dump_json(body).encode("utf-8")).hexdigest()
    body = {"bomFormat": body.pop("bomFormat"), "specVersion": body.pop("specVersion"),
            "serialNumber": f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, 'rfc-copilot:' + digest)}", **body}
    return body


def dump_json(doc: dict) -> str:
    """한글을 이스케이프하지 않는 결정적 JSON 문자열."""
    return json.dumps(doc, ensure_ascii=False, indent=2) + "\n"


def _cell(text: object) -> str:
    """마크다운 표 칸 값(파이프 이스케이프, 빈 값은 —)."""
    s = str(text or "").strip().replace("|", "\\|")
    return s or "—"


def render_md(inv: dict, report: dict) -> str:
    """사람이 읽는 SBOM 요약(층·역할·구성요소·금지·판정)을 만든다."""
    comps = inv.get("components", [])
    roles = inv.get("roles", {})
    lines = [
        "# SBOM — RealField Copilot (생성물)", "",
        f"> 생성: `python sdd/99_toolchain/01_automation/sbom.py generate` · 정본: `{INVENTORY}` · "
        f"CycloneDX: `{OUT_JSON}`  ",
        "> 이 파일은 손으로 고치지 않는다. 정본을 고친 뒤 다시 생성한다.", "",
        "## 1. 층 × 상태", "",
        "| 층 | 의미 | present | planned | decision-pending | forbidden | 계 |",
        "|---|---|---|---|---|---|---|",
    ]
    total = {s: 0 for s in STATUSES}
    for layer in ("SVC", "LIB", "AI", "DAT", "PLT", "DEV"):
        row = report["summary"].get(layer, {s: 0 for s in STATUSES})
        for s in STATUSES:
            total[s] += row[s]
        lines.append(f"| {layer} | {LAYER_TITLE[layer]} | " + " | ".join(str(row[s]) for s in STATUSES)
                     + f" | {sum(row.values())} |")
    lines.append("| **계** | | " + " | ".join(f"**{total[s]}**" for s in STATUSES)
                 + f" | **{sum(total.values())}** |")
    lines += ["", "## 2. 역할 × 층 (구성요소 수, 금지 포함)", "",
              "| 역할 | 제목 | RACI 열 | " + " | ".join(("SVC", "LIB", "AI", "DAT", "PLT", "DEV")) + " | 소유 경로 |",
              "|---|---|---|" + "---|" * 6 + "---|"]
    for role, spec in roles.items():
        counts = [sum(1 for c in comps if c.get("owner") == role and c.get("layer") == lay)
                  for lay in ("SVC", "LIB", "AI", "DAT", "PLT", "DEV")]
        owns = ", ".join(f"`{p}`" for p in spec.get("owns", [])) or "— (검토 전용)"
        lines.append(f"| `{role}` | {_cell(spec.get('title'))} | {_cell(spec.get('raci'))} | "
                     + " | ".join(str(n) for n in counts) + f" | {owns} |")
    for layer in ("SVC", "LIB", "AI", "DAT", "PLT", "DEV"):
        rows = [c for c in comps if c.get("layer") == layer and c.get("status") != "forbidden"]
        lines += ["", f"## {layer} — {LAYER_TITLE[layer]}", "",
                  "| ID | 구성요소 | RC·RI | 버전 | 공급자 | 라이선스 | 상태 | 소유 | 단계 | 결정 |",
                  "|---|---|---|---|---|---|---|---|---|---|"]
        for c in rows:
            lines.append(f"| {c['id']} | {_cell(c['name'])} | {_cell(c.get('rc'))} | {_cell(c.get('version'))} | "
                         f"{_cell(c['supplier'])} | {_cell(c['license'])} | {c['status']} | `{c['owner']}` | "
                         f"{_cell(c['stage'])} | {_cell(c.get('decision'))} |")
    lines += ["", "## 금지 구성요소 (들어오면 C7·C8 FAIL)", "",
              "| ID | 층 | 구성요소 | 사유 | 감지 |", "|---|---|---|---|---|"]
    for c in comps:
        if c.get("status") == "forbidden":
            reason = c.get("description") or c.get("license")
            lines.append(f"| {c['id']} | {c['layer']} | {_cell(c['name'])} | {_cell(reason)} | "
                         f"{'`' + c['detect'] + '`' if c.get('detect') else '문서 통제'} |")
    lines += ["", "## 판정 (생성 시점, C10 제외)", "", "| 판정 | 이름 | 결과 | 오류 수 |", "|---|---|---|---|"]
    for ch in report["checks"]:
        lines.append(f"| {ch['code']} | {ch['name']} | {ch['status']} | {len(ch['errors'])} |")
    return "\n".join(lines) + "\n"


def generate(root: Path) -> dict:
    """산출물(cdx.json·SBOM.md)을 정본 기준으로 덮어쓰고, 최신성까지 포함해 다시 판정한다."""
    inv = load_inventory(root)
    files = repo_files(root)
    report = run_checks(root, inv, freshness=False)
    for rel, text in ((OUT_JSON, dump_json(build_cdx(root, inv, files))), (OUT_MD, render_md(inv, report))):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    return run_checks(root, inv, freshness=True)


def print_report(report: dict, inv: dict) -> None:
    """판정 결과를 표로 출력한다(오류는 판정별 최대 20줄)."""
    print(f"SBOM 판정 — 구성요소 {len(inv.get('components', []))}개 · 역할 {len(inv.get('roles', {}))}개")
    for ch in report["checks"]:
        print(f"  {ch['code']:<4} {ch['name']:<14} {ch['status']}")
        for e in ch["errors"][:20]:
            print(f"         - {e}")
        if len(ch["errors"]) > 20:
            print(f"         … 외 {len(ch['errors']) - 20}건")
    print(f"== {report['status']}")


def main(argv: list[str] | None = None) -> int:
    """명령행 진입점. check|generate 를 실행하고 PASS 면 0 을 돌려준다."""
    use_utf8_console()
    ap = argparse.ArgumentParser(description="RFC SBOM 생성·판정기")
    ap.add_argument("command", choices=("check", "generate"))
    ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[3]))
    ap.add_argument("--json", dest="json_out")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    inv = load_inventory(root)
    report = generate(root) if args.command == "generate" else run_checks(root, inv)
    print_report(report, inv)
    if args.json_out:
        Path(args.json_out).write_text(dump_json(report), encoding="utf-8")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
