"""R-ONE 실제 쿼리 검증 스크립트의 판정 로직 시험 — 네트워크 없이 응답을 바꿔 끼운다(결정 D8 · 07_integration §2.1)."""
import json
import sys

from _helpers import ROOT

sys.path.insert(0, str(ROOT / "proof"))
import rone_live_check as rc  # noqa: E402

ROW_TBL = {"STATBL_ID": "A_2024_00901", "STATBL_NM": "(월) 지역별 지가지수", "DTACYCLE_CD": "MM"}
ROW_DATA = {"CLS_ID": 500001, "CLS_FULLNM": "전국", "ITM_NM": "지수", "DTA_VAL": 98.19,
            "WRTTIME_IDTFR_ID": "202509", "WRTTIME_DESC": "2025년 9월"}


def ok(ep, total, rows):
    """성공 응답 모양(R-ONE 실제 응답과 같은 구조)."""
    return json.dumps({ep: [{"head": [{"list_total_count": total}, {"RESULT": {"CODE": "INFO-000", "MESSAGE": "정상"}}]},
                            {"row": rows}]}, ensure_ascii=False)


def err(code):
    """오류 응답 모양."""
    return json.dumps({"RESULT": {"CODE": code, "MESSAGE": "m"}})


def fake(seen, key_sample=True, apt=False):
    """요청 인자에 따라 응답을 돌려주는 가짜 fetch. 받은 인자는 seen 에 쌓는다."""
    def f(ep, params):
        seen.append((ep, dict(params)))
        if params.get("KEY") == "INVALIDKEY000":
            return err("ERROR-290")
        if ep == "SttsApiTbl":
            rows = [ROW_TBL] * 5
            if apt:
                rows = rows + [{"STATBL_ID": "A_APT", "STATBL_NM": "(월) 아파트 매매가격지수", "DTACYCLE_CD": "MM"}]
            return ok(ep, 770, rows)
        if ep == "SttsApiTblItm":
            return ok(ep, 5612, [{"ITM_ID": 500001, "ITM_NM": "전국"}]) if "STATBL_ID" in params else err("ERROR-300")
        if params.get("WRTTIME_IDTFR_ID") == "209901":
            return err("INFO-200")
        if "START_WRTTIME" in params:
            return ok(ep, 9, [dict(ROW_DATA, WRTTIME_IDTFR_ID=f"20250{i}") for i in range(1, 6)])
        if params.get("STATBL_ID") == "A_APT":
            return ok(ep, 2, [dict(ROW_DATA, CLS_FULLNM="서울>강남구"), dict(ROW_DATA, CLS_FULLNM="부산")])
        return ok(ep, 1, [ROW_DATA])
    return f


def by_name(res):
    """판정 이름 → 상태."""
    return {c["name"]: c["status"] for c in res["checks"]}


def test_keyless_run_passes_and_apartment_index_is_not_run():
    seen = []
    res = rc.check(fetch=fake(seen), key="", pause=0)
    st = by_name(res)
    assert all(st[n] == "PASS" for n in ("tables", "items", "data_point", "data_range", "err_missing", "err_no_data", "err_bad_key"))
    assert st["apt_index"] == "NOT RUN" and st["sample_mode"] == "INFO"        # 키 없으면 통과로 세지 않는다
    assert all("KEY" not in p or p["KEY"] == "INVALIDKEY000" for _, p in seen)  # 키 없으면 KEY 인자를 보내지 않는다


def test_error_codes_are_distinguished_not_treated_as_empty_success():
    seen = []
    res = rc.check(fetch=fake(seen), pause=0)
    details = {c["name"]: c["detail"] for c in res["checks"]}
    assert "INFO-200" in details["err_no_data"] and "ERROR-300" in details["err_missing"]   # 데이터 없음 ≠ 요청 오류
    assert rc.parse("SttsApiTblData", err("INFO-200")) == {"code": "INFO-200", "message": "m", "total": 0, "rows": []}


def test_with_key_finds_apartment_index_and_never_leaks_key():
    seen = []
    secret = "ABCD1234SECRETVALUE"
    res = rc.check(fetch=fake(seen, apt=True), key=secret, pause=0)
    assert by_name(res)["apt_index"] == "PASS"
    assert res["key"] == "ABCD****"
    assert secret not in json.dumps(res, ensure_ascii=False)                 # 결과·출력에 키가 남지 않는다
    assert any(p.get("KEY") == secret for _, p in seen)                    # 요청에는 실어 보낸다


def test_access_failure_is_recorded_without_url():
    def boom(ep, params):
        raise ConnectionError(f"{ep} 접근 실패: URLError")
    res = rc.check(fetch=boom, key="ZZZZSECRET", pause=0)
    assert by_name(res) == {"access": "FAIL"}
    assert "ZZZZSECRET" not in res["checks"][0]["detail"] and "http" not in res["checks"][0]["detail"]
