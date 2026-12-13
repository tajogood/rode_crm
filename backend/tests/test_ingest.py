"""데이터 수집·고객 식별·예약/결제 시나리오."""
from decimal import Decimal

from sqlalchemy import func, select

from app.models import Customer, CustomerExternalId, Payment, Refund, Reservation, ReservationStatusHistory
from app.services.ingest import IngestContext, ValidationError, upsert_conversation, upsert_customer, upsert_reservation
from app.services.normalize import normalize_phone
from app.services.stats import recalc_customer_stats


def test_same_customer_from_multiple_systems_is_linked(db):
    """홈페이지·네이버예약에서 들어온 같은 전화번호 고객은 한 명으로 연결된다."""
    cid1, a1 = upsert_customer(db, IngestContext(source="homepage"),
                               {"external_id": "HP-T1", "name": "테스트가", "phone": "010-7777-0001"})
    cid2, a2 = upsert_customer(db, IngestContext(source="naver_booking"),
                               {"external_id": "NV-T1", "name": "테스트가", "phone": "01077770001"})
    assert a1 == "created" and a2 == "linked" and cid1 == cid2
    srcs = set(db.scalars(select(CustomerExternalId.source).where(CustomerExternalId.customer_id == cid1)))
    assert srcs == {"homepage", "naver_booking"}


def test_same_name_different_people_not_merged(db):
    """이름이 같아도 연락처가 다르면 별도 고객으로 생성한다 (이름만으로 자동 병합 금지)."""
    ctx = IngestContext(source="homepage")
    a, _ = upsert_customer(db, ctx, {"external_id": "HP-N1", "name": "동명이인", "phone": "010-7777-1001"})
    b, act = upsert_customer(db, ctx, {"external_id": "HP-N2", "name": "동명이인", "phone": "010-7777-1002"})
    assert a != b and act == "created"


def test_sns_nickname_only_is_not_linked(db):
    """SNS 닉네임만 있는 문의는 고객과 연결하지 않고 '미연결 프로필'로 둔다."""
    upsert_customer(db, IngestContext(source="homepage"),
                    {"external_id": "HP-S1", "name": "sun_piano", "phone": "010-7777-2001"})
    conv_id, _ = upsert_conversation(db, IngestContext(source="instagram"), {
        "external_id": "IG-DM-T1", "channel": "instagram_dm", "subject": "레슨실 문의",
        "sender": "sun_piano", "external_profile": "sun_piano"})
    from app.models import Conversation
    conv = db.get(Conversation, conv_id)
    assert conv.customer_id is None and conv.external_profile == "sun_piano"


def test_reservation_change_and_cancel_keeps_history(db):
    ctx = IngestContext(source="homepage")
    rec = {"external_id": "R-T1", "facility": "체임버홀", "status": "requested",
           "start_at": "2026-12-20 14:00", "end_at": "2026-12-20 17:00", "amount": "450,000",
           "customer_name": "예약테스트", "customer_phone": "010-7777-3001"}
    rid, act = upsert_reservation(db, ctx, rec)
    assert act == "created"
    rid2, act2 = upsert_reservation(db, ctx, {**rec, "status": "confirmed", "start_at": "2026-12-21 14:00",
                                              "end_at": "2026-12-21 17:00"})
    rid3, act3 = upsert_reservation(db, ctx, {**rec, "status": "cancelled"})
    assert rid == rid2 == rid3 and act2 == act3 == "updated"
    r = db.get(Reservation, rid)
    assert r.status == "cancelled" and r.cancelled_at is not None
    db.flush()
    hist = db.scalars(select(ReservationStatusHistory.status).where(
        ReservationStatusHistory.reservation_id == rid).order_by(ReservationStatusHistory.id)).all()
    assert hist == ["requested", "confirmed", "cancelled"]
    # 시간은 UTC 로 저장 (KST 14:00 → UTC 05:00)
    assert r.start_at.utcoffset().total_seconds() == 0 or r.start_at.hour == 5


def test_partial_refund_reflected_in_customer_total(db):
    ctx = IngestContext(source="homepage")
    rec = {"external_id": "R-T2", "facility": "체임버홀", "status": "completed", "start_at": "2026-11-01 10:00",
           "amount": 300000, "paid_amount": 300000, "customer_name": "환불테스트", "customer_phone": "010-7777-4001"}
    rid, _ = upsert_reservation(db, ctx, rec)
    upsert_reservation(db, ctx, {**rec, "refund_amount": 100000})
    db.flush()
    r = db.get(Reservation, rid)
    recalc_customer_stats(db, [r.customer_id])
    db.flush()
    c = db.get(Customer, r.customer_id)
    db.refresh(c)
    assert c.total_amount == Decimal("200000")
    pay = db.scalar(select(Payment).where(Payment.reservation_id == rid))
    assert db.scalar(select(func.sum(Refund.amount)).where(Refund.payment_id == pay.id)) == Decimal("100000")


def test_repeated_ingest_is_idempotent(db):
    ctx = IngestContext(source="homepage")
    rec = {"external_id": "R-T3", "facility": "체임버홀", "status": "confirmed", "start_at": "2026-12-22 10:00",
           "customer_name": "중복테스트", "customer_phone": "010-7777-5001"}
    upsert_reservation(db, ctx, rec)
    _, act = upsert_reservation(db, ctx, rec)
    assert act == "skipped"
    n = db.scalar(select(func.count(Reservation.id)).where(Reservation.external_id == "R-T3"))
    assert n == 1


def test_bad_formats_are_rejected(db):
    ctx = IngestContext(source="homepage")
    bad = [
        {"name": "형식오류", "phone": "123"},
        {"name": "형식오류", "email": "not-an-email"},
        {"name": "", "phone": "010-1111-2222"},
    ]
    for rec in bad:
        try:
            upsert_customer(db, ctx, rec)
        except ValidationError:
            continue
        raise AssertionError(f"검증 실패가 나야 합니다: {rec}")
    for rec in [{"external_id": "X1", "facility": "야외무대", "start_at": "2026-12-01 10:00"},
                {"external_id": "X2", "facility": "체임버홀", "start_at": "2026-12-01 10:00", "status": "??"},
                {"external_id": "X3", "facility": "체임버홀", "start_at": "2026-12-01 10:00",
                 "paid_amount": 100, "refund_amount": 200}]:
        try:
            upsert_reservation(db, ctx, rec)
        except ValidationError:
            continue
        raise AssertionError(f"검증 실패가 나야 합니다: {rec}")


def test_phone_normalization():
    assert normalize_phone("010-1234-5678") == normalize_phone("+82 10 1234 5678") == "01012345678"
    assert normalize_phone("12") is None
