// data.bicep — RI-08 PostgreSQL 16 · RI-09 Redis · RI-10 Storage Blob (PPT 14장 · 21장 RTB-4 · RTB-5)
// 왜: 정형 마트(deal_facts, ADR-104 숫자 경로) · 세션 저장 · 원천/근거 파일을 공용 접근 없이 둔다.
// - PostgreSQL: snet-pg 위임 + 사설 DNS, Entra 인증만(비밀번호 인증 끔, 관리자 비밀번호 파라미터 없음).
//   앱 접속 계정 rfc_reader(SELECT 만, RTB-4)는 Entra 관리자가 배포 후 마이그레이션(사람 승인)으로 만든다 — IaC 범위 밖.
// - Redis: PE + Entra(Microsoft Entra 인증, 액세스 키 인증 끔). uami 에 데이터 접근 정책 'Data Contributor'(세션 읽기·쓰기).
// - Storage: PE(blob) + 공유 키 끔 · 익명 공개 끔 · TLS 1.2. 컨테이너 raw · evidence. uami 에 Storage Blob Data Reader.

@description('배치 위치')
param location string

@description('공통 태그')
param tags object

@description('PostgreSQL 서버 이름(전역 고유)')
param pgServerName string

@description('PostgreSQL SKU 이름')
param pgSkuName string

@description('PostgreSQL SKU 계층')
@allowed([
  'Burstable'
  'GeneralPurpose'
  'MemoryOptimized'
])
param pgSkuTier string

@description('PostgreSQL 저장소 크기(GB)')
param pgStorageSizeGB int

@description('PostgreSQL Entra 관리자 개체 ID(비워 두면 관리자를 만들지 않음 — 배포 후 승인 절차로 지정)')
param pgEntraAdminObjectId string

@description('PostgreSQL Entra 관리자 표시 이름(그룹 이름 권장)')
param pgEntraAdminName string

@description('PostgreSQL Entra 관리자 유형')
@allowed([
  'Group'
  'User'
  'ServicePrincipal'
])
param pgEntraAdminType string

@description('snet-pg 서브넷 ID')
param pgSubnetId string

@description('PostgreSQL 생성 여부 — 이 구독의 koreacentral 에서 Flexible Server 가 SkuNotAvailable(B2s·B1ms, 2026-12-01). 결정 X11 대기')
param enablePostgres bool

@description('Redis 생성 여부 — 이 구독은 Azure Cache for Redis 신규 생성이 막혀 있다(서비스 종료). Azure Managed Redis 전환은 결정 X10 대기')
param enableRedis bool

@description('Redis 이름(전역 고유)')
param redisName string

@description('Redis SKU')
@allowed([
  'Standard'
  'Premium'
])
param redisSkuName string

@description('Redis 용량(C 계열 0~6, P 계열 1~5)')
param redisCapacity int

@description('Storage 계정 이름(전역 고유, 소문자·숫자)')
param storageName string

@description('PE 서브넷 ID')
param peSubnetId string

@description('사설 DNS 영역 ID 묶음(network 모듈 출력)')
param dnsZoneIds object

@description('데이터 접근 권한을 줄 관리 ID principalId')
param uamiPrincipalId string

@description('관리 ID 이름(Redis 접근 정책 별칭)')
param uamiName string

// 내장 역할: Storage Blob Data Reader
var storageBlobDataReaderRoleId = '2a2b9908-6ea1-4ae2-8e65-a410df84e7d1'

// ── RI-08 PostgreSQL Flexible Server 16 ─────────────────────────────
// 참고: 서브넷 위임(VNet 주입) 방식은 사설 DNS 영역 이름이 '.postgres.database.azure.com' 으로 끝나야 한다.
// PPT 정본의 privatelink.postgres.database.azure.com 을 쓰며, what-if 단계에서 수락 여부를 확인한다(결정 대기 아님, 검증 항목).
resource pg 'Microsoft.DBforPostgreSQL/flexibleServers@2024-08-01' = if (enablePostgres) {
  name: pgServerName
  location: location
  tags: tags
  sku: {
    name: pgSkuName
    tier: pgSkuTier
  }
  properties: {
    version: '16'
    authConfig: {
      activeDirectoryAuth: 'Enabled'
      passwordAuth: 'Disabled'
      tenantId: subscription().tenantId
    }
    network: {
      delegatedSubnetResourceId: pgSubnetId
      privateDnsZoneArmResourceId: dnsZoneIds.postgres
      publicNetworkAccess: 'Disabled'
    }
    storage: {
      storageSizeGB: pgStorageSizeGB
      autoGrow: 'Enabled'
    }
    backup: {
      backupRetentionDays: 7
      geoRedundantBackup: 'Disabled'
    }
    highAvailability: {
      mode: 'Disabled'
    }
  }
}

