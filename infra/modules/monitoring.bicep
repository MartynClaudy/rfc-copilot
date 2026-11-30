// monitoring.bicep — RI-12 App Insights(워크스페이스 기반) + Log Analytics (PPT 14장 · 21장 전 구간 감사)
// 왜: chat-api(RI-01)의 OTel 추적·감사 로그를 한 워크스페이스에 모은다.
// App Insights 는 로컬 인증(계측 키 단독 수집)을 끄고, uami 에 Monitoring Metrics Publisher 를 줘
// Entra 토큰으로만 수집한다(PPT "RBAC 6개 역할" 중 6번째).
// 결정 대기: 수집·조회 공용 엔드포인트 차단은 AMPLS(Azure Monitor Private Link Scope)와 DNS 영역 추가가 필요해
// PPT 의 PE 5개 · DNS 6개 범위를 넘는다 → 공용 수집은 켜 두고 AMPLS 도입은 결정 대기.
// 감사 1년+ 보관(SEC-14)은 보관 기간 파라미터로 조정한다(기본 90일, 장기 보관은 아카이브 정책 결정 대기).

@description('배치 위치')
param location string

@description('공통 태그')
param tags object

@description('Log Analytics 작업 영역 이름')
param workspaceName string

@description('App Insights 이름')
param appInsightsName string

@description('로그 보관 일수')
@minValue(30)
@maxValue(730)
param retentionInDays int

@description('수집 권한을 줄 관리 ID principalId')
param uamiPrincipalId string

// 내장 역할: Monitoring Metrics Publisher
var monitoringMetricsPublisherRoleId = '3913510d-42f4-4e42-8a64-420c390055eb'

resource law 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: workspaceName
  location: location
  tags: tags
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: retentionInDays
    features: {
      // 작업 영역 공유 키 대신 리소스 권한으로 접근
      enableLogAccessUsingOnlyResourcePermissions: true
    }
  }
}

resource appi 'Microsoft.Insights/components@2020-02-02' = {
  name: appInsightsName
  location: location
  tags: tags
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: law.id
    IngestionMode: 'LogAnalytics'
    DisableLocalAuth: true
  }
}

resource appiPublisher 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(appi.id, uamiPrincipalId, monitoringMetricsPublisherRoleId)
  scope: appi
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', monitoringMetricsPublisherRoleId)
    principalId: uamiPrincipalId
    principalType: 'ServicePrincipal'
  }
}

output workspaceId string = law.id
output appInsightsName string = appi.name
