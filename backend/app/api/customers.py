import io
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from pydantic import BaseModel
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session

from app.api.common import KST, PERIODS, customer_brief, num
from app.core.db import get_db
from app.core.deps import audit, has_perm, require
from app.core.security import mask_email, mask_phone
from app.models import (
    Conversation,
    Customer,
    CustomerActivity,
    CustomerConsent,
    CustomerExternalId,
    CustomerMergeHistory,
    CustomerNote,
    CustomerSegment,
    CustomerTag,
    Facility,
    Payment,
    Refund,
    Reservation,
    Tag,
    Task,
    User,
)
from app.services.dedup import find_duplicate_candidates, merge_customers, revoke_consent, undo_merge
from app.services.ingest import next_crm_no
from app.services.normalize import format_phone, normalize_email, normalize_phone
from app.services.segments import rules_to_sql

router = APIRouter(prefix="/api/customers", tags=["customers"])

SORTS = {"name": Customer.name, "created_at": Customer.created_at, "last_visit_at": Customer.last_visit_at,
         "total_amount": Customer.total_amount, "reservation_count": Customer.reservation_count, "crm_no": Customer.crm_no}


def _query(q, type_, grade, channel, tag, kind, consent, created_within, segment_id, db):
    stmt = select(Customer).where(Customer.status == "active")
    if q:
        like = f"%{q.strip()}%"
        digits = normalize_phone(q) or "".join(ch for ch in q if ch.isdigit())
        conds = [Customer.name.ilike(like), Customer.crm_no.ilike(like), Customer.email.ilike(like),
                 Customer.organization_name.ilike(like)]
        if len(digits) >= 4:
            conds.append(Customer.phone_normalized.like(f"%{digits}%"))
        stmt = stmt.where(or_(*conds))
    if type_:
        stmt = stmt.where(Customer.types.any(type_))
    if grade:
        stmt = stmt.where(Customer.grade.in_(grade.split(",")))
    if channel:
        stmt = stmt.where(Customer.first_channel == channel)
    if kind:
        stmt = stmt.where(Customer.kind == kind)
    if consent is not None:
        stmt = stmt.where(Customer.marketing_consent.is_(consent))
    if tag:
        stmt = stmt.where(Customer.id.in_(select(CustomerTag.customer_id).join(Tag, Tag.id == CustomerTag.tag_id)
                                          .where(Tag.name == tag)))
    if created_within:
        stmt = stmt.where(Customer.created_at >= datetime.now(timezone.utc) - timedelta(days=PERIODS.get(created_within, 30)))
    if segment_id:
        seg = db.get(CustomerSegment, segment_id)
        if seg:
            stmt = stmt.where(rules_to_sql(seg.rules))
    return stmt


@router.get("")
def list_customers(q: str | None = None, type: str | None = None, grade: str | None = None,
                   channel: str | None = None, tag: str | None = None, kind: str | None = None,
                   consent: bool | None = None, created_within: str | None = None, segment_id: int | None = None,
                   sort: str = "last_visit_at", order: str = "desc", page: int = 1, size: int = Query(20, le=200),
                   user: User = Depends(require("customers.view")), db: Session = Depends(get_db)):
    stmt = _query(q, type, grade, channel, tag, kind, consent, created_within, segment_id, db)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    col = SORTS.get(sort, Customer.last_visit_at)
    stmt = stmt.order_by((desc(col).nulls_last() if order == "desc" else asc(col).nulls_last()), Customer.id)
    rows = db.scalars(stmt.offset((page - 1) * size).limit(size)).all()
    return {"total": total, "page": page, "size": size, "items": [customer_brief(c, user) for c in rows]}


