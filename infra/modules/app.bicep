// app.bicep — RI-02 ACR · RI-01 App Service(chat-api, prod + staging 슬롯) · RI-14 Container Apps 환경
// (PPT 8장 카나리 · 14장 배치 · 21장 RTB-1 · RTB-5 · RTB-6)
// 왜: chat-api 컨테이너를 VNet 통합(snet-app, route all)으로 돌려 모든 아웃바운드가 PE 를 타게 하고,
//     staging 슬롯으로 카나리·스왑(10% 반영, 10분 내 롤백)을 한다. 잡(retrieval · alert · ingest)은
//     내부 전용 Container Apps 환경에서 돈다 — 앱·잡 정의는 이 IaC 범위 밖(환경까지만).
// ACR(결정 X8): 관리자 계정 끔, 공용 접근 Disabled 고정(파라미터로 열 수 없음), Private Endpoint(snet-pe) +
//   privatelink.azurecr.io 로만 닿는다. 풀 = App Service VNet 이미지 풀(uami AcrPull),
//   푸시 = VNet 안 자체 호스팅 러너(runner.bicep)에서 OIDC 로그인한 배포 주체(AcrPush, deployPrincipalId 가 있을 때만).
// chat-api 사용자 진입(RTB-1)은 HTTPS + Entra 인증 — 웹앱 공용 인바운드는 진입점이므로 유지한다(Easy Auth 설정은 앱 등록 후).

@description('배치 위치')
param location string

@description('공통 태그')
param tags object

@description('ACR 이름(전역 고유, 영숫자)')
param acrName string

@description('snet-pe 서브넷 ID(ACR Private Endpoint)')
param peSubnetId string

@description('privatelink.azurecr.io 사설 DNS 영역 ID')
param acrDnsZoneId string

@description('GitHub OIDC 배포 주체의 principalId(비밀 아님). 비우면 AcrPush 를 만들지 않는다 — 배포 전 승인 절차로 채운다')
param deployPrincipalId string

@description('App Service Plan 이름')
param planName string

@description('App Service Plan SKU(배포 슬롯이 필요해 Premium v3)')
@allowed([
  'P0v3'
  'P1v3'
  'P2v3'
  'P3v3'
])
param planSku string

@description('Web App 이름(전역 고유)')
param webAppName string

@description('chat-api 이미지 저장소:태그(ACR 안 경로)')
param chatApiImage string

@description('chat-api 컨테이너 수신 포트')
param chatApiPort int

@description('Container Apps 관리 환경 이름')
param acaEnvName string

@description('snet-app 서브넷 ID')
param appSubnetId string

@description('snet-aca 서브넷 ID')
param acaSubnetId string

@description('관리 ID 리소스 ID')
param uamiId string

@description('관리 ID 클라이언트 ID(DefaultAzureCredential 선택용, 비밀 아님)')
param uamiClientId string

@description('관리 ID principalId')
param uamiPrincipalId string

@description('App Insights 이름(같은 리소스 그룹)')
param appInsightsName string

@description('Log Analytics 작업 영역 ID')
param workspaceId string

@description('App Service 진단 설정 생성 여부')
param enableAppDiagnostics bool

@description('앱 설정으로 넘길 비밀 아닌 엔드포인트 값(이름 → 값)')
param endpointSettings object

// 내장 역할: AcrPull(앱 이미지 풀) · AcrPush(러너 이미지 푸시)
var acrPullRoleId = '7f951dda-4ed3-4680-a7ca-43fe172d538d'
var acrPushRoleId = '8311e382-0749-4cb8-b61a-304f252e45ec'

resource appi 'Microsoft.Insights/components@2020-02-02' existing = {
  name: appInsightsName
}

