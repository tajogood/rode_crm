"""API 시나리오: 권한, 개인정보, 미연동 표시, AI 차단, 대시보드 정합성, 파일 업로드."""
from decimal import Decimal

from sqlalchemy import text

from app.services.ai import AIRequestBlocked, validate_readonly_sql


def test_unauthenticated_and_unauthorized(client, marketer, counselor):
    assert client.get("/api/customers").status_code == 401
    # 마케팅 담당자는 사용자 관리·감사로그·연동 인증정보 설정 불가
    assert client.get("/api/admin/users", headers=marketer).status_code == 403
    assert client.put("/api/integrations/instagram/credentials", json={"credentials": {"x": "y"}},
                      headers=marketer).status_code == 403
    # 상담 담당자는 고객 삭제 불가
    assert client.delete("/api/customers/1", headers=counselor).status_code == 403


def test_pii_masked_without_permission(client, marketer, counselor):
    m = client.get("/api/customers?size=5", headers=marketer).json()["items"]
    c = client.get("/api/customers?size=5", headers=counselor).json()["items"]
    with_phone = [x for x in m if x["phone"]]
    assert with_phone and all("****" in x["phone"] for x in with_phone)
    assert any(x["phone"] and "****" not in x["phone"] for x in c)


def test_unconnected_channels_never_shown_as_connected(client, admin):
    items = client.get("/api/integrations", headers=admin).json()
    by = {i["code"]: i for i in (items["items"] if isinstance(items, dict) else items)}
    assert by["ga4"]["status"] == "Not Connected"
    assert by["youtube"]["status"] == "Not Connected"
    assert by["kakao_channel"]["status"] == "Authentication Required"
    assert all(i["status"] != "Connected" for i in by.values())
    d = client.get("/api/dashboard", headers=admin).json()
    assert d["kpis"]["web_visitors"]["value"] is None and d["kpis"]["web_visitors"]["status"] == "미연동"


def test_kakao_sync_fails_honestly(client, admin):
    r = client.post("/api/integrations/kakao_channel/sync", headers=admin).json()
    assert r["status"] == "failed" and r["integration"]["status"] == "Authentication Required"


def test_ai_blocks_sensitive_and_write_requests(client, admin):
    for q in ["고객 주민번호 알려줘", "VIP 고객에게 문자 보내줘", "고객 데이터 삭제해줘"]:
        r = client.post("/api/ai/ask", json={"question": q}, headers=admin).json()
        assert r.get("blocked") is True, q
    ok = client.post("/api/ai/ask", json={"question": "지난달 시설별 매출 알려줘"}, headers=admin).json()
    assert not ok.get("blocked")


def test_readonly_sql_validator():
    for bad in ["DELETE FROM customers", "SELECT 1; DROP TABLE customers", "SELECT * FROM users",
                "SELECT phone FROM customers", "UPDATE customers SET name='x'"]:
        try:
            validate_readonly_sql(bad)
        except AIRequestBlocked:
            continue
        raise AssertionError(bad)
    assert validate_readonly_sql("select count(*) from reservations").endswith("LIMIT 200")


def test_dashboard_matches_raw_aggregates(client, admin, db):
    d = client.get("/api/dashboard?period=12m", headers=admin).json()
    p = d["period"]
    raw = db.execute(text("""
        SELECT (SELECT COALESCE(SUM(amount),0) FROM payments WHERE paid_at >= :s AND paid_at < :e)
             - (SELECT COALESCE(SUM(amount),0) FROM refunds WHERE refunded_at >= :s AND refunded_at < :e)
    """), {"s": p["start"], "e": p["end"]}).scalar()
    assert Decimal(str(d["kpis"]["revenue"]["value"])) == Decimal(raw)
    total = db.execute(text("SELECT COUNT(*) FROM customers WHERE status='active'")).scalar()
    assert d["kpis"]["total_customers"]["value"] == total


def test_customer_totals_match_payments(db):
    a = db.execute(text("SELECT COALESCE(SUM(total_amount),0) FROM customers")).scalar()
    b = db.execute(text("""SELECT (SELECT COALESCE(SUM(amount),0) FROM payments WHERE customer_id IS NOT NULL)
        - (SELECT COALESCE(SUM(f.amount),0) FROM refunds f JOIN payments p ON p.id=f.payment_id
           WHERE p.customer_id IS NOT NULL)""")).scalar()
    assert a == b