@router.get("/export")
def export_customers(request: Request, q: str | None = None, type: str | None = None, grade: str | None = None,
                     channel: str | None = None, tag: str | None = None, segment_id: int | None = None,
                     user: User = Depends(require("customers.export")), db: Session = Depends(get_db)):
    stmt = _query(q, type, grade, channel, tag, None, None, None, segment_id, db).order_by(Customer.id).limit(20000)
    rows = db.scalars(stmt).all()
    wb = Workbook()
    ws = wb.active
    ws.title = "고객"
    ws.append(["고객번호", "고객명", "개인/단체", "고객유형", "연락처", "이메일", "등급", "악기", "소속", "최초 유입",
               "누적 이용금액", "이용 횟수", "최근 이용일", "마케팅 수신 동의"])
    can_pii = has_perm(user, "pii.view")
    for c in rows:
        ws.append([c.crm_no, c.name, "단체" if c.kind == "group" else "개인", ", ".join(c.types or []),
                   c.phone if can_pii else mask_phone(c.phone), c.email if can_pii else mask_email(c.email),
                   c.grade, c.instrument, c.organization_name, c.first_channel, int(c.total_amount or 0),
                   c.reservation_count, c.last_visit_at.astimezone(KST).strftime("%Y-%m-%d") if c.last_visit_at else "",
                   "Y" if c.marketing_consent else "N"])
    audit(db, user, "export", "customers", None, {"count": len(rows), "filters": dict(request.query_params)}, request)
    db.commit()
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f"rode_customers_{datetime.now(KST):%Y%m%d_%H%M}.xlsx"
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.get("/duplicates")
def duplicates(user: User = Depends(require("customers.merge")), db: Session = Depends(get_db)):
    cands = find_duplicate_candidates(db)
    out = []
    for c in cands:
        a, b = (db.get(Customer, i) for i in c["customer_ids"])
        out.append({**c, "customers": [
            {**customer_brief(x, user), "external_ids": [{"source": e.source, "external_id": e.external_id}
                                                         for e in x.external_ids]} for x in (a, b)]})
    return out


class MergeIn(BaseModel):
    primary_id: int
    secondary_id: int
    reason: str = ""
    mode: str = "manual"


@router.post("/merge")
def merge(body: MergeIn, request: Request, user: User = Depends(require("customers.merge")),
          db: Session = Depends(get_db)):
    try:
        hist = merge_customers(db, body.primary_id, body.secondary_id, body.mode, user.id, body.reason)
    except ValueError as e:
        raise HTTPException(400, str(e))
    audit(db, user, "merge", "customer", body.primary_id, {"merged": body.secondary_id}, request)
    db.commit()
    return {"history_id": hist.id}


@router.get("/merge-history")
def merge_history(user: User = Depends(require("customers.merge")), db: Session = Depends(get_db)):
    rows = db.scalars(select(CustomerMergeHistory).order_by(CustomerMergeHistory.merged_at.desc()).limit(100)).all()
    out = []
    for h in rows:
        p, s = db.get(Customer, h.primary_customer_id), db.get(Customer, h.merged_customer_id)
        out.append({"id": h.id, "mode": h.mode, "reason": h.reason, "merged_at": h.merged_at, "undone_at": h.undone_at,
                    "primary": {"id": p.id, "crm_no": p.crm_no, "name": p.name},
                    "merged": {"id": s.id, "crm_no": s.crm_no, "name": s.name}})
    return out


@router.post("/merge/{hid}/undo")
def merge_undo(hid: int, request: Request, user: User = Depends(require("customers.merge")),
               db: Session = Depends(get_db)):
    try:
        undo_merge(db, hid)
    except ValueError as e:
        raise HTTPException(400, str(e))
    audit(db, user, "merge_undo", "customer_merge", hid, None, request)
    db.commit()
    return {"ok": True}


class CustomerIn(BaseModel):
    name: str
    kind: str = "individual"
    types: list[str] = []
    phone: str | None = None
    email: str | None = None
    organization_name: str | None = None
    instrument: str | None = None
    major: str | None = None
    region: str | None = None
    first_channel: str | None = None
    marketing_consent: bool = False
    owner_user_id: int | None = None
    interests: list[str] | None = None


