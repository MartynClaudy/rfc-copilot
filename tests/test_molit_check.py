"""실거래가 실제 엔드포인트·키 검증 스크립트의 판정 시험 — 네트워크 없이 응답을 바꿔 끼운다(07_integration §1 · AC-7)."""
import json
import sys

from _helpers import ROOT

sys.path.insert(0, str(ROOT / "proof"))
import molit_live_check as mc  # noqa: E402

RENT_ITEM = ("<item><dealYear>2025</dealYear><dealMonth>10</dealMonth><deposit>50,000</deposit><monthlyRent>360</monthlyRent>"
             "<excluUseAr>84.99</excluUseAr><umdNm>역삼동</umdNm></item>")
TRADE_ITEM = ("<item><dealYear>2025</dealYear><dealMonth>10</dealMonth><dealAmount>154,000</dealAmount>"
              "<excluUseAr>31.402</excluUseAr><umdNm>삼성동</umdNm></item>")


def ok_xml(item, total):
    """정상 응답 모양(header/resultCode 000 · body/items · totalCount)."""
    return (f"<response><header><resultCode>000</resultCode><resultMsg>OK</resultMsg></header>"
            f"<body><items>{item}</items><totalCount>{total}</totalCount></body></response>")


AUTH_ERR = ("<OpenAPI_ServiceResponse><cmmMsgHeader><errMsg>SERVICE ERROR</errMsg>"
            "<returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</returnAuthMsg><returnReasonCode>30</returnReasonCode>"
            "</cmmMsgHeader></OpenAPI_ServiceResponse>")


def fake(seen, trade_approved=True):
    """경로·키에 따라 응답을 돌려주는 가짜 fetch."""
    def f(path, params):
        seen.append((path, dict(params)))
        if params["serviceKey"] == "INVALIDKEY000":
            return 200, AUTH_ERR
        if "Rent" in path:
            return 200, ok_xml(RENT_ITEM, 2073)
        return (200, ok_xml(TRADE_ITEM, 311)) if trade_approved else (403, "Forbidden")
    return f


def test_real_shapes_pass_and_key_never_appears_in_result():
    seen, secret = [], "ZZZZSECRETSECRETSECRET"
    res = mc.check(secret, fetch=fake(seen))
    st = {c["name"]: c["status"] for c in res["checks"]}
    assert st == {"rent": "PASS", "trade": "PASS", "bad_key": "PASS"}
    assert res["key"] == "ZZZZ****" and secret not in json.dumps(res, ensure_ascii=False)
    assert {p for p, _ in seen} == {mc.PATHS["rent"], mc.PATHS["trade"]}            # 호스트·경로는 수집기 정본을 쓴다
    assert all(p["LAWD_CD"] == "11680" and p["DEAL_YMD"] == "202510" for _, p in seen)


def test_auth_and_http_errors_are_classified_not_passed():
    assert mc.classify(200, AUTH_ERR)["code"] == "AUTH-30"
    assert mc.classify(403, "Forbidden")["code"] == "HTTP403"
    res = mc.check("ZZZZSECRET", fetch=fake([], trade_approved=False))
    st = {c["name"]: c["status"] for c in res["checks"]}
    assert st["rent"] == "PASS" and st["trade"] == "FAIL"                          # 미승인 API 는 실패로 드러난다


def test_missing_fields_fail():
    res = mc.check("k", fetch=lambda p, q: (200, ok_xml("<item><umdNm>역삼동</umdNm></item>", 1)))
    assert {c["name"]: c["status"] for c in res["checks"]}["rent"] == "FAIL"


def test_no_key_is_not_run(monkeypatch=None):
    import os
    old = os.environ.pop("DATA_GO_KR_API_KEY", None)
    real = mc.read_key
    try:
        mc.read_key = lambda: ""
        assert mc.main(["--json", str(ROOT / "tmp" / "molit-notrun.json")]) == 2       # 키가 없으면 통과로 세지 않는다
    finally:
        mc.read_key = real
        if old is not None:
            os.environ["DATA_GO_KR_API_KEY"] = old