def test_consent_revoke_excludes_from_marketing(client, admin, db):
    cid = db.execute(text("SELECT id FROM customers WHERE marketing_consent AND status='active' LIMIT 1")).scalar()
    r = client.post(f"/api/customers/{cid}/consent/revoke", json={}, headers=admin)
    assert r.status_code == 200
    c = client.get(f"/api/customers/{cid}", headers=admin).json()
    cust = c.get("customer", c)
    assert cust["marketing_consent"] is False
    ids = [x["id"] for x in client.get("/api/customers?consent=true&size=200", headers=admin).json()["items"]]
    assert cid not in ids


def test_personal_data_delete_anonymizes(client, admin, db):
    cid = db.execute(text("SELECT id FROM customers WHERE status='active' AND phone IS NOT NULL "
                          "ORDER BY id DESC LIMIT 1")).scalar()
    assert client.delete(f"/api/customers/{cid}", headers=admin).status_code == 200
    db.expire_all()
    row = db.execute(text("SELECT name, phone, email, status FROM customers WHERE id=:i"), {"i": cid}).one()
    assert row.phone is None and row.email is None and row.status == "deleted" and "삭제" in row.name
    assert db.execute(text("SELECT COUNT(*) FROM audit_logs WHERE action='delete_personal_data' "
                           "AND entity_id=:i"), {"i": str(cid)}).scalar() == 1


def test_merge_and_undo(client, admin):
    dup = client.get("/api/customers/duplicates", headers=admin).json()
    assert dup, "데모 데이터에는 중복 후보가 있어야 합니다"
    a, b = (x["id"] for x in dup[0]["customers"])
    r = client.post("/api/customers/merge", json={"primary_id": a, "secondary_id": b}, headers=admin)
    assert r.status_code == 200, r.text
    hid = r.json()["history_id"]
    assert client.get(f"/api/customers/{b}", headers=admin).json()["redirect_to"] == a
    assert client.post(f"/api/customers/merge/{hid}/undo", headers=admin).status_code == 200
    assert client.get(f"/api/customers/{b}", headers=admin).json()["customer"]["status"] == "active"


CSV = ("예약번호,이름,연락처,시설,이용일시,종료일시,상태,결제금액\n"
       "T-CSV-1,업로드가,010-6666-0001,체임버홀,2026-12-24 10:00,2026-12-24 12:00,확정,200000\n"
       "T-CSV-2,업로드나,010-6666-0002,야외무대,2026-12-24 10:00,2026-12-24 12:00,확정,100000\n").encode("utf-8")


def _upload(client, admin):
    r = client.post("/api/imports/upload", headers=admin, data={"data_type": "reservations"},
                    files={"file": ("t.csv", CSV, "text/csv")})
    assert r.status_code == 200, r.text
    j = r.json()
    v = client.post(f"/api/imports/{j['id']}/validate", headers=admin, json={"mapping": j["mapping"]}).json()
    return j, v


def test_file_upload_validate_commit_repeat_rollback(client, admin, db):
    j, v = _upload(client, admin)
    assert v["error_rows"] == 1  # 등록되지 않은 시설
    c = client.post(f"/api/imports/{j['id']}/commit", headers=admin).json()
    assert c["success_rows"] == 1
    # 같은 파일 재업로드: 경고 + 중복 생성 없음
    j2, v2 = _upload(client, admin)
    assert j2["same_file_warning"]
    c2 = client.post(f"/api/imports/{j2['id']}/commit", headers=admin).json()
    assert c2["success_rows"] in (0, 1)
    n = "SELECT COUNT(*) FROM reservations WHERE external_id='T-CSV-1'"
    assert db.execute(text(n)).scalar() == 1  # 재업로드해도 중복 생성 없음
    assert client.post(f"/api/imports/{j['id']}/rollback", headers=admin).status_code == 200
    db.rollback()
    assert db.execute(text(n)).scalar() == 0  # 롤백하면 해당 업로드로 생긴 데이터 제거