@router.post("")
def create_customer(body: CustomerIn, request: Request, user: User = Depends(require("customers.edit")),
                    db: Session = Depends(get_db)):
    pn, em = normalize_phone(body.phone), normalize_email(body.email)
    if body.phone and not pn:
        raise HTTPException(400, "전화번호 형식을 확인하세요.")
    if body.email and not em:
        raise HTTPException(400, "이메일 형식을 확인하세요.")
    existing = db.scalar(select(Customer).where(Customer.status == "active",
                                                or_(Customer.phone_normalized == pn if pn else False,
                                                    Customer.email_normalized == em if em else False)))
    if existing:
        raise HTTPException(409, f"동일한 연락처/이메일의 고객이 이미 있습니다: {existing.crm_no} {existing.name}")
    c = Customer(crm_no=next_crm_no(db), name=body.name.strip(), kind=body.kind, types=body.types, phone=format_phone(pn),
                 phone_normalized=pn, email=em, email_normalized=em, organization_name=body.organization_name,
                 instrument=body.instrument, major=body.major, region=body.region,
                 first_channel=body.first_channel or "staff", marketing_consent=body.marketing_consent,
                 owner_user_id=body.owner_user_id, interests=body.interests or [], source_system="crm")
    db.add(c)
    db.flush()
    audit(db, user, "create", "customer", c.id, None, request)
    db.commit()
    return customer_brief(c, user)


def reservation_timeline_group(status, start_at, end_at, now):
    """Only actual completed status is history of completed use."""
    if status == "completed":
        return "completed"
    if status in ("cancelled", "no_show"):
        return "cancelled"
    if status in ("requested", "confirmed") and start_at > now:
        return "upcoming"
    if status == "confirmed" and start_at <= now < end_at:
        return "ongoing"
    return "review"


def _timeline(db, cid, user) -> list[dict]:
    items = []
    now = datetime.now(timezone.utc)
    for r in db.scalars(select(Reservation).where(Reservation.customer_id == cid).order_by(Reservation.start_at.desc()).limit(200)):
        items.append({"at": r.cancelled_at if r.status == "cancelled" and r.cancelled_at else r.start_at,
                      "activity_id": f"reservation:{r.id}", "kind": "reservation",
                      "scheduled_at": r.start_at, "end_at": r.end_at,
                      "reservation_group": reservation_timeline_group(r.status, r.start_at, r.end_at, now),
                      "title": f"{r.facility.name} {'이용 완료' if r.status == 'completed' else '예약'}",
                      "detail": f"{STATUS_KO.get(r.status, r.status)} · {int(r.amount):,}원 · {CHANNEL_KO.get(r.channel, r.channel)}",
                      "status": r.status, "source": r.source, "source_id": r.external_id, "collected_at": r.collected_at,
                      "link": f"/reservations?focus={r.id}"})
    for p in db.scalars(select(Payment).where(Payment.customer_id == cid).order_by(Payment.paid_at.desc()).limit(200)):
        items.append({"at": p.paid_at, "activity_id": f"payment:{p.id}", "kind": "payment", "title": f"결제 {int(p.amount):,}원", "detail": p.method,
                      "source": p.source, "source_id": p.external_id, "collected_at": p.collected_at})
    for rf in db.execute(select(Refund, Payment).join(Payment, Payment.id == Refund.payment_id)
                         .where(Payment.customer_id == cid)).all():
        items.append({"at": rf[0].refunded_at, "activity_id": f"refund:{rf[0].id}", "kind": "refund", "title": f"환불 {int(rf[0].amount):,}원",
                      "detail": rf[0].reason, "source": rf[0].source, "source_id": rf[0].external_id,
                      "collected_at": rf[0].collected_at})
    for cv in db.scalars(select(Conversation).where(Conversation.customer_id == cid).order_by(Conversation.created_at.desc()).limit(100)):
        items.append({"at": cv.created_at, "activity_id": f"conversation:{cv.id}", "kind": "conversation", "title": f"[{CONV_CH_KO.get(cv.channel, cv.channel)}] {cv.subject}",
                      "detail": CONV_STATUS_KO.get(cv.status, cv.status), "source": cv.source, "source_id": cv.external_id,
                      "collected_at": cv.collected_at, "link": f"/inbox?id={cv.id}"})
    for n in db.scalars(select(CustomerNote).where(CustomerNote.customer_id == cid)):
        items.append({"at": n.created_at, "activity_id": f"note:{n.id}", "kind": "note", "title": "직원 메모", "detail": n.body, "source": "crm",
                      "author": n.author.name if n.author else None})
    for a in db.scalars(select(CustomerActivity).where(CustomerActivity.customer_id == cid)):
        items.append({"at": a.occurred_at, "activity_id": f"activity:{a.id}", "kind": a.kind, "title": a.title, "detail": a.detail, "source": a.source_system})
    items.sort(key=lambda x: x["at"], reverse=True)
    return items


