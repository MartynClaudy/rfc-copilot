// security.bicep — RI-11 Key Vault + PE (PPT 14장 · 21장 RTB-5 · SEC-02)
// 왜: 외부 API 키(공공데이터포털 등)처럼 관리 ID 로 대체할 수 없는 비밀만 보관한다.
// RBAC 권한 모델 · 공용 접근 끔 · 퍼지 보호 켬. 앱은 uami 로 Key Vault Secrets User(읽기)만 갖는다.
// 비밀 값 자체는 IaC 에 넣지 않는다(배포 후 운영자가 승인 절차로 넣음).

@description('배치 위치')
param location string

@description('공통 태그')
param tags object

@description('Key Vault 이름(전역 고유)')
param name string

@description('PE 서브넷 ID')
param peSubnetId string

@description('privatelink.vaultcore.azure.net 영역 ID')
param privateDnsZoneId string

@description('읽기 권한을 줄 관리 ID principalId')
param uamiPrincipalId string

@description('감사 로그를 보낼 Log Analytics 작업 영역 ID')
param workspaceId string

// 내장 역할: Key Vault Secrets User
var keyVaultSecretsUserRoleId = '4633458b-17de-408a-b874-0445c86b69e6'

resource kv 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: name
  location: location
  tags: tags
  properties: {
    tenantId: subscription().tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 90
    enablePurgeProtection: true
    publicNetworkAccess: 'Disabled'
    networkAcls: {
      defaultAction: 'Deny'
      bypass: 'None'
    }
  }
}

module kvPe 'private-endpoint.bicep' = {
  name: 'pe-kv'
  params: {
    location: location
    tags: tags
    name: '${name}-pe'
    subnetId: peSubnetId
    targetResourceId: kv.id
    groupId: 'vault'
    privateDnsZoneId: privateDnsZoneId
  }
}

resource kvSecretsUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(kv.id, uamiPrincipalId, keyVaultSecretsUserRoleId)
  scope: kv
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsUserRoleId)
    principalId: uamiPrincipalId
    principalType: 'ServicePrincipal'
  }
}

// 감사(SEC-14): 비밀 접근 기록을 작업 영역으로
resource kvDiag 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-law'
  scope: kv
  properties: {
    workspaceId: workspaceId
    logs: [
      {
        categoryGroup: 'audit'
        enabled: true
      }
    ]
  }
}

output id string = kv.id
output name string = kv.name
output uri string = kv.properties.vaultUri
