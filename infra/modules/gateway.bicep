// gateway.bicep — RI-03 APIM AI 게이트웨이 (PPT 14장 · 21장 RTB-3 · SEC-01 · 09 · 15)
// 왜: 모델 호출 앞에 토큰 상한 · 백엔드 풀(주/보조 리전, 429·5xx 폴백 ≤ 3)을 두는 게이트웨이다.
// APIM 은 uami 로 Azure OpenAI 를 호출한다(Cognitive Services OpenAI User 는 ai 모듈에서 uami 에 이미 부여).
// 결정 대기:
// - 공용 접근: APIM 은 생성 시 공용 접근을 끌 수 없고, 내부(VNet internal) 모드는 Developer/Premium(v1) 또는
//   Standard v2/Premium v2 의 VNet 통합 · 비용 결정이 필요하다 → 지금은 외부 모드(기본)로 두고 내부 모드는 결정 대기.
// - API · 정책(토큰 상한, 백엔드 풀) · 백엔드 정의는 모델 배포(D5 · P7) 이후 추가한다.

@description('배치 위치')
param location string

@description('공통 태그')
param tags object

@description('APIM 이름(전역 고유)')
param name string

@description('APIM SKU')
@allowed([
  'Developer'
  'Basic'
  'Standard'
  'Premium'
  'BasicV2'
  'StandardV2'
])
param skuName string

@description('게시자 이메일(파라미터로만 받음 — 기본값 없음)')
param publisherEmail string

@description('게시자 이름')
param publisherName string

@description('관리 ID 리소스 ID')
param uamiId string

resource apim 'Microsoft.ApiManagement/service@2024-05-01' = {
  name: name
  location: location
  tags: tags
  sku: {
    name: skuName
    capacity: 1
  }
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${uamiId}': {}
    }
  }
  properties: {
    publisherEmail: publisherEmail
    publisherName: publisherName
    // 생성 시에는 Disabled 불가 — 내부 모드 결정 후 갱신
    publicNetworkAccess: 'Enabled'
    virtualNetworkType: 'None'
  }
}

output gatewayUrl string = apim.properties.gatewayUrl
