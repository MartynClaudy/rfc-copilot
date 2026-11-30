// budget.bicep — RI-16 예산 (PPT 14장 · 비용 통제)
// 왜: 리소스 그룹 월 비용이 금액의 50 · 80 · 100% 에 닿으면 알린다(실제 비용 기준).
// 알림 이메일은 파라미터로만 받는다(기본값 없음, 실제 주소를 코드에 쓰지 않음).
// 이메일이 비어 있어도 알림이 가도록 리소스 그룹 Owner 역할에도 보낸다.

@description('예산 이름')
param name string

@description('월 예산 금액(청구 통화 기준)')
@minValue(1)
param amount int

@description('예산 시작일(yyyy-MM-01, 해당 월 1일)')
param startDate string

@description('알림 받을 이메일 목록(파라미터로만)')
param contactEmails array

var thresholds = [
  50
  80
  100
]

resource budget 'Microsoft.Consumption/budgets@2023-11-01' = {
  name: name
  properties: {
    category: 'Cost'
    amount: amount
    timeGrain: 'Monthly'
    timePeriod: {
      startDate: startDate
    }
    notifications: toObject(
      thresholds,
      t => 'actual-${t}pct',
      t => {
        enabled: true
        operator: 'GreaterThanOrEqualTo'
        threshold: t
        thresholdType: 'Actual'
        contactEmails: contactEmails
        contactRoles: [
          'Owner'
        ]
      }
    )
  }
}

output id string = budget.id
