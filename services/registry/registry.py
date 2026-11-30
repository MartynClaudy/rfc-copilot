"""에이전트 레지스트리(RC-13) 읽기·lint(RG-14 일부, AC-44) — 정본: services/registry/agents.yaml(JSON 문법 YAML).

lint 규칙
- 필수 6항목: id · prompt_ref · model_tier · tools · owner · eval.status (PPT 17장 RFC-F016-AC1)
- id 는 AGT-nn 형식·유일, model_tier 는 라우터 역할(classify·extract·summarize·reasoning·verify), eval.status 는 수명주기 값
- tools 는 계약된 도구(services/agent/tools.schema.json)만, 그리고 보안 리뷰를 거친 목록(tools_reviewed) 안에서만 —
  리뷰 없이 도구가 늘면 실패(A2 도구 권한 확대 = 사람 승인 지점, GR-07)
- draft 가 아니면 prompt_ref 파일이 실제로 있어야 한다(평가·배포되는 버전은 프롬프트가 고정돼 있어야 함)
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
AGENTS = HERE / "agents.yaml"
TOOLS = ROOT / "services" / "agent" / "tools.schema.json"
REQUIRED = ("id", "prompt_ref", "model_tier", "tools", "owner")
TIERS = {"classify", "extract", "summarize", "reasoning", "verify"}


def load(path: Path = AGENTS) -> dict:
    """레지스트리를 읽는다."""
    return json.loads(path.read_text(encoding="utf-8"))


def known_tools() -> set[str]:
    """계약된 도구 이름(tools.schema.json)."""
    return {t["name"] for t in json.loads(TOOLS.read_text(encoding="utf-8"))["tools"]}


def lint(reg: dict, root: Path = ROOT) -> list[str]:
    """레지스트리 검사. 오류 문장 목록(비어 있으면 PASS)."""
    errors: list[str] = []
    lifecycle = set(reg.get("lifecycle", []))
    tools_ok = known_tools()
    seen = set()
    for a in reg.get("agents", []):
        aid = a.get("id", "?")
        for f in REQUIRED:
            if f not in a or a[f] in ("", None):
                errors.append(f"{aid}: 필수 항목 없음 — {f}")
        status = (a.get("eval") or {}).get("status")
        if not status:
            errors.append(f"{aid}: 필수 항목 없음 — eval.status")
        elif status not in lifecycle:
            errors.append(f"{aid}: eval.status '{status}' 는 수명주기 값이 아님")
        if aid in seen:
            errors.append(f"{aid}: id 중복")
        seen.add(aid)
        if not str(aid).startswith("AGT-") or not str(aid)[4:].isdigit():
            errors.append(f"{aid}: id 형식은 AGT-nn")
        if a.get("model_tier") and a["model_tier"] not in TIERS:
            errors.append(f"{aid}: model_tier '{a['model_tier']}' 는 라우터 역할이 아님")
        tools = list(a.get("tools") or [])
        for t in tools:
            if t not in tools_ok:
                errors.append(f"{aid}: 계약되지 않은 도구 {t}")
        unreviewed = [t for t in tools if t not in (a.get("tools_reviewed") or [])]
        if unreviewed:
            errors.append(f"{aid}: 보안 리뷰(A2) 없이 도구 권한 확대 — {unreviewed}")
        if status and status != "draft" and a.get("prompt_ref") and not (root / a["prompt_ref"]).is_file():
            errors.append(f"{aid}: {status} 인데 prompt_ref 파일이 없음 — {a['prompt_ref']}")
    return errors


def allowed_tools(agent_id: str, reg: dict | None = None) -> set[str]:
    """에이전트의 도구 허용목록(루프 GR-07 이 쓴다)."""
    reg = reg or load()
    for a in reg["agents"]:
        if a["id"] == agent_id:
            return set(a["tools"])
    raise KeyError(agent_id)