// ── RI-02 ACR ─────────────────────────────────────────────────────
resource acr 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: acrName
  location: location
  tags: tags
  sku: {
    name: 'Premium'
  }
  properties: {
    // 관리자 계정 끔(익명 풀은 기본값 꺼짐 — 이 API 버전에는 속성 없음)
    adminUserEnabled: false
    dataEndpointEnabled: false
    publicNetworkAccess: 'Disabled'
    networkRuleBypassOptions: 'AzureServices'
    zoneRedundancy: 'Disabled'
  }
}

resource acrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(acr.id, uamiPrincipalId, acrPullRoleId)
  scope: acr
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPullRoleId)
    principalId: uamiPrincipalId
    principalType: 'ServicePrincipal'
  }
}

// 배포 주체(GitHub OIDC)에 AcrPush — 이 레지스트리 범위만
resource acrPush 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(deployPrincipalId)) {
  name: guid(acr.id, deployPrincipalId, acrPushRoleId)
  scope: acr
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPushRoleId)
    principalId: deployPrincipalId
    principalType: 'ServicePrincipal'
  }
}

// ACR Private Endpoint(결정 X8) — 레지스트리·데이터 엔드포인트 A 레코드가 privatelink.azurecr.io 에 자동 등록된다
module acrPe 'private-endpoint.bicep' = {
  name: 'pe-acr'
  params: {
    location: location
    tags: tags
    name: '${acrName}-pe'
    subnetId: peSubnetId
    targetResourceId: acr.id
    groupId: 'registry'
    privateDnsZoneId: acrDnsZoneId
  }
}

// ── RI-01 App Service ─────────────────────────────────────────────
resource plan 'Microsoft.Web/serverfarms@2024-04-01' = {
  name: planName
  location: location
  tags: tags
  kind: 'linux'
  sku: {
    name: planSku
  }
  properties: {
    reserved: true
  }
}

// 앱 설정 — 키·연결 문자열·비밀번호 없음. App Insights 는 Entra 인증(uami)으로 수집한다.
var baseAppSettings = [
  {
    name: 'WEBSITES_PORT'
    value: string(chatApiPort)
  }
  {
    name: 'AZURE_CLIENT_ID'
    value: uamiClientId
  }
  {
    name: 'APPLICATIONINSIGHTS_CONNECTION_STRING'
    value: appi.properties.ConnectionString
  }
  {
    name: 'APPLICATIONINSIGHTS_AUTHENTICATION_STRING'
    value: 'Authorization=AAD;ClientId=${uamiClientId}'
  }
]
var endpointAppSettings = [
  for s in items(endpointSettings): {
    name: s.key
    value: s.value
  }
]

var siteConfig = {
  linuxFxVersion: 'DOCKER|${acr.properties.loginServer}/${chatApiImage}'
  acrUseManagedIdentityCreds: true
  acrUserManagedIdentityID: uamiClientId
  alwaysOn: true
  ftpsState: 'Disabled'
  minTlsVersion: '1.2'
  scmMinTlsVersion: '1.2'
  http20Enabled: true
  vnetRouteAllEnabled: true
  healthCheckPath: '/v1/healthz' // services/api/server.py 의 헬스 경로와 같아야 한다(tests/test_workflows.py)
  appSettings: concat(baseAppSettings, endpointAppSettings)
}

// 접근 제한(결정 X7): 운영 슬롯은 사용자 진입점(RTB-1)이라 공개, 배포 콘솔(SCM/Kudu)은 거부.
// staging 슬롯은 앱·SCM 모두 기본 거부 — 릴리스 스모크 동안만 러너 IP 를 임시 허용한다(release.yml).
// IP 제한은 슬롯에 고정되는 설정이라 스왑해도 운영 ↔ staging 사이로 옮겨지지 않는다.
var prodSiteConfig = union(siteConfig, {
  ipSecurityRestrictionsDefaultAction: 'Allow'
  scmIpSecurityRestrictionsDefaultAction: 'Deny'
  scmIpSecurityRestrictionsUseMain: false
})

