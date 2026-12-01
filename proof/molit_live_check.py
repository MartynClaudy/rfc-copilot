"""국토교통부 아파트 실거래가 Open API(공공데이터포털) 실제 엔드포인트·인증키 검증(07_integration §1 · AC-6·7).

판정(하나라도 실패면 exit 1, 키가 없으면 NOT RUN exit 2):
  1) 전월세 RTMSDataSvcAptRent — 결과 코드 000, totalCount, 항목 필드(보증금·월세·전용면적·법정동·계약년월)
  2) 매매   RTMSDataSvcAptTrade — 같은 키로 결과 코드 000(활용신청이 안 된 API 면 승인 오류로 구분해 기록)
  3) 잘못된 키 — 포털이 돌려주는 인증 오류 형식(키 없이 비교)
왜: 키를 운영 수집(collector)에 넣기 전에, 실제 엔드포인트와 키가 승인된 상태인지 응답으로 확인하려고.
키는 환경변수 DATA_GO_KR_API_KEY → 없으면 Windows 사용자 환경변수(레지스트리 HKCU\\Environment)에서만 읽는다.
키 값·요청 URL 은 화면·파일·예외 어디에도 남기지 않는다(앞 4자 + ****). 호스트는 apis.data.go.kr 고정(collector.HOST).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services.ingest.collector import HOST, PATHS, mask_key  # noqa: E402

RENT_FIELDS = {"deposit", "monthlyRent", "excluUseAr", "umdNm", "dealYear", "dealMonth"}
TRADE_FIELDS = {"dealAmount", "excluUseAr", "umdNm", "dealYear", "dealMonth"}


def use_utf8_console() -> None:
    """표준 출력·오류를 UTF-8로 고정한다(한글 출력 기본)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def read_key() -> str:
    """환경변수 → Windows 사용자 환경변수(레지스트리) 순으로 키를 읽는다. 값은 돌려주기만 하고 출력하지 않는다."""
    key = os.environ.get("DATA_GO_KR_API_KEY", "").strip()
    if key or os.name != "nt":
        return key
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as h:
            return str(winreg.QueryValueEx(h, "DATA_GO_KR_API_KEY")[0]).strip()
    except OSError:
        return ""


def http_fetch(path: str, params: dict, timeout: float = 20.0) -> tuple[int, str]:
    """실제 HTTPS GET(호스트 고정). 실패해도 URL 을 메시지에 넣지 않는다."""
    url = f"https://{HOST}{path}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:   # noqa: S310 - 호스트 고정
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        raise ConnectionError(f"{path.split('/')[2]} 접근 실패: {type(exc).__name__}") from None


def classify(status: int, body: str) -> dict:
    """응답을 {code, msg, total, items} 로 정리한다. 일반 응답(header/resultCode)과 포털 인증 오류(cmmMsgHeader) 둘 다 본다."""
    text = body.strip()
    if not text.startswith("<"):
        return {"code": f"HTTP{status}", "msg": text[:80], "total": 0, "items": []}
    root = ET.fromstring(text)
    auth = root.find(".//cmmMsgHeader")
    if auth is not None:
        return {"code": "AUTH-" + (auth.findtext("returnReasonCode") or "?"),
                "msg": auth.findtext("returnAuthMsg") or auth.findtext("errMsg") or "", "total": 0, "items": []}
    code = (root.findtext(".//header/resultCode") or "").strip()
    msg = (root.findtext(".//header/resultMsg") or "").strip()
    total = int((root.findtext(".//body/totalCount") or "0").strip() or 0)
    items = [{c.tag: (c.text or "").strip() for c in it} for it in root.iter("item")]
    return {"code": code, "msg": msg, "total": total, "items": items}


def check(key: str, fetch=http_fetch, lawd_cd: str = "11680", ym: str = "202510") -> dict:
    """판정 결과를 돌려준다. 키 원문은 결과에 넣지 않는다."""
    out: dict = {"key": mask_key(key), "lawd_cd": lawd_cd, "deal_ymd": ym, "checks": []}

    def add(name, status, detail):
        """판정 1건(키가 섞이면 가린다)."""
        if key:
            detail = detail.replace(key, mask_key(key))
        out["checks"].append({"name": name, "status": status, "detail": re.sub(r"(serviceKey=)[^&\s]+", r"\1****", detail)})

    base = {"LAWD_CD": lawd_cd, "DEAL_YMD": ym, "pageNo": 1, "numOfRows": 10}
    try:
        for kind, fields in (("rent", RENT_FIELDS), ("trade", TRADE_FIELDS)):
            r = classify(*fetch(PATHS[kind], {**base, "serviceKey": key}))
            if r["code"] in ("000", "00"):
                missing = sorted(fields - set(r["items"][0])) if r["items"] else []
                ok = r["total"] > 0 and r["items"] and not missing
                sample = r["items"][0] if r["items"] else {}
                shown = {k: sample.get(k) for k in sorted(fields) if k in sample}
                add(kind, "PASS" if ok else "FAIL",
                    f"결과 {r['code']} · totalCount {r['total']} · 받은 {len(r['items'])}건 · 누락 필드 {missing or '없음'} · 첫 행 {shown}")
            else:
                add(kind, "FAIL", f"결과 {r['code']} {r['msg']}(인증·승인 오류면 해당 API 활용신청·키 종류 확인)")
        r = classify(*fetch(PATHS["rent"], {**base, "serviceKey": "INVALIDKEY000"}))
        add("bad_key", "PASS" if r["code"] not in ("000", "00") else "FAIL", f"잘못된 키 → {r['code']} {r['msg']}")
    except (ConnectionError, ET.ParseError, ValueError) as exc:
        add("access", "FAIL", f"{type(exc).__name__}: {exc}")
    return out


def main(argv=None) -> int:
    """명령행: 판정 표 출력 + tmp/molit-live-results.json 기록."""
    use_utf8_console()
    ap = argparse.ArgumentParser(description="실거래가 Open API 실제 엔드포인트·키 검증")
    ap.add_argument("--lawd", default="11680")
    ap.add_argument("--ym", default="202510")
    ap.add_argument("--json", default=str(ROOT / "tmp" / "molit-live-results.json"))
    a = ap.parse_args(argv)
    key = read_key()
    if not key:
        print("NOT RUN  인증키 없음 — DATA_GO_KR_API_KEY(환경변수 또는 Windows 사용자 환경변수)를 먼저 등록하세요")
        return 2
    res = check(key, lawd_cd=a.lawd, ym=a.ym)
    for c in res["checks"]:
        print(f"{c['status']:<6} {c['name']:<8} {c['detail']}")
    Path(a.json).parent.mkdir(parents=True, exist_ok=True)
    Path(a.json).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    failed = [c for c in res["checks"] if c["status"] == "FAIL"]
    print(f"== {'FAIL' if failed else 'PASS'} (인증키 {res['key']}, LAWD_CD {a.lawd}, DEAL_YMD {a.ym})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
