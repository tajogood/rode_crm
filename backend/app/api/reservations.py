"""예약 및 시설 현황 — 기존 예약 시스템 데이터의 조회·분석 전용 (예약 엔진 아님)."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.common import KST, num
from app.core.db import get_db
from app.core.deps import has_perm, require
from app.core.security import mask_name
from app.models import Conversation, Customer, Facility, Payment, Refund, Reservation, ReservationStatusHistory, User

router = APIRouter(prefix="/api/reservations", tags=["reservations"])


def _range(start: date | None, end: date | None) -> tuple[datetime, datetime]:
    today = datetime.now(KST).date()
    s = start or today.replace(day=1)
    e = end or (s + timedelta(days=31)).replace(day=1)
    return (datetime(s.year, s.month, s.day, tzinfo=KST), datetime(e.year, e.month, e.day, tzinfo=KST))


def res_out(r: Reservation, user: User) -> dict:
    name = r.customer.name if r.customer else None
    return {"id": r.id, "external_id": r.external_id, "source": r.source, "facility_id": r.facility_id,
            "facility": r.facility.name, "category": r.facility.category, "type": r.reservation_type,
            "status": r.status, "channel": r.channel, "start_at": r.start_at, "end_at": r.end_at,
            "requested_at": r.requested_at, "amount": num(r.amount), "customer_id": r.customer_id,
            "customer_name": name if has_perm(user, "pii.view") else mask_name(name),
            "note": r.request_note, "collected_at": r.collected_at, "source_url": r.source_url}


@router.get("")
def list_reservations(start: date | None = None, end: date | None = None, facility_id: int | None = None,
                      status: str | None = None, channel: str | None = None, category: str | None = None,
                      page: int = 1, size: int = 50, user: User = Depends(require("reservations.view")),
                      db: Session = Depends(get_db)):
    s, e = _range(start, end)
    stmt = select(Reservation).join(Facility).where(Reservation.start_at >= s, Reservation.start_at < e)
    if facility_id:
        stmt = stmt.where(Reservation.facility_id == facility_id)
    if category:
        stmt = stmt.where(Facility.category == category)
    if status:
        stmt = stmt.where(Reservation.status.in_(status.split(",")))
    if channel:
        stmt = stmt.where(Reservation.channel == channel)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Reservation.start_at).offset((page - 1) * size).limit(size)).all()
    return {"total": total, "items": [res_out(r, user) for r in rows]}


@router.get("/calendar")
def calendar(start: date | None = None, end: date | None = None, facility_id: int | None = None,
             category: str | None = None, user: User = Depends(require("reservations.view")),
             db: Session = Depends(get_db)):
    s, e = _range(start, end)
    stmt = select(Reservation).join(Facility).where(Reservation.start_at >= s, Reservation.start_at < e,
                                                    Reservation.status != "cancelled")
    if facility_id:
        stmt = stmt.where(Reservation.facility_id == facility_id)
    if category:
        stmt = stmt.where(Facility.category == category)
    rows = db.scalars(stmt.order_by(Reservation.start_at).limit(3000)).all()
    return [res_out(r, user) for r in rows]


@router.get("/stats")
def stats(start: date | None = None, end: date | None = None, user: User = Depends(require("reservations.view")),
          db: Session = Depends(get_db)):
    s, e = _range(start, end)
    days = max((e - s).days, 1)
    p = {"s": s, "e": e, "days": days}
    status = dict(db.execute(text("SELECT status, COUNT(*) FROM reservations WHERE start_at >= :s AND start_at < :e GROUP BY 1"), p).all())
    channel = [dict(r) for r in db.execute(text("""SELECT channel, COUNT(*) cnt FROM reservations
               WHERE start_at >= :s AND start_at < :e AND status <> 'cancelled' GROUP BY 1 ORDER BY 2 DESC"""), p).mappings()]
    util = [dict(r) for r in db.execute(text("""
        SELECT f.id, f.name, f.category,
          COALESCE(SUM(EXTRACT(EPOCH FROM (r.end_at - r.start_at))/3600) FILTER (WHERE r.id IS NOT NULL), 0) booked,
          (f.close_hour - f.open_hour) * :days - COALESCE((SELECT SUM(EXTRACT(EPOCH FROM (fc.end_at - fc.start_at))/3600)
             FROM facility_closures fc WHERE fc.facility_id=f.id AND fc.start_at >= :s AND fc.start_at < :e), 0) available,
          COUNT(r.id) cnt
        FROM facilities f LEFT JOIN reservations r ON r.facility_id=f.id AND r.status IN ('confirmed','completed')
          AND r.start_at >= :s AND r.start_at < :e
        WHERE f.is_active GROUP BY f.id ORDER BY f.sort_order"""), p).mappings()]
    for u in util:
        if u["category"] == "stay":
            u["rate"] = round(float(u["cnt"]) / days * 100, 1)  # 객실 1실 기준 박 점유율
            u["note"] = "숙박: 일 단위 점유율"
        else:
            u["rate"] = round(float(u["booked"]) / float(u["available"]) * 100, 1) if u["available"] else None
        u["booked"] = round(float(u["booked"]))
        u["available"] = round(float(u["available"]))
    heat = [dict(r) for r in db.execute(text("""
        SELECT EXTRACT(ISODOW FROM start_at AT TIME ZONE 'Asia/Seoul')::int dow,
               EXTRACT(HOUR FROM start_at AT TIME ZONE 'Asia/Seoul')::int AS hour, COUNT(*) cnt
        FROM reservations r JOIN facilities f ON f.id=r.facility_id
        WHERE f.category <> 'stay' AND r.status IN ('confirmed','completed') AND r.start_at >= :e - interval '180 days'
          AND r.start_at < :e GROUP BY 1, 2"""), p).mappings()]
    rental = [dict(r) for r in db.execute(text("""
        SELECT r.status, COUNT(*) cnt FROM reservations r WHERE r.reservation_type='rental'
          AND r.start_at >= :s AND r.start_at < :e + interval '90 days' GROUP BY 1"""), p).mappings()]
    daily = [dict(r) for r in db.execute(text("""
        SELECT (start_at AT TIME ZONE 'Asia/Seoul')::date d, COUNT(*) cnt FROM reservations
        WHERE start_at >= :s AND start_at < :e AND status <> 'cancelled' GROUP BY 1 ORDER BY 1"""), p).mappings()]
    total = sum(status.values())
    return {"range": {"start": s, "end": e}, "status": status, "total": total,
            "cancel_rate": round(status.get("cancelled", 0) / total * 100, 1) if total else None,
            "channel": channel, "utilization": util, "heatmap": heat, "rental_pipeline": rental,
            "daily": [{"date": str(d["d"]), "count": d["cnt"]} for d in daily]}


@router.get("/{rid}")
def get_reservation(rid: int, user: User = Depends(require("reservations.view")), db: Session = Depends(get_db)):
    r = db.get(Reservation, rid)
    if not r:
        raise HTTPException(404)
    hist = db.scalars(select(ReservationStatusHistory).where(ReservationStatusHistory.reservation_id == rid)
                      .order_by(ReservationStatusHistory.changed_at)).all()
    pays = db.scalars(select(Payment).where(Payment.reservation_id == rid)).all()
    refunds = db.scalars(select(Refund).where(Refund.payment_id.in_([p.id for p in pays]))).all() if pays else []
    convs = db.scalars(select(Conversation).where(Conversation.customer_id == r.customer_id)
                       .order_by(Conversation.created_at.desc()).limit(5)).all() if r.customer_id else []
    return {**res_out(r, user),
            "history": [{"status": h.status, "changed_at": h.changed_at} for h in hist],
            "payments": [{"amount": num(p.amount), "paid_at": p.paid_at, "method": p.method, "external_id": p.external_id}
                         for p in pays],
            "refunds": [{"amount": num(x.amount), "refunded_at": x.refunded_at, "reason": x.reason} for x in refunds],
            "related_conversations": [{"id": c.id, "subject": c.subject, "status": c.status} for c in convs],
            "origin_notice": "예약 등록·변경은 기존 예약 시스템에서 처리합니다. CRM 은 조회 전용입니다."}