var stagingSiteConfig = union(siteConfig, {
  ipSecurityRestrictionsDefaultAction: 'Deny'
  scmIpSecurityRestrictionsDefaultAction: 'Deny'
  scmIpSecurityRestrictionsUseMain: false
})

resource web 'Microsoft.Web/sites@2024-04-01' = {
  name: webAppName
  location: location
  tags: tags
  kind: 'app,linux,container'
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${uamiId}': {}
    }
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    clientAffinityEnabled: false
    keyVaultReferenceIdentity: uamiId
    virtualNetworkSubnetId: appSubnetId
    vnetImagePullEnabled: true
    siteConfig: prodSiteConfig
  }
  dependsOn: [
    acrPull
  ]
}

// 게시 자격 증명(FTP · SCM 기본 인증) 끔 — 배포는 OIDC(RTB-6)만
resource webFtpPolicy 'Microsoft.Web/sites/basicPublishingCredentialsPolicies@2024-04-01' = {
  parent: web
  name: 'ftp'
  properties: {
    allow: false
  }
}

resource webScmPolicy 'Microsoft.Web/sites/basicPublishingCredentialsPolicies@2024-04-01' = {
  parent: web
  name: 'scm'
  properties: {
    allow: false
  }
}

// staging 슬롯 — 운영과 동일 설정(카나리 · 스왑)
resource staging 'Microsoft.Web/sites/slots@2024-04-01' = {
  parent: web
  name: 'staging'
  location: location
  tags: tags
  kind: 'app,linux,container'
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${uamiId}': {}
    }
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    clientAffinityEnabled: false
    keyVaultReferenceIdentity: uamiId
    virtualNetworkSubnetId: appSubnetId
    vnetImagePullEnabled: true
    siteConfig: stagingSiteConfig
  }
}

resource stagingFtpPolicy 'Microsoft.Web/sites/slots/basicPublishingCredentialsPolicies@2024-04-01' = {
  parent: staging
  name: 'ftp'
  properties: {
    allow: false
  }
}

resource stagingScmPolicy 'Microsoft.Web/sites/slots/basicPublishingCredentialsPolicies@2024-04-01' = {
  parent: staging
  name: 'scm'
  properties: {
    allow: false
  }
}

// 진단 설정(선택) — HTTP · 콘솔 · 앱 로그를 작업 영역으로
resource webDiag 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = if (enableAppDiagnostics) {
  name: 'to-law'
  scope: web
  properties: {
    workspaceId: workspaceId
    logs: [
      {
        category: 'AppServiceHTTPLogs'
        enabled: true
      }
      {
        category: 'AppServiceConsoleLogs'
        enabled: true
      }
      {
        category: 'AppServiceAppLogs'
        enabled: true
      }
    ]
  }
}

// ── RI-14 Container Apps 관리 환경(내부 전용) ────────────────────────
// 워크로드 프로필 환경 → snet-aca 에 Microsoft.App/environments 위임 필요(network 모듈에서 설정).
// 로그는 공유 키가 필요한 log-analytics 대상 대신 azure-monitor + 진단 설정으로 보낸다(키 0개).
resource acaEnv 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: acaEnvName
  location: location
  tags: tags
  properties: {
    vnetConfiguration: {
      infrastructureSubnetId: acaSubnetId
      internal: true
    }
    workloadProfiles: [
      {
        name: 'Consumption'
        workloadProfileType: 'Consumption'
      }
    ]
    appLogsConfiguration: {
      destination: 'azure-monitor'
    }
    zoneRedundant: false
  }
}

resource acaDiag 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-law'
  scope: acaEnv
  properties: {
    workspaceId: workspaceId
    logs: [
      {
        categoryGroup: 'allLogs'
        enabled: true
      }
    ]
  }
}

output acrLoginServer string = acr.properties.loginServer
output webAppName string = web.name
output webAppHostName string = web.properties.defaultHostName
output acaEnvId string = acaEnv.id
