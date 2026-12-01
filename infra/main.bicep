// main.bicep — RealField Copilot(RFC) Azure 배치 (PPT 8장 운영 · 14장 배치 · 21장 신뢰 경계 정본)
// 범위: 리소스 그룹. 명세: sdd/01_planning/06_iac/README.md (RFC-IAC-01)
// 원칙: VNet 서브넷 4개 · Private Endpoint 5개 · 공용 접근 0개 · 앱은 관리 ID(uami)로 키 없이 접근.
// 결정 X8(D-ACR): PPT 에 더해 ACR PE 1개(→ PE 6 · 사설 DNS 7)와 러너 서브넷(snet-runner) · 자체 호스팅 러너 VM · NAT Gateway 를 둔다.
//
// 의도적으로 만들지 않은 것(결정 대기 — README 의 "만들지 않은 것" 표와 같음):
// - RI-06 자체 호스팅 VM(민감 요청 전용 모델): 결정 D5(모델·호스팅) 대기. 결정 후 snet 추가 없이 별도 모듈로 넣는다.
// - RI-04 Azure OpenAI 모델 배포: 모델 이름·버전·용량이 D5 · P7 대기 → 계정만 만든다.
// - RI-05 Azure OpenAI 보조 리전: APIM 백엔드 풀 설계와 함께 결정 대기.
// - RI-03 APIM 내부(VNet) 모드: SKU · 비용 결정 대기 → 외부 모드로 조건부 생성(enableApim).
// - RI-16 경보 규칙(가용성 · 오류율): 임계값이 SLO 확정(08_nonfunctional) 대기 → 예산만 만든다.
//
// 실행: 로컬 검증은 `az bicep build` · `az bicep lint` 만. what-if · provision 은 사용자 승인 후.

targetScope = 'resourceGroup'

// ── 공통 ──────────────────────────────────────────────────────────
@description('리소스 이름 접두어')
@minLength(2)
@maxLength(5)
param prefix string = 'rfc'

@description('환경 이름')
@allowed([
  'dev'
  'stg'
  'prod'
])
param env string

@description('배치 위치')
param location string = resourceGroup().location

@description('태그: 팀')
param team string

@description('태그: 주차')
param week string

@description('태그: 담당자(이름 또는 별칭 — 이메일 쓰지 않음)')
param owner string

// ── 앱 ───────────────────────────────────────────────────────────
@description('App Service Plan SKU(슬롯 필요 → Premium v3)')
@allowed([
  'P0v3'
  'P1v3'
  'P2v3'
  'P3v3'
])
param appServicePlanSku string = 'P1v3'

@description('chat-api 이미지 저장소:태그(ACR 안 경로)')
param chatApiImage string = 'chat-api:bootstrap'

@description('chat-api 컨테이너 수신 포트')
param chatApiPort int = 8000

@description('App Service 진단 설정 생성 여부')
param enableAppDiagnostics bool = true

// ── 이미지 빌드 러너(결정 X8) ─────────────────────────────────────────
@description('VNet 자체 호스팅 러너 VM · NAT Gateway 생성 여부')
param enableRunner bool = true

@description('러너 VM 크기')
param runnerVmSize string = 'Standard_B2s'

@description('러너 VM 관리자 SSH 공개 키(공개 키만 — 개인 키는 보관하지 않고 관리는 Run Command 로 한다)')
param runnerSshPublicKey string = ''

// ── 외부 원천 키(값은 IaC 에 없음 — Key Vault 비밀 이름만) ──────────────────
@description('R-ONE 인증키가 든 Key Vault 비밀 이름. 비우면 앱 설정을 만들지 않는다(지수 소스 꺼짐 — AC-63)')
param roneKeySecretName string = ''

@description('실거래가(공공데이터포털) 인증키가 든 Key Vault 비밀 이름. 비우면 앱은 가상 픽스처로 동작(결정 X13)')
param molitKeySecretName string = ''

// ── 데이터 ─────────────────────────────────────────────────────────
@description('PostgreSQL 생성 여부(결정 X11 — koreacentral SkuNotAvailable, 리전 접근 대기)')
param enablePostgres bool = true

@description('PostgreSQL SKU 이름')
param pgSkuName string = 'Standard_B2s'

@description('PostgreSQL SKU 계층')
@allowed([
  'Burstable'
  'GeneralPurpose'
  'MemoryOptimized'
])
param pgSkuTier string = 'Burstable'

@description('PostgreSQL 저장소 크기(GB)')
param pgStorageSizeGB int = 32

@description('PostgreSQL Entra 관리자 개체 ID(비워 두면 만들지 않음)')
param pgEntraAdminObjectId string = ''

@description('PostgreSQL Entra 관리자 표시 이름')
param pgEntraAdminName string = ''

