"""CI/CD 워크플로 정적 시험 — 게이트 순서·OIDC·비밀 평문 없음(PPT 21·22·60장, RTB-6)."""
import re

from _helpers import ROOT

WF = ROOT / ".github" / "workflows"


def _text(name):
    return (WF / name).read_text(encoding="utf-8")


def test_pr_gates_cover_runnable_gates_in_order():
    t = _text("pr-gates.yml")
    order = ["RG-01", "RG-14 추적성", "RG-14 SBOM", "주석 게이트", "판독 기록", "RG-04", "RG-07", "RG-08", "PROD 빌드"]
    pos = [t.index(k) for k in order]
    assert pos == sorted(pos), order
    assert "workflow_call" in t                                   # 릴리스가 같은 게이트를 재사용
    assert "permissions:\n  contents: read" in t


def test_release_uses_oidc_and_no_plaintext_secrets():
    t = _text("release.yml")
    assert "id-token: write" in t and "azure/login@v2" in t
    for k in ("AZURE_CLIENT_ID", "AZURE_TENANT_ID", "AZURE_SUBSCRIPTION_ID"):
        assert f"${{{{ vars.{k} }}}}" in t                         # 비밀이 아닌 식별자 → Variables
    assert "client-secret" not in t and "creds:" not in t        # 클라이언트 시크릿 로그인 금지
    assert not re.search(r"(password|secret|key)\s*[:=]\s*['\"][^'\"$]{6,}", t, re.I)


def test_release_order_whatif_build_staging_smoke_swap_observe():
    t = _text("release.yml")
    t = t[t.index("\njobs:"):]                                    # 머리 주석의 낱말이 아니라 실제 단계 순서를 본다
    order = ["uses: ./.github/workflows/pr-gates.yml", "whatif_gate.py", "az acr build", "--slot staging",
             "proof/smoke_dev.py", "slot swap", "sleep 300", "오류율 1% 초과 — 재스왑(롤백)"]
    pos = [t.index(k) for k in order]
    assert pos == sorted(pos), order
    assert "environment: ${{ inputs.environment }}" in t          # prod 는 Environment 보호 규칙(RG-12)


def test_container_images_run_as_non_root_and_prod_uses_stripped_build():
    d = ROOT / "infra" / "docker"
    dev = (d / "chat-api.Dockerfile").read_text(encoding="utf-8")
    prod = (d / "chat-api.prod.Dockerfile").read_text(encoding="utf-8")
    for t in (dev, prod):
        assert "USER 10001" in t and "useradd" in t                      # 비루트(PPT 21장)
        assert "ENV" in t and not re.search(r"(KEY|TOKEN|PASSWORD|SECRET)\s*=", t)
    assert "COPY services/ services/" in dev and "build/prod/services" not in dev
    assert "COPY build/prod/services/ services/" in prod                  # PROD 는 주석 제거본만
