"""외부 원천 키를 Key Vault 비밀로 등록한다(런북 "외부 원천 키 등록" · 결정 X12) — 공용 접근이 꺼진 볼트라 ARM 관리 경로를 쓴다.

왜: 볼트는 publicNetworkAccess Disabled + Private Endpoint 라 PC 에서 데이터 평면(vault.azure.net)으로 쓸 수 없다.
    ARM(management.azure.com)의 vaults/secrets PUT 은 관리 평면이라 네트워크 규칙과 무관하게 동작한다(권한: 볼트의 Contributor 이상).
안전:
  - 키 값은 명령줄 인자로 받지 않는다. 환경변수(또는 Windows 사용자 환경변수 — 레지스트리 HKCU\\Environment)에서만 읽는다.
  - 키 값·액세스 토큰을 화면·파일·로그에 남기지 않는다(앞 4자 + **** 만). 응답에도 값이 없음을 확인해 출력한다.
사용: python -I -X utf8 infra/scripts/kv_put_secret.py <리소스그룹> <비밀 이름> <환경변수 이름>
  예: python -I -X utf8 infra/scripts/kv_put_secret.py rfc-dev-rg rone-api-key RONE_API_KEY
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request


def read_env(name: str) -> str:
    """환경변수 → Windows 사용자 환경변수 순으로 값을 읽는다(출력하지 않음)."""
    value = os.environ.get(name, "").strip()
    if value or os.name != "nt":
        return value
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as h:
            return str(winreg.QueryValueEx(h, name)[0]).strip()
    except OSError:
        return ""


def az(*args: str) -> str:
    """az CLI 를 불러 tsv 한 값을 돌려준다(출력은 화면에 찍지 않는다)."""
    return subprocess.run(["az", *args, "-o", "tsv"], capture_output=True, text=True, shell=os.name == "nt").stdout.strip()


def main(argv: list[str]) -> int:
    """비밀 1건을 만든다. 성공 0, 키 없음 2, 실패 1."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if len(argv) != 3:
        print(__doc__)
        return 2
    rg, secret_name, env_name = argv
    value = read_env(env_name)
    if not value:
        print(f"NOT RUN  {env_name} 없음 — 사용자 환경변수로 먼저 등록하세요")
        return 2
    masked = value[:4] + "****"
    sub = az("account", "show", "--query", "id")
    vault = az("keyvault", "list", "-g", rg, "--query", "[0].name")
    token = az("account", "get-access-token", "--query", "accessToken")
    if not (sub and vault and token):
        print("실패: az 로그인·리소스 그룹·볼트를 확인하세요")
        return 1
    url = (f"https://management.azure.com/subscriptions/{sub}/resourceGroups/{rg}/providers/Microsoft.KeyVault/"
           f"vaults/{vault}/secrets/{secret_name}?api-version=2023-07-01")
    body = json.dumps({"properties": {"value": value, "contentType": f"{env_name}", "attributes": {"enabled": True}}}).encode()
    req = urllib.request.Request(url, data=body, method="PUT",
                                 headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            res = json.loads(r.read().decode("utf-8"))
            props = res.get("properties", {})
            print(f"PASS  {vault}/{res.get('name')} · HTTP {r.status} · 응답에 값 포함 {'value' in props} · 키 {masked}")
            return 0
    except urllib.error.HTTPError as e:
        print(f"FAIL  HTTP {e.code} " + e.read().decode("utf-8", errors="replace").replace(value, masked)[:300])
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
