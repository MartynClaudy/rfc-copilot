// private-endpoint.bicep — Private Endpoint 1개 + 사설 DNS 영역 그룹 (PPT 14장 snet-pe · 21장 RTB-5)
// 왜: KV · OpenAI · Search · Redis · Blob 5개 PE 가 같은 모양이므로 한 곳에서 만들어 설정 차이를 없앤다.
// 공용 접근을 끈 리소스는 이 PE 와 privatelink DNS 레코드로만 VNet 안에서 이름이 풀리고 닿는다.

@description('배치 위치')
param location string

@description('공통 태그')
param tags object

@description('PE 이름')
param name string

@description('PE 를 둘 서브넷(snet-pe) ID')
param subnetId string

@description('연결 대상 리소스 ID')
param targetResourceId string

@description('대상 하위 리소스(groupId) — vault · account · searchService · redisCache · blob')
param groupId string

@description('A 레코드를 넣을 사설 DNS 영역 ID')
param privateDnsZoneId string

resource pe 'Microsoft.Network/privateEndpoints@2024-05-01' = {
  name: name
  location: location
  tags: tags
  properties: {
    subnet: {
      id: subnetId
    }
    customNetworkInterfaceName: '${name}-nic'
    privateLinkServiceConnections: [
      {
        name: '${name}-conn'
        properties: {
          privateLinkServiceId: targetResourceId
          groupIds: [
            groupId
          ]
        }
      }
    ]
  }
}

// DNS 영역 그룹 — PE 의 사설 IP 를 privatelink 영역에 자동 등록한다
resource zoneGroup 'Microsoft.Network/privateEndpoints/privateDnsZoneGroups@2024-05-01' = {
  parent: pe
  name: 'default'
  properties: {
    privateDnsZoneConfigs: [
      {
        name: groupId
        properties: {
          privateDnsZoneId: privateDnsZoneId
        }
      }
    ]
  }
}

output id string = pe.id
