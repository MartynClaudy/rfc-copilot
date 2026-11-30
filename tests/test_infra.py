"""IaC 정적 시험 — ACR 사설화(결정 X8, D-ACR)와 VNet 자체 호스팅 러너의 격리(PPT 14·21장 RTB-5·6)."""
import re

from _helpers import ROOT

INFRA = ROOT / "infra"


def _b(rel):
    return (INFRA / rel).read_text(encoding="utf-8")


def test_acr_is_private_only_with_private_endpoint():
    app = _b("modules/app.bicep")
    acr = app[app.index("resource acr "):app.index("resource acrPull ")]
    assert "publicNetworkAccess: 'Disabled'" in acr and "adminUserEnabled: false" in acr
    assert "acrPublicNetworkAccess" not in app + _b("main.bicep") + _b("main.dev.bicepparam")   # 파라미터로 열 수 없다
    pe = app[app.index("module acrPe "):]
    assert "groupId: 'registry'" in pe and "subnetId: peSubnetId" in pe and "privateDnsZoneId: acrDnsZoneId" in pe
    net = _b("modules/network.bicep")
    assert "'privatelink.azurecr.io'" in net and "acr: zones[6].id" in net


def test_acr_push_role_is_scoped_and_conditional():
    app = _b("modules/app.bicep")
    push = app[app.index("resource acrPush "):app.index("module acrPe ")]
    assert "if (!empty(deployPrincipalId))" in push and "scope: acr" in push   # 레지스트리 범위 · 주체 없으면 안 만든다
    assert "acrPushRoleId" in push and "8311e382-0749-4cb8-b61a-304f252e45ec" in app


def test_runner_vm_has_no_public_ip_and_no_password():
    r = _b("modules/runner.bicep")
    assert "publicIPAddress:" not in r.replace("// publicIPAddress", "")          # 공인 IP 없음
    assert "disablePasswordAuthentication: true" in r and "adminPassword" not in r
    assert "securityType: 'TrustedLaunch'" in r and "secureBootEnabled: true" in r
    assert "patchMode: 'AutomaticByPlatform'" in r
    assert "identity:" not in r                                                   # VM 에 Azure 권한 없음(OIDC 주체만)
    assert "loadTextContent('../runner/cloud-init.yaml')" in r


def test_runner_egress_only_through_nat_on_runner_subnet():
    net = _b("modules/network.bicep")
    assert "name: 'snet-runner'" in net and "prefix: '10.40.10.0/27'" in net
    assert "natGateway: enableRunnerEgress && s.name == 'snet-runner'" in net    # NAT 는 러너 서브넷에만
    assert "output runnerSubnetId string = vnet.properties.subnets[4].id" in net
    prefixes = re.findall(r"prefix: '([\d./]+)'", net)
    assert len(prefixes) == len(set(prefixes)) == 5


def test_runner_bootstrap_has_no_token_and_registration_verifies_hash():
    ci = _b("runner/cloud-init.yaml")
    assert "config.sh" not in ci and "TOKEN" not in ci.upper().replace("# ", "")  # 등록·토큰은 cloud-init 에 없다
    assert "signed-by=/etc/apt/keyrings/microsoft.gpg" in ci                     # 서명 저장소에서만 설치
    reg = _b("runner/register-runner.sh")
    assert "sha256sum -c" in reg and "set +x" in reg
    assert "--labels rfc-vnet" in reg and "https://github.com/*/*" in reg        # 저장소 단위 · 레이블 고정
    assert "echo \"$RUNNER_TOKEN" not in reg and "echo $RUNNER_TOKEN" not in reg


def test_runner_params_hold_no_secrets():
    p = _b("main.dev.bicepparam")
    assert "param runnerSshPublicKey = ''" in p and "param deployPrincipalId = ''" in p
    assert "PRIVATE KEY" not in p and not re.search(r"ghp_|github_pat_|ghs_", p)