// Entra 관리자(선택) — 개체 ID 가 주어질 때만. 앱 uami 는 관리자로 두지 않는다(최소 권한, rfc_reader 로만 접속).
resource pgAdmin 'Microsoft.DBforPostgreSQL/flexibleServers/administrators@2024-08-01' = if (enablePostgres && !empty(pgEntraAdminObjectId)) {
  parent: pg
  name: empty(pgEntraAdminObjectId) ? 'unset' : pgEntraAdminObjectId
  properties: {
    principalType: pgEntraAdminType
    principalName: pgEntraAdminName
    tenantId: subscription().tenantId
  }
}

// ── RI-09 Redis(세션 저장) ─────────────────────────────────────────
resource redis 'Microsoft.Cache/redis@2024-03-01' = if (enableRedis) {
  name: redisName
  location: location
  tags: tags
  properties: {
    sku: {
      name: redisSkuName
      family: redisSkuName == 'Premium' ? 'P' : 'C'
      capacity: redisCapacity
    }
    enableNonSslPort: false
    minimumTlsVersion: '1.2'
    publicNetworkAccess: 'Disabled'
    // Entra 인증만 — 액세스 키 인증 끔
    disableAccessKeyAuthentication: true
    redisConfiguration: {
      'aad-enabled': 'true'
    }
  }
}

// Redis 데이터 접근 정책(데이터 평면, Azure RBAC 와 별개) — 세션 읽기·쓰기가 필요해 Data Contributor
resource redisAccess 'Microsoft.Cache/redis/accessPolicyAssignments@2024-03-01' = if (enableRedis) {
  parent: redis
  name: 'uami-data-contributor'
  properties: {
    accessPolicyName: 'Data Contributor'
    objectId: uamiPrincipalId
    objectIdAlias: uamiName
  }
}

module redisPe 'private-endpoint.bicep' = if (enableRedis) {
  name: 'pe-redis'
  params: {
    location: location
    tags: tags
    name: '${redisName}-pe'
    subnetId: peSubnetId
    targetResourceId: redis.id
    groupId: 'redisCache'
    privateDnsZoneId: dnsZoneIds.redis
  }
}

// ── RI-10 Storage Blob(raw · evidence) ────────────────────────────
resource st 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageName
  location: location
  tags: tags
  kind: 'StorageV2'
  sku: {
    name: 'Standard_ZRS'
  }
  properties: {
    accessTier: 'Hot'
    allowSharedKeyAccess: false
    defaultToOAuthAuthentication: true
    allowBlobPublicAccess: false
    allowCrossTenantReplication: false
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    publicNetworkAccess: 'Disabled'
    networkAcls: {
      defaultAction: 'Deny'
      bypass: 'None'
    }
  }
}

resource blobSvc 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: st
  name: 'default'
  properties: {
    deleteRetentionPolicy: {
      enabled: true
      days: 7
    }
    containerDeleteRetentionPolicy: {
      enabled: true
      days: 7
    }
  }
}

resource containers 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = [
  for c in [
    'raw'
    'evidence'
  ]: {
    parent: blobSvc
    name: c
    properties: {
      publicAccess: 'None'
    }
  }
]

module blobPe 'private-endpoint.bicep' = {
  name: 'pe-blob'
  params: {
    location: location
    tags: tags
    name: '${storageName}-blob-pe'
    subnetId: peSubnetId
    targetResourceId: st.id
    groupId: 'blob'
    privateDnsZoneId: dnsZoneIds.blob
  }
}

resource blobReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(st.id, uamiPrincipalId, storageBlobDataReaderRoleId)
  scope: st
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataReaderRoleId)
    principalId: uamiPrincipalId
    principalType: 'ServicePrincipal'
  }
}

output pgFqdn string = enablePostgres ? pg!.properties.fullyQualifiedDomainName : ''
output redisHostName string = enableRedis ? redis!.properties.hostName : ''
output blobEndpoint string = st.properties.primaryEndpoints.blob
