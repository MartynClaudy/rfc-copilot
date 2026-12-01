"""R-ONE 통계 Open API 실제 쿼리 검증(결정 D8 · 07_integration §2.1).

한국부동산원 R-ONE(`https://www.reb.or.kr/r-one/openapi/`)을 실제로 불러 아래를 판정한다(하나라도 실패면 exit 1).
  1) 통계표 목록(SttsApiTbl) — INFO-000, 행 구조(STATBL_ID·STATBL_NM·DTACYCLE_CD)
  2) 항목 목록(SttsApiTblItm) — INFO-000, ITM_ID·ITM_NM
  3) 데이터 조회(SttsApiTblData) — CLS_ID(지역)·시점 1건, 기간(START_WRTTIME~END_WRTTIME) 조회, 행 필드(DTA_VAL·WRTTIME_DESC 등)
  4) 오류 구분 — 필수값 누락 ERROR-300, 데이터 없음 INFO-200(접근 실패와 다름), 잘못된 키 ERROR-290
  5) 인증키가 있으면(RONE_API_KEY): 키 없는 샘플 모드(요청당 5행·고정 5개 통계표)를 넘어 '아파트 매매가격지수(월)' 통계표를 찾아
     서울 데이터를 조회한다. 키가 없으면 이 단계는 NOT RUN 으로 기록한다(통과로 세지 않음).
왜: RAG 통계 카드(D8)의 원천으로 쓰기 전에, 문서가 아니라 실제 응답으로 요청 형식·오류 코드·키 없는 제한을 확인하려고.
키는 환경변수 RONE_API_KEY(Windows 사용자 환경변수 포함)에서만 읽고 출력하지 않는다(앞 4자 + ****). 키가 든 URL 은 로그·예외 메시지에 남기지 않는다.
응답 Content-Type 이 text/html 로 오므로 헤더가 아니라 본문을 JSON 으로 해석한다. 표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://www.reb.or.kr/r-one/openapi/"
SAMPLE_TABLE = "A_2024_00901"   # (월) 지역별 지가지수 — 키 없는 샘플 모드에서 받을 수 있는 통계표
NATIONWIDE = 500001             # 분류 '전국'


def use_utf8_console() -> None:
    """표준 출력·오류를 UTF-8로 고정한다(한글 출력 기본)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def mask(key: str) -> str:
    """키를 앞 4자 + **** 로만 보여 준다."""
    return (key[:4] + "****") if key else "(없음)"


def read_key() -> str:
    """환경변수 RONE_API_KEY → 없으면 Windows 사용자 환경변수(레지스트리 HKCU\\Environment)에서 읽는다. 값은 출력하지 않는다."""
    key = os.environ.get("RONE_API_KEY", "").strip()
    if key or os.name != "nt":
        return key
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as h:
            return str(winreg.QueryValueEx(h, "RONE_API_KEY")[0]).strip()
    except OSError:
        return ""


def http_fetch(endpoint: str, params: dict, timeout: float = 30.0) -> str:
    """실제 HTTP GET. 실패 메시지에 URL(키 포함 가능)을 넣지 않는다."""
    url = BASE + endpoint + ".do?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.read().decode("utf-8")
    except Exception as exc:  # noqa: BLE001 — 접근 실패를 결과로 남긴다
        raise ConnectionError(f"{endpoint} 접근 실패: {type(exc).__name__}") from None


def parse(endpoint: str, body: str) -> dict:
    """응답 본문을 {code, message, total, rows} 로 정리한다. 성공은 {endpoint:[{head},{row}]}, 오류는 {RESULT}."""
    d = json.loads(body)
    if endpoint in d:
        head, rows = d[endpoint][0]["head"], d[endpoint][1]["row"]
        res = head[1]["RESULT"]
        return {"code": res["CODE"], "message": res["MESSAGE"], "total": head[0]["list_total_count"], "rows": rows}
    res = d.get("RESULT") or {}
    return {"code": res.get("CODE", "UNKNOWN"), "message": res.get("MESSAGE", ""), "total": 0, "rows": []}


