// network.bicep — RI-13 VNet · 서브넷 4개 · 사설 DNS 영역 6개 (PPT 14장 · 21장 RTB-5)
// 왜: 모든 데이터·모델 리소스를 공용 접근 없이(Private Endpoint · 서브넷 위임) VNet 안에서만 쓰기 위한 바탕이다.
// - snet-app : App Service VNet 통합(RI-01 chat-api) — Microsoft.Web/serverFarms 위임
// - snet-aca : Container Apps 워크로드 프로필 환경(RI-14) — Microsoft.App/environments 위임
// - snet-pg  : PostgreSQL Flexible Server(RI-08) — Microsoft.DBforPostgreSQL/flexibleServers 위임
// - snet-pe  : Private Endpoint 전용(KV · OpenAI · Search · Redis · Blob + ACR — 결정 X8)
// - snet-runner : GitHub Actions 자체 호스팅 러너 VM(결정 X8) — 공인 IP 없음, NAT Gateway 로만 아웃바운드
// 그 밖의 서브넷 아웃바운드 통제(NAT Gateway · Azure Firewall)는 비용·구성 결정 대기 — 서브넷별 NSG(기본 규칙)만 둔다.

@description('배치 위치')
param location string

@description('공통 태그(team · week · owner · app)')
param tags object

@description('VNet 이름')
param vnetName string

@description('서브넷별 NSG 이름 접두어')
param nsgPrefix string

@description('러너 아웃바운드용 NAT Gateway 생성 여부(러너를 만들 때만 켠다)')
param enableRunnerEgress bool

@description('NAT Gateway 이름')
param natName string

// 서브넷 정의(PPT 14장 정본 주소 그대로)
var subnetDefs = [
  {
    name: 'snet-app'
    prefix: '10.40.1.0/24'
    delegation: 'Microsoft.Web/serverFarms'
  }
  {
    name: 'snet-aca'
    prefix: '10.40.4.0/23'
    delegation: 'Microsoft.App/environments'
  }
  {
    name: 'snet-pg'
    prefix: '10.40.6.0/24'
    delegation: 'Microsoft.DBforPostgreSQL/flexibleServers'
  }
  {
    name: 'snet-pe'
    prefix: '10.40.8.0/24'
    delegation: ''
  }
  {
    name: 'snet-runner'
    prefix: '10.40.10.0/27'
    delegation: ''
  }
]

// 사설 DNS 영역 6개(순서 고정 — 아래 출력의 인덱스와 맞춘다). Blob 은 환경별 접미사를 environment() 로 만든다
var privateDnsZoneNames = [
  'privatelink.vaultcore.azure.net' // 0 Key Vault(RI-11)
  'privatelink.openai.azure.com' // 1 Azure OpenAI(RI-04)
  'privatelink.search.windows.net' // 2 AI Search(RI-07)
  'privatelink.redis.cache.windows.net' // 3 Redis(RI-09)
  'privatelink.blob.${environment().suffixes.storage}' // 4 Blob(RI-10)
  'privatelink.postgres.database.azure.com' // 5 PostgreSQL(RI-08, 서브넷 위임 방식)
  'privatelink.azurecr.io' // 6 ACR(RI-02, 결정 X8 — 레지스트리·데이터 엔드포인트 레코드)
]

// 서브넷마다 NSG 1개(기본 규칙: VNet 내부 허용 · 인터넷 인바운드 거부)
resource nsgs 'Microsoft.Network/networkSecurityGroups@2024-05-01' = [
  for s in subnetDefs: {
    name: '${nsgPrefix}-${s.name}'
    location: location
    tags: tags
    properties: {
      securityRules: []
    }
  }
]

// 러너 전용 아웃바운드(결정 X8): 고정 공인 IP 1개 + NAT Gateway. 러너 서브넷에만 붙인다.
resource natPip 'Microsoft.Network/publicIPAddresses@2024-05-01' = if (enableRunnerEgress) {
  name: '${natName}-pip'
  location: location
  tags: tags
  sku: {
    name: 'Standard'
  }
  properties: {
    publicIPAllocationMethod: 'Static'
  }
}

resource nat 'Microsoft.Network/natGateways@2024-05-01' = if (enableRunnerEgress) {
  name: natName
  location: location
  tags: tags
  sku: {
    name: 'Standard'
  }
  properties: {
    idleTimeoutInMinutes: 10
    publicIpAddresses: [
      {
        id: natPip.id
      }
    ]
  }
}

resource vnet 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: vnetName
  location: location
  tags: tags
  properties: {
    addressSpace: {
      addressPrefixes: [
        '10.40.0.0/16'
      ]
    }
    subnets: [
      for (s, i) in subnetDefs: {
        name: s.name
        properties: {
          addressPrefix: s.prefix
          networkSecurityGroup: {
            id: nsgs[i].id
          }
          // PE 서브넷은 네트워크 정책을 켜 둔다(NSG 가 PE 트래픽에도 적용되도록)
          privateEndpointNetworkPolicies: s.name == 'snet-pe' ? 'Enabled' : 'Disabled'
          natGateway: enableRunnerEgress && s.name == 'snet-runner'
            ? {
                id: nat.id
              }
            : null
          delegations: empty(s.delegation)
            ? []
            : [
                {
                  name: 'delegation-${s.name}'
                  properties: {
                    serviceName: s.delegation
                  }
                }
              ]
        }
      }
    ]
  }
}

resource zones 'Microsoft.Network/privateDnsZones@2024-06-01' = [
  for z in privateDnsZoneNames: {
    name: z
    location: 'global'
    tags: tags
  }
]

// 각 영역을 VNet 에 링크(자동 등록 끔 — PE 의 DNS 영역 그룹이 레코드를 관리)
resource zoneLinks 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2024-06-01' = [
  for (z, i) in privateDnsZoneNames: {
    parent: zones[i]
    name: '${vnetName}-link'
    location: 'global'
    tags: tags
    properties: {
      registrationEnabled: false
      virtualNetwork: {
        id: vnet.id
      }
    }
  }
]

output vnetId string = vnet.id
output appSubnetId string = vnet.properties.subnets[0].id
output acaSubnetId string = vnet.properties.subnets[1].id
output pgSubnetId string = vnet.properties.subnets[2].id
output peSubnetId string = vnet.properties.subnets[3].id
output runnerSubnetId string = vnet.properties.subnets[4].id

// 영역 ID(키 · 연결 문자열 아님 — 리소스 ID 만 내보낸다)
output dnsZoneIds object = {
  keyVault: zones[0].id
  openAi: zones[1].id
  search: zones[2].id
  redis: zones[3].id
  blob: zones[4].id
  postgres: zones[5].id
  acr: zones[6].id
}
