// ai.bicep — RI-04 Azure OpenAI(주 리전) · RI-07 AI Search (PPT 14장 · 15장 · 21장 RTB-3 · RTB-5)
// 왜: 모델 호출과 정책 RAG 검색을 PE 로만, 키 없이(로컬 인증 끔) uami 토큰으로 쓰게 한다.
// - OpenAI: 계정만 만든다. 모델 배포(채팅·임베딩 모델 이름·버전·용량)는 결정 D5 · P7 대기 → 배포 리소스 없음.
//   RI-05(보조 리전 OpenAI)는 APIM 백엔드 풀 설계와 함께 결정 대기 → 이 파일에서 만들지 않음.
// - Search: basic 이상, 시맨틱 순위는 생략(재순위는 앱 쪽, PPT 15장). 색인 policy-chunks-v2 는 잡이 만든다.
// 역할: uami → Cognitive Services OpenAI User(OpenAI), Search Index Data Reader(Search). 색인 쓰기 권한은 ingest 잡 설계 시 결정.

@description('배치 위치(OpenAI 는 모델 가용 리전이 필요하면 별도 파라미터로 바꾼다)')
param location string

@description('공통 태그')
param tags object

@description('Azure OpenAI 계정 이름(전역 고유, 사용자 지정 하위 도메인과 같게)')
param openAiName string

@description('AI Search 이름(전역 고유)')
param searchName string

@description('AI Search SKU')
@allowed([
  'basic'
  'standard'
  'standard2'
])
param searchSku string

@description('PE 서브넷 ID')
param peSubnetId string

@description('사설 DNS 영역 ID 묶음(network 모듈 출력)')
param dnsZoneIds object

@description('호출 권한을 줄 관리 ID principalId')
param uamiPrincipalId string

// 내장 역할: Cognitive Services OpenAI User
var openAiUserRoleId = '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'
// 내장 역할: Search Index Data Reader
var searchIndexDataReaderRoleId = '1407120a-92aa-4202-b7e9-c0e197c71c8f'

resource oai 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: openAiName
  location: location
  tags: tags
  kind: 'OpenAI'
  sku: {
    name: 'S0'
  }
  properties: {
    customSubDomainName: openAiName
    publicNetworkAccess: 'Disabled'
    disableLocalAuth: true
    networkAcls: {
      defaultAction: 'Deny'
    }
  }
}

// 모델 배포(Microsoft.CognitiveServices/accounts/deployments)는 결정 D5 · P7 이후 추가한다 — 의도적으로 없음.

module oaiPe 'private-endpoint.bicep' = {
  name: 'pe-openai'
  params: {
    location: location
    tags: tags
    name: '${openAiName}-pe'
    subnetId: peSubnetId
    targetResourceId: oai.id
    groupId: 'account'
    privateDnsZoneId: dnsZoneIds.openAi
  }
}

resource oaiUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(oai.id, uamiPrincipalId, openAiUserRoleId)
  scope: oai
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', openAiUserRoleId)
    principalId: uamiPrincipalId
    principalType: 'ServicePrincipal'
  }
}

resource search 'Microsoft.Search/searchServices@2023-11-01' = {
  name: searchName
  location: location
  tags: tags
  sku: {
    name: searchSku
  }
  properties: {
    replicaCount: 1
    partitionCount: 1
    hostingMode: 'default'
    publicNetworkAccess: 'disabled'
    // 키 인증 끔 — Entra(RBAC)만
    disableLocalAuth: true
  }
}

module searchPe 'private-endpoint.bicep' = {
  name: 'pe-search'
  params: {
    location: location
    tags: tags
    name: '${searchName}-pe'
    subnetId: peSubnetId
    targetResourceId: search.id
    groupId: 'searchService'
    privateDnsZoneId: dnsZoneIds.search
  }
}

resource searchReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(search.id, uamiPrincipalId, searchIndexDataReaderRoleId)
  scope: search
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', searchIndexDataReaderRoleId)
    principalId: uamiPrincipalId
    principalType: 'ServicePrincipal'
  }
}

output openAiId string = oai.id
output openAiEndpoint string = oai.properties.endpoint
output searchEndpoint string = 'https://${search.name}.search.windows.net'
