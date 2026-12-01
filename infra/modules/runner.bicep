// runner.bicep — GitHub Actions 자체 호스팅 러너 VM(결정 X8, D-ACR)
// 왜: ACR 공용 접근을 끈 채 이미지를 푸시하려면 빌드가 VNet 안에서 돌아야 한다. 러너는 snet-runner 에 두고
//     ACR 은 Private Endpoint(privatelink.azurecr.io)로 닿는다. Docker 데몬이 필요해 Container Apps 잡이 아니라 VM 이다.
// 보안:
//   - 공인 IP 없음. 인바운드는 NSG 기본 규칙(인터넷 거부). 아웃바운드는 NAT Gateway(러너 서브넷 전용)로만.
//   - 비밀번호 로그인 끔. SSH 공개 키는 형식상 필요해서 받지만 개인 키는 보관하지 않고, 관리는 Run Command 로 한다.
//   - Trusted Launch(보안 부팅 · vTPM), 플랫폼 자동 패치.
//   - Azure 권한은 VM 에 주지 않는다(관리 ID 없음). 워크플로가 OIDC 로 로그인한 환경별 배포 관리 ID(infra/bootstrap, 결정 X9)의 권한만 쓴다.
//   - 러너 등록 토큰은 IaC 에 넣지 않는다 — 배포 후 사람 승인 절차로 Run Command 보호 파라미터로 전달(런북).

@description('배치 위치')
param location string

@description('공통 태그')
param tags object

@description('VM 이름')
param name string

@description('snet-runner 서브넷 ID')
param subnetId string

@description('VM 크기')
param vmSize string

@description('관리자 SSH 공개 키(공개 키만)')
param sshPublicKey string

@description('관리자 사용자 이름')
param adminUsername string = 'rfcadmin'

resource nic 'Microsoft.Network/networkInterfaces@2024-05-01' = {
  name: '${name}-nic'
  location: location
  tags: tags
  properties: {
    ipConfigurations: [
      {
        name: 'ipconfig1'
        properties: {
          privateIPAllocationMethod: 'Dynamic'
          subnet: {
            id: subnetId
          }
          // publicIPAddress 없음 — 아웃바운드는 서브넷의 NAT Gateway
        }
      }
    ]
  }
}

resource vm 'Microsoft.Compute/virtualMachines@2024-07-01' = {
  name: name
  location: location
  tags: tags
  properties: {
    hardwareProfile: {
      vmSize: vmSize
    }
    securityProfile: {
      securityType: 'TrustedLaunch'
      uefiSettings: {
        secureBootEnabled: true
        vTpmEnabled: true
      }
    }
    storageProfile: {
      imageReference: {
        publisher: 'Canonical'
        offer: 'ubuntu-24_04-lts'
        sku: 'server'
        version: 'latest'
      }
      osDisk: {
        name: '${name}-osdisk'
        createOption: 'FromImage'
        deleteOption: 'Delete'
        diskSizeGB: 64
        managedDisk: {
          storageAccountType: 'StandardSSD_LRS'
        }
      }
    }
    osProfile: {
      computerName: name
      adminUsername: adminUsername
      // Docker · Azure CLI 설치와 runner 계정 준비만 한다(등록 토큰·러너 바이너리는 런북 절차)
      customData: base64(loadTextContent('../runner/cloud-init.yaml'))
      allowExtensionOperations: true
      linuxConfiguration: {
        disablePasswordAuthentication: true
        provisionVMAgent: true
        ssh: {
          publicKeys: [
            {
              path: '/home/${adminUsername}/.ssh/authorized_keys'
              keyData: sshPublicKey
            }
          ]
        }
        patchSettings: {
          patchMode: 'AutomaticByPlatform'
          assessmentMode: 'AutomaticByPlatform'
        }
      }
    }
    networkProfile: {
      networkInterfaces: [
        {
          id: nic.id
          properties: {
            deleteOption: 'Delete'
          }
        }
      ]
    }
    diagnosticsProfile: {
      bootDiagnostics: {
        enabled: true // 관리형 저장소(계정 키 없음)
      }
    }
  }
}

output vmName string = vm.name
