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


def test_workload_template_grants_no_push_role():
    """결정 X9: 이미지 푸시 권한(AcrPush)은 워크로드 템플릿이 아니라 배포 주체 템플릿(infra/bootstrap)만 준다."""
    for rel in ("main.bicep", "main.dev.bicepparam", "modules/app.bicep"):
        b = _b(rel)
        assert "deployPrincipalId" not in b and "8311e382-0749-4cb8-b61a-304f252e45ec" not in b, rel
    main = _b("main.bicep")
    assert "output acrName string" in main and "output appInsightsName string" in main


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
    assert "param runnerSshPublicKey = ''" in p
    assert "PRIVATE KEY" not in p and not re.search(r"ghp_|github_pat_|ghs_", p)


# ── 결정 X9: GitHub OIDC 배포 주체(환경별 관리 ID) ────────────────────────────────
OWNER = "8e3af657-a8ff-443c-a75c-2fe8c4bcb635"
CONTRIBUTOR = "b24988ac-6180-42a0-ab88-20f7382dd24c"
UAA = "18d7d88d-d35e-4fb5-a5c3-7773c20a72d9"
RBAC_ADMIN = "f58310d9-a9f6-439a-9e8d-f62e7b41a168"


def test_deploy_identity_federation_is_environment_scoped():
    b = _b("bootstrap/deploy-identity.bicep")
    assert "userAssignedIdentities/federatedIdentityCredentials" in b
    assert "issuer: 'https://token.actions.githubusercontent.com'" in b
    assert "subject: 'repo:${githubRepo}:environment:${env}'" in b              # 브랜치·PR subject 없음
    assert b.count("subject:") == 1 and "'api://AzureADTokenExchange'" in b
    assert "Microsoft.Graph" not in b and "passwordCredentials" not in b       # 앱 등록·시크릿 없음


def test_deploy_identity_roles_are_least_privilege():
    b = _b("bootstrap/deploy-identity.bicep")
    for rid in (OWNER, CONTRIBUTOR, UAA, RBAC_ADMIN):
        assert rid not in b, rid                                               # 넓은 역할·역할 관리 권한 없음
    assigns = re.findall(r"resource (\w+) 'Microsoft.Authorization/roleAssignments@", b)
    assert sorted(assigns) == ["monitorAssign", "pushAssign", "webAssign", "whatIfAssign"]
    for name, scope in (("pushAssign", "scope: acr"), ("webAssign", "scope: web"), ("monitorAssign", "scope: appi")):
        block = b[b.index(f"resource {name} "):]
        assert scope in block[:block.index("properties:")], name               # 리소스 단위 범위
    role = b[b.index("resource whatIfRole "):b.index("resource acr ")]
    actions = re.findall(r"'([^']+)'", role[role.index("actions: ["):role.index("notActions")])
    assert actions == ["*/read", "Microsoft.Resources/deployments/*"]          # 리소스 쓰기 없음
    assert "assignableScopes: [\n      resourceGroup().id" in role


def test_release_whatif_uses_read_level_validation():
    rel = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    w = rel[rel.index("az deployment group what-if"):rel.index("whatif_gate.py")]
    assert "--validation-level ProviderNoRbac" in w
    assert "AZURE_CLIENT_ID(infra/bootstrap/deploy-identity.bicep" in rel


def test_optional_data_services_default_on_and_dev_off():
    """결정 X10·X11: PostgreSQL·Redis 는 기본 생성(운영 정본), dev 데모 파라미터만 끈다 — 끈 채로 정본이 바뀌지 않게."""
    main = _b("main.bicep")
    assert "param enablePostgres bool = true" in main and "param enableRedis bool = true" in main
    dev = _b("main.dev.bicepparam")
    assert "param enablePostgres = false" in dev and "param enableRedis = false" in dev
    data = _b("modules/data.bicep")
    for res in ("resource pg ", "resource redis ", "resource redisAccess ", "module redisPe "):
        head = data[data.index(res):data.index("{", data.index(res))]
        assert "if (enable" in head, res



def test_external_api_key_is_key_vault_reference_only():
    """R-ONE 키는 앱 설정에 Key Vault 참조로만 들어가고, IaC 어디에도 값이 없다(결정 X12 · RTB-6)."""
    main = _b("main.bicep")
    assert "RONE_API_KEY: '@Microsoft.KeyVault(SecretUri=${security.outputs.uri}secrets/${roneKeySecretName}/)'" in main
    assert "param roneKeySecretName string = ''" in main and "empty(roneKeySecretName) ? {}" in main   # 이름이 없으면 설정도 없음
    dev = _b("main.dev.bicepparam")
    assert "param roneKeySecretName = 'rone-api-key'" in dev and "param molitKeySecretName = 'molit-api-key'" in dev
    assert "DATA_GO_KR_API_KEY: '@Microsoft.KeyVault(SecretUri=${security.outputs.uri}secrets/${molitKeySecretName}/)'" in main
    assert not re.search(r"RONE_API_KEY\s*=|[0-9a-f]{32,}", dev)            # 키 값·긴 16진 문자열 없음
    app = _b("modules/app.bicep")
    assert "keyVaultReferenceIdentity: uamiId" in app and "vnetRouteAllEnabled: true" in app   # 참조는 uami·VNet 경유
