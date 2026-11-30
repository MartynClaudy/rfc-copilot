// main.dev.bicepparam — dev 환경 파라미터 (RFC-IAC-01)
// 실제 비밀 · 키 · 이메일 주소를 쓰지 않는다. 비어 있는 값은 배포(what-if) 전에 승인 절차로 채운다.
using 'main.bicep'

param env = 'dev'

// 태그(필수): team · week · owner — owner 는 이름·별칭만(이메일 금지)
param team = 'rfc'
param week = 'P7'
param owner = 'infra-dev'

// 앱
param appServicePlanSku = 'P1v3'
param chatApiImage = 'chat-api:bootstrap'

// 결정 X8: ACR 은 공용 접근 Disabled 고정 + PE. 이미지 푸시는 VNet 자체 호스팅 러너에서만.
// 러너 SSH 공개 키·배포 주체 principalId 는 배포 전에 승인 절차로 채운다(개인 키·비밀은 여기 쓰지 않는다).
param enableRunner = true
param runnerVmSize = 'Standard_B2s'
param runnerSshPublicKey = ''
param deployPrincipalId = ''

// PostgreSQL Entra 관리자 — 비워 두면 만들지 않는다(배포 후 승인 절차로 Entra 그룹 지정)
param pgEntraAdminObjectId = ''
param pgEntraAdminName = ''

// APIM(RI-03) — 게시자 이메일은 비워 둔다. enableApim 이 true 면 배포 전에 반드시 채운다(코드에 실제 주소 금지).
param enableApim = true
param apimSku = 'Developer'
param apimPublisherEmail = ''

// 예산(RI-16) — 금액은 결정 전 임시값. 알림 이메일은 비워 둔다(리소스 그룹 Owner 역할에는 알림이 감).
param monthlyBudgetAmount = 500
param budgetContactEmails = []