STATUS_KO = {"requested": "신청", "confirmed": "확정", "completed": "이용완료", "cancelled": "취소", "no_show": "노쇼"}
CHANNEL_KO = {"homepage": "홈페이지", "naver": "네이버 예약", "phone": "전화", "visit": "방문", "email": "이메일"}
CONV_CH_KO = {"homepage": "홈페이지", "instagram_dm": "인스타 DM", "instagram_comment": "인스타 댓글", "kakao": "카카오톡",
              "email": "이메일", "phone": "전화", "visit": "방문"}
CONV_STATUS_KO = {"new": "신규 접수", "checking": "확인 중", "in_progress": "상담 진행", "waiting_customer": "고객 응답 대기",
                  "follow_up": "후속 조치", "done": "완료"}


@router.get("/{cid}")
def customer_360(cid: int, request: Request, user: User = Depends(require("customers.view")),
                 db: Session = Depends(get_db)):
    c = db.get(Customer, cid)
    if not c or c.status == "deleted":
        raise HTTPException(404, "고객을 찾을 수 없습니다.")
    if c.status == "merged":
        return {"redirect_to": c.merged_into_id}
    by_cat = db.execute(select(Facility.category, func.count(Reservation.id), func.max(Reservation.start_at))
                        .join(Facility, Facility.id == Reservation.facility_id)
                        .where(Reservation.customer_id == cid, Reservation.status.in_(["confirmed", "completed"]))
                        .group_by(Facility.category)).all()
    paid = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.customer_id == cid))
    refunded = db.scalar(select(func.coalesce(func.sum(Refund.amount), 0)).join(Payment, Payment.id == Refund.payment_id)
                         .where(Payment.customer_id == cid))
    booked = db.scalar(select(func.coalesce(func.sum(Reservation.amount), 0)).where(
        Reservation.customer_id == cid, Reservation.status != "cancelled"))
    cancelled = db.scalar(select(func.count(Reservation.id)).where(Reservation.customer_id == cid,
                                                                    Reservation.status == "cancelled"))
    cats = {row[0]: {"count": row[1], "last": row[2]} for row in by_cat}
    recs = []  # 추천은 별도 AI 데이터 준비 API에서 수행
    owner = db.get(User, c.owner_user_id) if c.owner_user_id else None
    consents = db.scalars(select(CustomerConsent).where(CustomerConsent.customer_id == cid)).all()
    tasks = db.scalars(select(Task).where(Task.customer_id == cid).order_by(Task.due_at)).all()
    merges = db.scalars(select(CustomerMergeHistory).where(CustomerMergeHistory.primary_customer_id == cid)).all()
    audit(db, user, "view", "customer", cid, None, request)  # 고객정보 조회 감사 로그
    db.commit()
    return {
        "customer": {**customer_brief(c, user), "country": c.country, "major": c.major, "job": c.job,
                     "interests": c.interests, "owner": {"id": owner.id, "name": owner.name} if owner else None},
        "external_ids": [{"source": e.source, "account": e.account, "external_id": e.external_id, "verified": e.verified,
                          "linked_at": e.linked_at} for e in c.external_ids],
        "consents": [{"channel": x.channel, "granted": x.granted, "granted_at": x.granted_at, "revoked_at": x.revoked_at,
                      "source": x.source} for x in consents],
        "stats": {
            "net_paid": num(paid - refunded), "paid": num(paid), "refunded": num(refunded), "booked_amount": num(booked),
            "visit_count": c.reservation_count, "cancelled_count": cancelled,
            "avg_amount": round(float(paid - refunded) / c.reservation_count) if c.reservation_count else None,
            "last_visit_at": c.last_visit_at, "first_visit_at": c.first_visit_at,
            "by_category": {k: {"count": v["count"], "last": v["last"]} for k, v in cats.items()},
        },
        "recommendations": recs,
        "timeline": _timeline(db, cid, user),
        "tasks": [{"id": t.id, "title": t.title, "status": t.status, "due_at": t.due_at, "priority": t.priority} for t in tasks],
        "merge_history": [{"id": m.id, "merged_customer_id": m.merged_customer_id, "mode": m.mode, "merged_at": m.merged_at,
                           "undone_at": m.undone_at} for m in merges],
    }


