"""모델 라우터(RC-06, ADR-102) — 역할·민감도·예산·건강 상태로 경로(managed|self_hosted)와 등급을 고르고 장애조치한다.

정본 규칙: services/router/routing_rules.yaml(v3, 첫 일치). PPT 59·66장, chat_feature_spec AC-41·43.
- 민감 요청은 자체 호스팅만 쓴다. 장애면 오류를 낸다 — 외부(매니지드)로 넘기는 호출은 0회.
- 예산 한도(cap)면 reasoning 을 mid 로 낮춘다.
- 매니지드 429·5xx 는 다른 배포로 최대 3회(Retry-After 존중, 지수 백오프 + full jitter).
모델 이름이 아니라 등급으로 결정하고, 등급 → 배포 이름 매핑은 규칙 파일에만 둔다.
백엔드(실제 모델 호출 함수)는 주입한다: backend(deployment, messages, tools) -> {"stop_reason", "text", ...}.
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

RULES_PATH = Path(__file__).with_name("routing_rules.yaml")
ROOT = Path(__file__).resolve().parents[2]
SYSTEM_PROMPT = ROOT / "prompts" / "chat-agent@1.0.0.md"


def load_rules(path: Path = RULES_PATH) -> dict:
    """규칙 파일을 읽는다(JSON 문법 YAML)."""
    return json.loads(path.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Route:
    """라우팅 결정."""

    path: str
    tier: str
    rule: str
    fallback: object = None


class BackendError(Exception):
    """모델 백엔드 오류. status 가 429·5xx 면 재시도 대상."""

    def __init__(self, message: str, status: int = 500, retry_after: float | None = None) -> None:
        """HTTP 상태와 Retry-After(초)."""
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


class RouterError(Exception):
    """라우팅 실패. code 는 구조화 에러 코드(upstream_rate_limited·self_hosted_unavailable·internal)."""

    def __init__(self, code: str, message: str, hint: str, retryable: bool) -> None:
        """구조화 에러 필드."""
        super().__init__(message)
        self.code, self.hint, self.retryable = code, hint, retryable


def _match(when: dict, role: str, sensitivity: str, budget: str) -> bool:
    for key, want in when.items():
        have = {"role": role, "sensitivity": sensitivity, "budget": budget}[key]
        if (have not in want) if isinstance(want, list) else (have != want):
            return False
    return True


def decide(role: str, sensitivity: str, budget: str, rules: dict | None = None) -> Route:
    """첫 일치 규칙으로 경로·등급을 정한다."""
    rules = rules or load_rules()
    for r in rules["rules"]:
        if _match(r["when"], role, sensitivity, budget):
            tier = r["route"]["tier"]
            if tier == "by_role":
                tier = rules["tiers"]["managed"][role]
            return Route(r["route"]["path"], tier, r["id"], r.get("fallback"))
    raise RouterError("internal", "일치하는 라우팅 규칙이 없습니다", "routing_rules 를 확인하세요", False)


class ModelRouter:
    """백엔드(managed·self_hosted)를 주입받아 규칙대로 호출하고 장애조치한다."""

    def __init__(self, backends: dict[str, Callable], sleep: Callable[[float], None],
                 budget_state: Callable[[], str] = lambda: "ok", health: Callable[[str], bool] = lambda p: True,
                 rules: dict | None = None, rand: Callable[[], float] = random.random) -> None:
        """백엔드·대기·예산 상태·건강 상태·난수(지터)를 주입한다."""
        self.backends, self.sleep, self.budget_state, self.health = backends, sleep, budget_state, health
        self.rules = rules or load_rules()
        self.rand = rand

    def complete(self, role: str, sensitivity: str, messages: list[dict], tools: list[dict]) -> dict:
        """규칙으로 경로를 고르고 호출한다. {"reply": 백엔드 결과, "meta": {path, tier, deployment, attempts, rule}}."""
        route = decide(role, sensitivity, self.budget_state(), self.rules)
        if route.path == "self_hosted" and not self.health("self_hosted"):
            if route.fallback == "error":
                raise RouterError("self_hosted_unavailable", "자체 호스팅 모델이 응답하지 않습니다",
                                  "민감 요청은 외부 모델로 보내지 않습니다. 잠시 후 다시 시도해 주세요", True)
            if isinstance(route.fallback, dict):
                route = Route(route.fallback["path"], route.fallback["tier"], route.rule + ":fallback")
        retry = self.rules["retry"]
        deployments = self.rules["deployments"][route.path][route.tier]
        last: BackendError | None = None
        for attempt in range(1, retry["max_attempts"] + 1):
            dep = deployments[(attempt - 1) % len(deployments)]
            try:
                reply = self.backends[route.path](dep, messages, tools)
                return {"reply": reply, "meta": {"path": route.path, "tier": route.tier, "deployment": dep,
                                                 "attempts": attempt, "rule": route.rule}}
            except BackendError as exc:
                last = exc
                if exc.status not in retry["retry_status"] or attempt == retry["max_attempts"]:
                    break
                backoff = self.rand() * retry["base_delay_s"] * 2 ** (attempt - 1)       # full jitter
                wait = max(exc.retry_after or 0.0, backoff) if retry["respect_retry_after"] else backoff
                self.sleep(wait)
        if route.path == "self_hosted" and route.fallback == "error":
            raise RouterError("self_hosted_unavailable", "자체 호스팅 모델 호출이 모두 실패했습니다",
                              "민감 요청은 외부 모델로 보내지 않습니다. 잠시 후 다시 시도해 주세요", True)
        if last is not None and last.status == 429:
            raise RouterError("upstream_rate_limited", "모델 호출 한도를 넘었습니다", "잠시 후 다시 시도해 주세요", True)
        raise RouterError("internal", f"모델 호출 실패: {last}", "잠시 후 다시 시도해 주세요", True)


class RoutedModel:
    """에이전트 루프의 모델 인터페이스(complete)를 라우터에 잇는 어댑터. L0 정책 프롬프트를 시스템 메시지로 붙인다."""

    name = "routed-model"

    def __init__(self, router: ModelRouter, role: str = "reasoning") -> None:
        """라우터와 역할(기본 reasoning)."""
        self.router, self.role = router, role
        self.system = SYSTEM_PROMPT.read_text(encoding="utf-8")

    def complete(self, messages: list[dict], tools: list[dict] | None = None, sensitivity: str = "normal"):
        """라우터로 호출하고 결과를 ModelReply 로 바꾼다."""
        from services.agent.fake_model import ModelReply  # 순환 의존 방지(에이전트 ↔ 라우터)
        out = self.router.complete(self.role, sensitivity, [{"role": "system", "content": self.system}] + messages,
                                   tools or [])
        r = out["reply"]
        return ModelReply(r.get("stop_reason", "end_turn"), text=r.get("text", ""), kind=r.get("kind", "answer"),
                          cites=r.get("cites", []))
