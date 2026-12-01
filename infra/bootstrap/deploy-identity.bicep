// deploy-identity.bicep — GitHub Actions OIDC 배포 주체(환경별 사용자 할당 관리 ID, 결정 X9)
// 왜: 릴리스 워크플로(.github/workflows/release.yml)가 키 없이 Azure 에 로그인하도록 연합 자격 증명을 둔다.
//     클라이언트 시크릿·인증서를 붙일 수 없는 관리 ID 라서 비밀이 생길 경로가 없다(RTB-6).
// 범위: CI 는 앱 릴리스만 한다 — what-if(읽기 수준 검증) · 이미지 푸시 · 슬롯 배포·스왑 · 관찰. 인프라 배포는 사람이 자기 계정으로 한다.
// 실행: main.bicep 을 사람이 배포한 뒤, 환경마다 한 번 같은 리소스 그룹에 사람이(Owner 또는 User Access Administrator) 배포한다.
//       역할 정의·할당을 만드는 템플릿이라 CI 주체 자신은 이 템플릿을 배포할 수 없다(권한 상승 차단).
// 출력 clientId 를 GitHub Environment(<env>) 변수 AZURE_CLIENT_ID 로 넣는다 — 환경별 변수라 prod 주체는 prod 잡에서만 쓰인다.

targetScope = 'resourceGroup'

@description('환경(dev · stg · prod) — 연합 subject 의 GitHub Environment 이름과 같다')
@allowed([
  'dev'
  'stg'
  'prod'
])
param env string

@description('GitHub 저장소(owner/repo). 이 저장소의 해당 Environment 잡만 토큰을 받는다')
@minLength(3)
param githubRepo string

@description('관리 ID 이름')
param identityName string = 'rfc-${env}-id-github-deploy'

@description('main.bicep 출력 acrName')
param acrName string

@description('main.bicep 출력 webAppName')
param webAppName string

@description('main.bicep 출력 appInsightsName')
param appInsightsName string

@description('위치')
param location string = resourceGroup().location

@description('태그(team · week · owner 필수)')
param tags object

// 내장 역할(리소스 단위로만 준다 — 구독·리소스 그룹 Contributor/Owner 없음)
var websiteContributorRoleId = 'de139f84-1756-47ae-9be6-808fbbbabcd7' // 슬롯 이미지 교체·재시작·접근 제한·스왑
var acrPushRoleId = '8311e382-0749-4cb8-b61a-304f252e45ec' // 이미지 푸시
var monitoringReaderRoleId = '43d0d8ad-25c7-4714-9337-8ba259a9fe05' // 스왑 후 5분 실패율 조회(RG-10)

resource deployId 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: identityName
  location: location
  tags: tags
}

// 연합 자격 증명: 이 저장소의 GitHub Environment <env> 잡에서 나온 토큰만. 브랜치·PR·다른 환경 subject 는 받지 않는다
resource federation 'Microsoft.ManagedIdentity/userAssignedIdentities/federatedIdentityCredentials@2023-01-31' = {
  parent: deployId
  name: 'github-environment-${env}'
  properties: {
    issuer: 'https://token.actions.githubusercontent.com'
    subject: 'repo:${githubRepo}:environment:${env}'
    audiences: [
      'api://AzureADTokenExchange'
    ]
  }
}

// what-if 전용 사용자 지정 역할(이 리소스 그룹에만 할당 가능): 읽기 + 배포 기록 작업만.
// 리소스 쓰기 권한이 없어 이 역할로 배포를 시도해도 리소스 생성·변경은 권한 오류로 막힌다.
// CI 는 what-if 를 --validation-level ProviderNoRbac 로 돌린다(전체 배포 권한 대신 읽기 권한만 검사).
resource whatIfRole 'Microsoft.Authorization/roleDefinitions@2022-04-01' = {
  name: guid(resourceGroup().id, 'rfc-whatif-reader')
  properties: {
    roleName: 'RFC What-If Reader (${resourceGroup().name})'
    description: 'RFC 릴리스 CI 의 what-if 전용 — 읽기와 Microsoft.Resources/deployments 작업만(리소스 쓰기 없음)'
    type: 'CustomRole'
    permissions: [
      {
        actions: [
          '*/read'
          'Microsoft.Resources/deployments/*'
        ]
        notActions: []
        dataActions: []
        notDataActions: []
      }
    ]
    assignableScopes: [
      resourceGroup().id
    ]
  }
}

resource acr 'Microsoft.ContainerRegistry/registries@2023-07-01' existing = {
  name: acrName
}

resource web 'Microsoft.Web/sites@2024-04-01' existing = {
  name: webAppName
}

resource appi 'Microsoft.Insights/components@2020-02-02' existing = {
  name: appInsightsName
}

resource whatIfAssign 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(resourceGroup().id, deployId.id, whatIfRole.id)
  properties: {
    roleDefinitionId: whatIfRole.id
    principalId: deployId.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource pushAssign 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(acr.id, deployId.id, acrPushRoleId)
  scope: acr
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPushRoleId)
    principalId: deployId.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource webAssign 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(web.id, deployId.id, websiteContributorRoleId)
  scope: web
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', websiteContributorRoleId)
    principalId: deployId.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource monitorAssign 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(appi.id, deployId.id, monitoringReaderRoleId)
  scope: appi
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', monitoringReaderRoleId)
    principalId: deployId.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// 비밀 아님: GitHub Environment 변수 AZURE_CLIENT_ID 에 넣는 값
output clientId string = deployId.properties.clientId
output principalId string = deployId.properties.principalId
output federatedSubject string = federation.properties.subject