class CustomerPatch(BaseModel):
    name: str | None = None
    types: list[str] | None = None
    grade: str | None = None
    instrument: str | None = None
    organization_name: str | None = None
    region: str | None = None
    owner_user_id: int | None = None
    interests: list[str] | None = None


@router.patch("/{cid}")
def update_customer(cid: int, body: CustomerPatch, request: Request, user: User = Depends(require("customers.edit")),
                    db: Session = Depends(get_db)):
    c = db.get(Customer, cid)
    if not c:
        raise HTTPException(404)
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(c, k, v)
    audit(db, user, "update", "customer", cid, {"fields": list(changes)}, request)
    db.commit()
    return customer_brief(c, user)


class NoteIn(BaseModel):
    body: str


@router.post("/{cid}/notes")
def add_note(cid: int, body: NoteIn, user: User = Depends(require("customers.edit")), db: Session = Depends(get_db)):
    if not body.body.strip():
        raise HTTPException(400, "메모 내용을 입력하세요.")
    n = CustomerNote(customer_id=cid, user_id=user.id, body=body.body.strip())
    db.add(n)
    db.commit()
    return {"id": n.id}


class TagsIn(BaseModel):
    tag_ids: list[int]


@router.put("/{cid}/tags")
def set_tags(cid: int, body: TagsIn, user: User = Depends(require("customers.edit")), db: Session = Depends(get_db)):
    db.query(CustomerTag).filter_by(customer_id=cid).delete()
    for t in set(body.tag_ids):
        db.add(CustomerTag(customer_id=cid, tag_id=t))
    db.commit()
    return {"ok": True}


class ConsentIn(BaseModel):
    channel: str | None = None


@router.post("/{cid}/consent/revoke")
def consent_revoke(cid: int, body: ConsentIn, request: Request, user: User = Depends(require("customers.edit")),
                   db: Session = Depends(get_db)):
    c = db.get(Customer, cid)
    if not c:
        raise HTTPException(404)
    revoke_consent(db, c, body.channel)
    audit(db, user, "consent_revoke", "customer", cid, {"channel": body.channel}, request)
    db.commit()
    return {"marketing_consent": c.marketing_consent}


@router.delete("/{cid}")
def delete_personal_data(cid: int, request: Request, user: User = Depends(require("customers.delete")),
                         db: Session = Depends(get_db)):
    """개인정보 삭제: 식별정보를 파기하고 통계용 거래 이력만 비식별 상태로 유지한다."""
    c = db.get(Customer, cid)
    if not c:
        raise HTTPException(404)
    c.name = "(삭제된 고객)"
    c.phone = c.phone_normalized = c.email = c.email_normalized = None
    c.organization_name = c.major = c.job = c.region = None
    c.marketing_consent = False
    c.status = "deleted"
    c.deleted_at = datetime.now(timezone.utc)
    db.query(CustomerExternalId).filter_by(customer_id=cid).delete()
    db.query(CustomerNote).filter_by(customer_id=cid).delete()
    db.query(CustomerConsent).filter_by(customer_id=cid).delete()
    audit(db, user, "delete_personal_data", "customer", cid, None, request)
    db.commit()
    return {"ok": True}
