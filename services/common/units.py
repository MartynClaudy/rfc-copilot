"""금액·면적 정합 규칙 — 이 저장소에서 단위 변환은 여기 한 곳에만 둔다(CLAUDE.md · @db-dev 소유).

근거: PPT 30·63장(금액 = 원 단위 정수, 82,500만원 → 825000000), 부동산_하이브리드RAG_검토.md(평 = ㎡/3.305785).
"""
from __future__ import annotations

PYEONG_M2 = 3.305785  # 1평 = 3.305785㎡ (검토 문서 기준, PPT 30장 "25.4평" 표기는 계수 미표기)


def amount_won(manwon_text: str) -> int:
    """실거래가 API 의 만원 단위 문자열("82,500")을 원 단위 정수(825000000)로 바꾼다. 0 이하·숫자 아님은 ValueError."""
    digits = (manwon_text or "").strip().replace(",", "")
    if not digits.isdigit():
        raise ValueError(f"금액 형식이 아닙니다: {manwon_text!r}")
    value = int(digits) * 10_000
    if value <= 0:
        raise ValueError(f"금액은 0보다 커야 합니다: {manwon_text!r}")
    return value


def pyeong(area_m2: float) -> float:
    """전용면적(㎡)을 평으로 바꿔 소수 첫째 자리로 반올림한다."""
    return round(area_m2 / PYEONG_M2, 1)


def format_won(won: int) -> str:
    """원 단위 정수를 답변 표기("8억 2,500만 원", "25억 원", "9,800만 원")로 바꾼다. 만 원 미만은 버리지 않고 원으로 덧붙인다."""
    if won < 0:
        raise ValueError("음수 금액은 표기하지 않습니다")
    eok, rest = divmod(won, 100_000_000)
    man, won_rest = divmod(rest, 10_000)
    parts = []
    if eok:
        parts.append(f"{eok:,}억")
    if man:
        parts.append(f"{man:,}만")
    if won_rest or not parts:
        parts.append(f"{won_rest:,}")
    return " ".join(parts) + " 원"