def check(fetch=http_fetch, key: str = "", pause: float = 0.3) -> dict:
    """판정 결과 {'checks': [...], 'key': 마스킹} 를 돌려준다. fetch 는 시험에서 바꿔 끼운다."""
    out: dict = {"key": mask(key), "checks": []}

    def add(name, status, detail):
        """판정 1건을 기록한다."""
        out["checks"].append({"name": name, "status": status, "detail": detail})

    def call(ep, **p):
        """공통 인자를 붙여 부르고 정리한다(키가 있으면 KEY 를 넣는다)."""
        params = {"Type": "json", "pIndex": 1, "pSize": 100, **p}
        if key and "KEY" not in p:
            params["KEY"] = key
        time.sleep(pause)
        return parse(ep, fetch(ep, params))

    try:
        r = call("SttsApiTbl")
        ok = r["code"] == "INFO-000" and r["rows"] and {"STATBL_ID", "STATBL_NM", "DTACYCLE_CD"} <= set(r["rows"][0])
        add("tables", "PASS" if ok else "FAIL", f"{r['code']} · 통계표 {r['total']}개 · 받은 행 {len(r['rows'])}")
        sample_mode = len(r["rows"]) < min(100, r["total"])
        add("sample_mode", "INFO", "키 없는 샘플 모드(요청당 행 제한)" if sample_mode else "제한 없음(인증키 적용)")

        r = call("SttsApiTblItm", STATBL_ID=SAMPLE_TABLE)
        ok = r["code"] == "INFO-000" and r["rows"] and {"ITM_ID", "ITM_NM"} <= set(r["rows"][0])
        add("items", "PASS" if ok else "FAIL", f"{SAMPLE_TABLE} {r['code']} · 항목 {r['total']}개")

        r = call("SttsApiTblData", STATBL_ID=SAMPLE_TABLE, DTACYCLE_CD="MM", CLS_ID=NATIONWIDE, WRTTIME_IDTFR_ID="202509")
        need = {"CLS_ID", "CLS_FULLNM", "ITM_NM", "DTA_VAL", "WRTTIME_IDTFR_ID", "WRTTIME_DESC"}
        ok = r["code"] == "INFO-000" and r["total"] == 1 and need <= set(r["rows"][0]) and r["rows"][0]["CLS_ID"] == NATIONWIDE
        v = r["rows"][0] if r["rows"] else {}
        add("data_point", "PASS" if ok else "FAIL", f"{r['code']} · {v.get('CLS_FULLNM')} {v.get('WRTTIME_DESC')} = {v.get('DTA_VAL')}")

        r = call("SttsApiTblData", STATBL_ID=SAMPLE_TABLE, DTACYCLE_CD="MM", CLS_ID=NATIONWIDE,
                 START_WRTTIME="202501", END_WRTTIME="202509")
        months = [x["WRTTIME_IDTFR_ID"] for x in r["rows"]]
        ok = r["code"] == "INFO-000" and r["total"] == 9 and months == sorted(months) and months[0] == "202501"
        add("data_range", "PASS" if ok else "FAIL", f"{r['code']} · 기간 9개월 중 total {r['total']} · 받은 행 {len(months)}")

        cases = (("err_missing", "SttsApiTblItm", {}, "ERROR-300"),
                 ("err_no_data", "SttsApiTblData", {"STATBL_ID": SAMPLE_TABLE, "DTACYCLE_CD": "MM", "WRTTIME_IDTFR_ID": "209901"}, "INFO-200"),
                 ("err_bad_key", "SttsApiTblData", {"STATBL_ID": SAMPLE_TABLE, "DTACYCLE_CD": "MM", "WRTTIME_IDTFR_ID": "202509", "KEY": "INVALIDKEY000"}, "ERROR-290"))
        for name, ep, p, want in cases:
            r = call(ep, **p)
            add(name, "PASS" if r["code"] == want else "FAIL", f"기대 {want} · 받은 {r['code']} {r['message']}")

        if not key:
            add("apt_index", "NOT RUN", "RONE_API_KEY 없음 — 샘플 모드는 고정 5개 통계표뿐이라 아파트 매매가격지수를 조회할 수 없다(D8)")
        else:
            found, page = None, 1
            while found is None:
                r = call("SttsApiTbl", pIndex=page, pSize=100)
                for row in r["rows"]:
                    nm = row["STATBL_NM"]
                    if "아파트" in nm and "매매가격지수" in nm and row["DTACYCLE_CD"] == "MM":
                        found = row
                        break
                if found or page * 100 >= r["total"] or not r["rows"]:
                    break
                page += 1
            if not found:
                add("apt_index", "FAIL", "인증키로도 '아파트 매매가격지수(월)' 통계표를 찾지 못함")
            else:
                r = call("SttsApiTblData", STATBL_ID=found["STATBL_ID"], DTACYCLE_CD="MM", pSize=1000)
                seoul = [x for x in r["rows"] if str(x.get("CLS_FULLNM", "")).startswith("서울")]
                ok = r["code"] == "INFO-000" and seoul
                add("apt_index", "PASS" if ok else "FAIL",
                    f"{found['STATBL_ID']} {found['STATBL_NM']} · {r['code']} · 서울 행 {len(seoul)}")
    except (ConnectionError, ValueError, KeyError, IndexError) as exc:
        add("access", "FAIL", f"{type(exc).__name__}: {exc}")
    return out


def main(argv=None) -> int:
    """명령행: 판정 결과를 표로 찍고 tmp/rone-live-results.json 에 남긴다."""
    use_utf8_console()
    ap = argparse.ArgumentParser(description="R-ONE Open API 실제 쿼리 검증")
    ap.add_argument("--json", default=str(ROOT / "tmp" / "rone-live-results.json"))
    a = ap.parse_args(argv)
    key = read_key()
    res = check(key=key)
    for c in res["checks"]:
        print(f"{c['status']:<8} {c['name']:<12} {c['detail']}")
    Path(a.json).parent.mkdir(parents=True, exist_ok=True)
    Path(a.json).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    failed = [c for c in res["checks"] if c["status"] == "FAIL"]
    print(f"== {'FAIL' if failed else 'PASS'} (인증키 {res['key']})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
