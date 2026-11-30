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
    order = ["uses: ./.github/workflows/pr-gates.yml", "whatif_gate.py", "docker push", "--slot staging",
             "proof/smoke_dev.py", "slot swap", "sleep 300", "오류율 1% 초과 — 재스왑(롤백)"]
    pos = [t.index(k) for k in order]
    assert pos == sorted(pos), order
    assert "environment: ${{ inputs.environment }}" in t          # prod 는 Environment 보호 규칙(RG-12)


def test_staging_smoke_allowance_is_temporary_and_always_removed():
    """결정 X7: staging 은 기본 거부 — 스모크 직전에 러너 IP /32 허용, 스모크 뒤 항상 제거, 그 다음에 스왑."""
    t = _text("release.yml")
    t = t[t.index("\njobs:"):]
    order = ["access-restriction add", "proof/smoke_dev.py", "access-restriction remove", "slot swap"]
    pos = [t.index(k) for k in order]
    assert pos == sorted(pos), order
    removal = t[t.index("staging 임시 허용 제거"):t.index("access-restriction remove")]
    assert "if: always()" in removal                                      # 스모크가 실패해도 허용 규칙이 남지 않는다
    assert '"${RUNNER_IP}/32"' in t and "--slot staging" in t[t.index("access-restriction add"):]


def test_app_service_access_restrictions_and_health_path():
    """운영 슬롯은 사용자 진입점(RTB-1)이라 공개·SCM 거부, staging 은 앱·SCM 모두 기본 거부. 헬스 경로는 서버와 같다."""
    b = (ROOT / "infra" / "modules" / "app.bicep").read_text(encoding="utf-8")
    prod = b[b.index("var prodSiteConfig"):b.index("var stagingSiteConfig")]
    stg = b[b.index("var stagingSiteConfig"):b.index("resource web ")]
    assert "ipSecurityRestrictionsDefaultAction: 'Allow'" in prod and "scmIpSecurityRestrictionsDefaultAction: 'Deny'" in prod
    assert "ipSecurityRestrictionsDefaultAction: 'Deny'" in stg and "scmIpSecurityRestrictionsDefaultAction: 'Deny'" in stg
    assert "scmIpSecurityRestrictionsUseMain: false" in prod and "scmIpSecurityRestrictionsUseMain: false" in stg
    assert "siteConfig: prodSiteConfig" in b and "siteConfig: stagingSiteConfig" in b
    path = re.search(r"healthCheckPath: '([^']+)'", b).group(1)
    server = (ROOT / "services" / "api" / "server.py").read_text(encoding="utf-8")
    assert f'path == "{path}"' in server, path                            # Bicep 헬스 경로 ↔ 서버 라우트
    assert f"{path}" in (ROOT / "proof" / "smoke_dev.py").read_text(encoding="utf-8")


def test_only_release_build_runs_on_vnet_runner():
    """결정 X8: 이미지 빌드·푸시만 VNet 자체 호스팅 러너(rfc-vnet). PR 게이트·배포는 호스티드 러너 — 포크 PR 코드가 VNet 에 닿지 않는다."""
    gates = _text("pr-gates.yml")
    assert "self-hosted" not in gates and "rfc-vnet" not in gates
    rel = _text("release.yml")
    jobs = rel[rel.index("\njobs:"):]
    build = jobs[jobs.index("\n  build:"):jobs.index("\n  deploy:")]
    deploy = jobs[jobs.index("\n  deploy:"):]
    assert "runs-on: [self-hosted, linux, rfc-vnet]" in build
    assert "self-hosted" not in deploy
    assert "az acr build" not in rel                                      # ACR Tasks 경로를 쓰지 않는다
    steps = ["az acr login", "docker build", "docker push", "러너 정리"]
    pos = [build.index(k) for k in steps]
    assert pos == sorted(pos), steps
    cleanup = build[build.index("러너 정리"):]
    assert "if: always()" in cleanup and "az logout" in cleanup and "docker logout" in cleanup


def test_container_images_run_as_non_root_and_prod_uses_stripped_build():
    d = ROOT / "infra" / "docker"
    dev = (d / "chat-api.Dockerfile").read_text(encoding="utf-8")
    prod = (d / "chat-api.prod.Dockerfile").read_text(encoding="utf-8")
    for t in (dev, prod):
        assert "USER 10001" in t and "useradd" in t                      # 비루트(PPT 21장)
        assert "ENV" in t and not re.search(r"(KEY|TOKEN|PASSWORD|SECRET)\s*=", t)
    assert "COPY services/ services/" in dev and "build/prod/services" not in dev
    assert "COPY build/prod/services/ services/" in prod                  # PROD 는 주석 제거본만
