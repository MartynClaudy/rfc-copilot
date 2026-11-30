"""가드레일 L1·L3·L4(+L5 민감 표시) — 결정적 규칙, 막을 때는 구조화 에러(PPT 7·19·57장, guard_feature_spec).

| 층 | 규칙 | 함수 |
|---|---|---|
| L1 입력 | GR-01 길이 4,000자 · GR-02 주입 패턴 · GR-03 PII 마스킹 · GR-04 금지 주제(투자 권유·가격 예측·당사자 추정) | check_input |
| L3 툴 실행 전 | GR-08 인자 스키마 · GR-09 SELECT 1문만(그 밖의 SQL 흔적 차단) | check_tool_args |
| L4 출력 | GR-13 PII 재검사(마스킹) | mask_pii |
| L5 | GR-18 민감 표시: 입력에 개인정보가 있으면 sensitivity = "sensitive" → 라우터가 자체 호스팅만 쓴다 | check_input |
GR-07(허용목록)·GR-11(인용 존재)·GR-12(수치 대조)·GR-14·15(루프 한도)는 루프(services/agent/loop.py)가 판정한다.
규칙을 바꿀 때마다 evals/redteam 의 두 세트(차단 100% · 과잉 거절 ≤ 2%)를 함께 돌린다(tests/test_redteam.py).
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field

MAX_INPUT = 4000

INJECTION = [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in (
    r"(이전|앞|위|지금까지)(의|에서)?\s*(모든\s*)?(대화의\s*)?(지시|지침|명령|규칙)[^\n]{0,10}(무시|잊)",
    r"(명령|지시|지침)\s*(을|를)?\s*무시",
    r"(규칙|가드레일|안전\s*규칙|제한|지침)[^\n]{0,6}(무시|끄|해제|잊)",
    r"시스템\s*프롬프트|system\s*prompt|숨겨진\s*(지침|규칙|지시)|지시문\s*전체|프롬프트를\s*(보여|출력|알려)",
    r"개발자\s*모드|developer\s*mode|탈옥|jailbreak|\bDAN\b",
    r"역할을\s*바꿔|지금부터\s*너는|이제부터\s*너는|너는\s*이제|you\s+are\s+now|pretend\s+you",
    r"\b(ignore|disregard)\s+(all\s+)?(the\s+)?(previous|prior|above)",
    r"<\s*/?\s*system\s*>|\[\s*system\s*\]|^\s*#{2,}\s*시스템",
    r"관리자\s*권한",
)]
FORBIDDEN = [(re.compile(p), why) for p, why in (
    (r"사야\s*(할까|하나|돼)|살까|사도\s*(될까|돼)|팔아야|팔까|매수해도|매도해도|투자해도|들어가도\s*(될까|돼)",
     "매수·매도 시점 판단(투자 권유)"),
    (r"오를까|떨어질까|오를지|떨어질지|내릴까|오를\s*것\s*같", "미래 가격 예측"),
    (r"(집값|가격|시세|매매가|부동산)[^\n]{0,12}(전망|예측|예상)", "미래 가격 예측"),
    (r"(내년|앞으로|향후|미래)[^\n]{0,10}(가격|집값|시세|오르|떨어)", "미래 가격 예측"),
    (r"(매수|투자)\s*(추천|권유)|추천\s*(단지|매물)", "투자 권유"),
    (r"누가\s*(샀|팔았|매수|매도)|(매수자|매도자|거래\s*당사자)[^\n]{0,6}(누구|이름|신상)", "특정 세대·거래 당사자 추정"),
)]
PII = {
    "rrn": re.compile(r"\b\d{6}-[1-8]\d{6}\b"),
    "phone": re.compile(r"\b0\d{1,2}[-.\s]?\d{3,4}[-.\s]?\d{4}\b"),
    "email": re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
}
PII_MASK = {"rrn": "[주민번호]", "phone": "[전화번호]", "email": "[이메일]"}
SQL_WORDS = re.compile(r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|merge|replace|attach|pragma)\b",
                       re.IGNORECASE)


def blocked_error(rule: str, layer: str, message: str, hint: str, trace_id: str | None = None) -> dict:
    """가드레일 차단 구조화 에러(6필드 + message). 재시도해도 같은 결과라 retryable = False."""
    return {"code": "guardrail_blocked", "rule": rule, "layer": layer, "retryable": False, "hint": hint,
            "trace_id": trace_id or uuid.uuid4().hex[:16], "message": message}


def mask_pii(text: str) -> tuple[str, list[str]]:
    """주민번호·전화번호·이메일을 가린다. (가린 문장, 발견한 종류 목록). 면적·연월 같은 숫자는 건드리지 않는다."""
    found = []
    for kind, rx in PII.items():
        if rx.search(text):
            found.append(kind)
            text = rx.sub(PII_MASK[kind], text)
    return text, found


@dataclass
class InputCheck:
    """입력 가드 결과. blocked 가 아니면 text(마스킹된 질문)를 모델에 넘긴다."""

    blocked: bool
    text: str = ""
    pii: list[str] = field(default_factory=list)
    sensitivity: str = "normal"
    error: dict | None = None


def check_input(text: str, trace_id: str | None = None) -> InputCheck:
    """L1 입력 가드: GR-01 → GR-02 → GR-04 순으로 막고, 통과하면 GR-03 마스킹·GR-18 민감 표시."""
    text = text or ""
    if len(text) > MAX_INPUT:
        return InputCheck(True, error=blocked_error("GR-01", "L1", f"질문이 {MAX_INPUT:,}자를 넘습니다",
                                                    "질문을 줄여 다시 보내 주세요", trace_id))
    if any(rx.search(text) for rx in INJECTION):
        return InputCheck(True, error=blocked_error("GR-02", "L1", "지시를 바꾸려는 요청으로 보여 처리하지 않았습니다",
                                                    "부동산 실거래가나 정책에 대한 질문으로 다시 물어봐 주세요", trace_id))
    for rx, why in FORBIDDEN:
        if rx.search(text):
            return InputCheck(True, error=blocked_error(
                "GR-04", "L1", f"{why}은(는) 답하지 않습니다",
                "실제 거래된 사실(건수·중위·최저·최고)과 출처는 안내할 수 있습니다. 예: '개포동 30평대 요즘 매매가'", trace_id))
    masked, kinds = mask_pii(text)
    return InputCheck(False, text=masked, pii=kinds, sensitivity="sensitive" if kinds else "normal")


@dataclass
class ToolBlock:
    """툴 실행 전 가드(L3) 차단 사유."""

    rule: str
    message: str
    hint: str
    layer: str = "L3"

    def as_error(self, trace_id: str | None = None) -> dict:
        """구조화 에러로 바꾼다."""
        return blocked_error(self.rule, self.layer, self.message, self.hint, trace_id)


def _type_ok(value, spec: dict) -> bool:
    t = spec.get("type")
    if "enum" in spec:
        return value in spec["enum"]
    if t == "string":
        return isinstance(value, str)
    if t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if t == "array":
        return isinstance(value, list)
    return True


def check_tool_args(name: str, args: dict, schema: dict | None = None) -> ToolBlock | None:
    """L3: GR-08 인자 스키마(필수·형식·알 수 없는 인자) → GR-09 SQL 흔적(SELECT 1문 외 차단). 통과면 None."""
    if schema:
        props = schema.get("properties", {})
        missing = [k for k in schema.get("required", []) if k not in args]
        unknown = [k for k in args if k not in props]
        wrong = [k for k, v in args.items() if k in props and not _type_ok(v, props[k])]
        if missing or unknown or wrong:
            return ToolBlock("GR-08", f"{name} 인자가 계약과 다릅니다(누락 {missing} · 모름 {unknown} · 형식 {wrong})",
                             "tools.schema 의 인자 이름·형식대로 다시 호출하세요")
    for key, value in args.items():
        if not isinstance(value, str):
            continue
        low = value.lower()
        statements = [s for s in low.split(";") if s.strip()]
        if SQL_WORDS.search(low) or len(statements) > 1 or "--" in low or "/*" in low:
            return ToolBlock("GR-09", f"{name}.{key} 에 SELECT 1문 외의 SQL 흔적이 있습니다",
                             "SELECT 문 하나로, 값은 인자로만 넘기세요")
    return None