@description('PostgreSQL Entra 관리자 유형')
@allowed([
  'Group'
  'User'
  'ServicePrincipal'
])
param pgEntraAdminType string = 'Group'

@description('Redis 생성 여부(결정 X10 — Azure Cache for Redis 신규 생성 불가, Managed Redis 전환 대기)')
param enableRedis bool = true

@description('Redis SKU(Standard 이상)')
@allowed([
  'Standard'
  'Premium'
])
param redisSkuName string = 'Standard'

@description('Redis 용량')
param redisCapacity int = 1

// ── AI ───────────────────────────────────────────────────────────
@description('AI Search SKU(basic 이상)')
@allowed([
  'basic'
  'standard'
  'standard2'
])
param searchSku string = 'basic'

// ── 게이트웨이(RI-03) ──────────────────────────────────────────────
@description('APIM AI 게이트웨이 생성 여부')
param enableApim bool = true

@description('APIM SKU')
@allowed([
  'Developer'
  'Basic'
  'Standard'
  'Premium'
  'BasicV2'
  'StandardV2'
])
param apimSku string = 'Developer'

@description('APIM 게시자 이메일(파라미터로만 — 기본값 없음)')
param apimPublisherEmail string

@description('APIM 게시자 이름')
param apimPublisherName string = 'RealField Copilot'

// ── 관측 · 예산 ─────────────────────────────────────────────────────
@description('Log Analytics 보관 일수')
@minValue(30)
@maxValue(730)
param logRetentionInDays int = 90

@description('월 예산 금액')
@minValue(1)
param monthlyBudgetAmount int

@description('예산 알림 이메일 목록(파라미터로만 — 기본값 없음)')
param budgetContactEmails array

@description('예산 시작일(해당 월 1일)')
param budgetStartDate string = utcNow('yyyy-MM-01')

// ── 이름 규칙 ───────────────────────────────────────────────────────
// `${prefix}-${env}-<약어>` · 전역 고유가 필요한 리소스만 uniqueString 접미사
var suffix = uniqueString(resourceGroup().id)
var base = '${prefix}-${env}'
var names = {
  vnet: '${base}-vnet'
  nsg: '${base}-nsg'
  uami: '${base}-id-uami'
  law: '${base}-log'
  appi: '${base}-appi'
  plan: '${base}-plan'
  acaEnv: '${base}-cae'
  budget: '${base}-budget'
  kv: take('${base}-kv-${suffix}', 24)
  oai: '${base}-oai-${suffix}'
  search: '${base}-srch-${suffix}'
  redis: '${base}-redis-${suffix}'
  pg: '${base}-pg-${suffix}'
  web: '${base}-app-chatapi-${suffix}'
  apim: '${base}-apim-${suffix}'
  storage: take(toLower('${prefix}${env}st${suffix}'), 24)
  acr: take(toLower('${prefix}${env}acr${suffix}'), 50)
  nat: '${base}-nat'
  runner: '${base}-runner-vm'
}

var tags = {
  team: team
  week: week
  owner: owner
  app: 'rfc'
}

// ── 모듈 ─────────────────────────────────────────────────────────
module network 'modules/network.bicep' = {
  name: 'network'
  params: {
    location: location
    tags: tags
    vnetName: names.vnet
    nsgPrefix: names.nsg
    enableRunnerEgress: enableRunner
    natName: names.nat
  }
}

module identity 'modules/identity.bicep' = {
  name: 'identity'
  params: {
    location: location
    tags: tags
    name: names.uami
  }
}

module monitoring 'modules/monitoring.bicep' = {
  name: 'monitoring'
  params: {
    location: location
    tags: tags
    workspaceName: names.law
    appInsightsName: names.appi
    retentionInDays: logRetentionInDays
    uamiPrincipalId: identity.outputs.principalId
  }
}

module security 'modules/security.bicep' = {
  name: 'security'
  params: {
    location: location
    tags: tags
    name: names.kv
    peSubnetId: network.outputs.peSubnetId
    privateDnsZoneId: network.outputs.dnsZoneIds.keyVault
    uamiPrincipalId: identity.outputs.principalId
    workspaceId: monitoring.outputs.workspaceId
  }
}

module data 'modules/data.bicep' = {
  name: 'data'
  params: {
    location: location
    tags: tags
    pgServerName: names.pg
    pgSkuName: pgSkuName
    pgSkuTier: pgSkuTier
    pgStorageSizeGB: pgStorageSizeGB
    pgEntraAdminObjectId: pgEntraAdminObjectId
    pgEntraAdminName: pgEntraAdminName
    pgEntraAdminType: pgEntraAdminType
    pgSubnetId: network.outputs.pgSubnetId
    enablePostgres: enablePostgres
    enableRedis: enableRedis
    redisName: names.redis
    redisSkuName: redisSkuName
    redisCapacity: redisCapacity
    storageName: names.storage
    peSubnetId: network.outputs.peSubnetId
    dnsZoneIds: network.outputs.dnsZoneIds
    uamiPrincipalId: identity.outputs.principalId
    uamiName: identity.outputs.name
  }
}

