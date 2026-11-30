#!/usr/bin/env bash
# 러너 등록(결정 X8) — 배포 후 사람 승인 절차로 Run Command 를 통해 VM 안에서 한 번 실행한다(런북 "러너 등록").
# 입력(환경 변수):
#   RUNNER_VERSION  actions/runner 릴리스 버전(예: 2.xxx.x) — GitHub 릴리스 페이지에서 확인
#   RUNNER_SHA256   그 버전 linux-x64 tar.gz 의 SHA-256(릴리스 노트에 적힌 값) — 다르면 설치하지 않는다
#   RUNNER_URL      https://github.com/<owner>/<repo>(저장소 단위 러너만 — 조직 전체에 열지 않는다)
#   RUNNER_TOKEN    등록 토큰(1시간 유효). Run Command 보호 파라미터로만 넘긴다. 이 스크립트는 값을 출력하지 않는다.
set -euo pipefail
set +x   # 토큰이 실행 기록에 남지 않게 한다

for v in RUNNER_VERSION RUNNER_SHA256 RUNNER_URL RUNNER_TOKEN; do
  if [ -z "${!v:-}" ]; then echo "입력 누락: $v" >&2; exit 2; fi
done
case "$RUNNER_URL" in
  https://github.com/*/*) ;;
  *) echo "RUNNER_URL 은 저장소 주소(https://github.com/<owner>/<repo>)여야 한다" >&2; exit 2 ;;
esac

DIR=/opt/actions-runner
PKG="actions-runner-linux-x64-${RUNNER_VERSION}.tar.gz"
install -d -o runner -g runner "$DIR"
cd "$DIR"

curl -fsSL -o "$PKG" "https://github.com/actions/runner/releases/download/v${RUNNER_VERSION}/${PKG}"
echo "${RUNNER_SHA256}  ${PKG}" | sha256sum -c -        # 해시가 다르면 여기서 멈춘다
tar xzf "$PKG" && rm -f "$PKG"
chown -R runner:runner "$DIR"
./bin/installdependencies.sh

# 레이블 rfc-vnet: release.yml 의 build 잡만 이 레이블을 쓴다(PR 게이트는 호스티드 러너 — 포크 PR 코드가 VNet 에 닿지 않게)
sudo -u runner ./config.sh --unattended --replace \
  --url "$RUNNER_URL" --token "$RUNNER_TOKEN" \
  --name "$(hostname)" --labels rfc-vnet --work _work
./svc.sh install runner
./svc.sh start
echo "러너 등록 완료: $(hostname) · 레이블 rfc-vnet"
