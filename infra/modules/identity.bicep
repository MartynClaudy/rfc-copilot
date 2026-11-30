// identity.bicep — RI-15 사용자 할당 관리 ID uami (PPT 14장 · 21장 RTB-3)
// 왜: 앱(RI-01)·잡(RI-14)·APIM(RI-03)이 키·연결 문자열 없이 Entra 토큰으로만 각 리소스에 접근하게 한다(키 0개).
// 역할 할당은 각 리소스 모듈에서 리소스 범위로 최소 권한만 준다(구독·리소스 그룹 범위 할당 없음).

@description('배치 위치')
param location string

@description('공통 태그')
param tags object

@description('관리 ID 이름')
param name string

resource uami 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: name
  location: location
  tags: tags
}

output id string = uami.id
output name string = uami.name
output principalId string = uami.properties.principalId
output clientId string = uami.properties.clientId