module ai 'modules/ai.bicep' = {
  name: 'ai'
  params: {
    location: location
    tags: tags
    openAiName: names.oai
    searchName: names.search
    searchSku: searchSku
    peSubnetId: network.outputs.peSubnetId
    dnsZoneIds: network.outputs.dnsZoneIds
    uamiPrincipalId: identity.outputs.principalId
  }
}

module gateway 'modules/gateway.bicep' = if (enableApim) {
  name: 'gateway'
  params: {
    location: location
    tags: tags
    name: names.apim
    skuName: apimSku
    publisherEmail: apimPublisherEmail
    publisherName: apimPublisherName
    uamiId: identity.outputs.id
  }
}

module app 'modules/app.bicep' = {
  name: 'app'
  params: {
    location: location
    tags: tags
    acrName: names.acr
    peSubnetId: network.outputs.peSubnetId
    acrDnsZoneId: network.outputs.dnsZoneIds.acr
    planName: names.plan
    planSku: appServicePlanSku
    webAppName: names.web
    chatApiImage: chatApiImage
    chatApiPort: chatApiPort
    acaEnvName: names.acaEnv
    appSubnetId: network.outputs.appSubnetId
    acaSubnetId: network.outputs.acaSubnetId
    uamiId: identity.outputs.id
    uamiClientId: identity.outputs.clientId
    uamiPrincipalId: identity.outputs.principalId
    appInsightsName: monitoring.outputs.appInsightsName
    workspaceId: monitoring.outputs.workspaceId
    enableAppDiagnostics: enableAppDiagnostics
    // 비밀 아닌 엔드포인트만(키 · 연결 문자열 · 비밀번호 없음). PGUSER 는 Entra 토큰 인증용 주체 이름.
    // 비밀 값은 Key Vault 참조(@Microsoft.KeyVault)로만 — App Service 가 관리 ID(keyVaultReferenceIdentity)로 VNet·PE 를 거쳐 읽는다
    endpointSettings: union(empty(roneKeySecretName) ? {} : {
      RONE_API_KEY: '@Microsoft.KeyVault(SecretUri=${security.outputs.uri}secrets/${roneKeySecretName}/)'
    }, empty(molitKeySecretName) ? {} : {
      DATA_GO_KR_API_KEY: '@Microsoft.KeyVault(SecretUri=${security.outputs.uri}secrets/${molitKeySecretName}/)'
    }, {
      AZURE_OPENAI_ENDPOINT: ai.outputs.openAiEndpoint
      AI_GATEWAY_URL: enableApim ? gateway!.outputs.gatewayUrl : ''
      AZURE_SEARCH_ENDPOINT: ai.outputs.searchEndpoint
      KEY_VAULT_URI: security.outputs.uri
      REDIS_HOST: data.outputs.redisHostName
      STORAGE_BLOB_ENDPOINT: data.outputs.blobEndpoint
      PGHOST: data.outputs.pgFqdn
      PGUSER: identity.outputs.name
    })
  }
}

// 결정 X8: 이미지 빌드·푸시는 VNet 안 러너에서만(ACR 공용 접근 Disabled 유지)
module runner 'modules/runner.bicep' = if (enableRunner) {
  name: 'runner'
  params: {
    location: location
    tags: tags
    name: names.runner
    subnetId: network.outputs.runnerSubnetId
    vmSize: runnerVmSize
    sshPublicKey: runnerSshPublicKey
  }
}

module budget 'modules/budget.bicep' = {
  name: 'budget'
  params: {
    name: names.budget
    amount: monthlyBudgetAmount
    startDate: budgetStartDate
    contactEmails: budgetContactEmails
  }
}

// ── 출력(리소스 이름 · 엔드포인트만 — 키 · 연결 문자열 · 비밀번호 출력 금지) ──────────
output vnetId string = network.outputs.vnetId
output uamiClientId string = identity.outputs.clientId
output acrName string = app.outputs.acrName
output acrLoginServer string = app.outputs.acrLoginServer
output appInsightsName string = monitoring.outputs.appInsightsName
output webAppName string = app.outputs.webAppName
output webAppHostName string = app.outputs.webAppHostName
output acaEnvironmentId string = app.outputs.acaEnvId
output keyVaultUri string = security.outputs.uri
output openAiEndpoint string = ai.outputs.openAiEndpoint
output searchEndpoint string = ai.outputs.searchEndpoint
output aiGatewayUrl string = enableApim ? gateway!.outputs.gatewayUrl : ''
output budgetId string = budget.outputs.id
output runnerVmName string = enableRunner ? runner!.outputs.vmName : ''
