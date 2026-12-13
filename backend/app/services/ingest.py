"""외부 데이터(Connector 동기화, CSV/Excel 업로드) 공통 적재 로직.

- (source, account, resource, external_id) 고유키로 중복 등록을 막는다 (재시도·재업로드 안전).
- payload hash 가 같으면 skipped, 다르면 updated.
- 고객 식별은 외부 ID → 정규화 전화번호 → 이메일 순. 이름만으로는 연결하지 않는다.
"""
import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Conversation,
    Customer,
    CustomerExternalId,
    ExternalRecordMapping,
    Facility,
    Message,
    Payment,
    Refund,
    Reservation,
    ReservationStatusHistory,
    SocialAccount,
    SocialPost,
)
from app.services.normalize import format_phone, normalize_email, normalize_phone

KST = ZoneInfo("Asia/Seoul")

RESERVATION_STATUS = {"requested", "confirmed", "completed", "cancelled", "no_show"}
STATUS_ALIASES = {
    "신청": "requested", "대기": "requested", "확정": "confirmed", "예약확정": "confirmed", "이용완료": "completed",
    "완료": "completed", "취소": "cancelled", "예약취소": "cancelled", "노쇼": "no_show", "불참": "no_show",
}
CONV_CHANNELS = {"homepage", "instagram_dm", "instagram_comment", "kakao", "email", "phone", "visit"}


class ValidationError(ValueError):
    pass


@dataclass
class IngestContext:
    source: str
    account: str = "default"
    import_job_id: int | None = None
    now: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    touched_customers: set[int] = field(default_factory=set)


def payload_hash(rec: dict) -> str:
    return hashlib.sha256(json.dumps(rec, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()


def parse_dt(value) -> datetime | None:
    if value is None or value == "":
        return None
    dt = None
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, date):
        dt = datetime(value.year, value.month, value.day)
    else:
        raw = str(value).strip()
        try:
            dt = datetime.fromisoformat(raw)
        except ValueError:
            dt = None
    if dt is None:
        s = str(value).strip().replace(".", "-").replace("/", "-")
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
            try:
                dt = datetime.strptime(s.rstrip("-"), fmt)
                break
            except ValueError:
                continue
        else:
            try:
                dt = datetime.fromisoformat(s)
            except ValueError:
                raise ValidationError(f"날짜 형식 오류: {value}")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=KST)
    return dt.astimezone(timezone.utc)


def parse_money(value) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        d = Decimal(str(value).replace(",", "").replace("원", "").strip())
    except InvalidOperation:
        raise ValidationError(f"금액 형식 오류: {value}")
    if d < 0:
        raise ValidationError(f"금액은 음수일 수 없습니다: {value}")
    return d.quantize(Decimal("1"))


def _bool(value) -> bool:
    return str(value).strip().lower() in {"1", "true", "y", "yes", "동의", "o", "예"}


def _mapping(db: Session, ctx: IngestContext, resource: str, external_id: str) -> ExternalRecordMapping | None:
    return db.scalar(
        select(ExternalRecordMapping).where(
            ExternalRecordMapping.source == ctx.source, ExternalRecordMapping.account == ctx.account,
            ExternalRecordMapping.resource == resource, ExternalRecordMapping.external_id == external_id,
        )
    )


def _save_mapping(db, ctx, resource, external_id, entity_id, h):
    db.add(ExternalRecordMapping(source=ctx.source, account=ctx.account, resource=resource,
                                 external_id=external_id, entity_id=entity_id, payload_hash=h,
                                 import_job_id=ctx.import_job_id))
    # 세션이 autoflush=False 이므로 즉시 반영해야 같은 배치 안의 중복 레코드를 다시 INSERT 하지 않는다.
    db.flush()


def next_crm_no(db: Session) -> str:
    n = db.scalar(select(func.count(Customer.id))) or 0
    while True:
        n += 1
        no = f"C{n:06d}"
        if not db.scalar(select(Customer.id).where(Customer.crm_no == no)):
            return no


# ---------------------------------------------------------------- 고객
def resolve_customer(db: Session, ctx: IngestContext, external_id: str | None, phone: str | None,
                     email: str | None) -> tuple[Customer | None, str | None]:
    if external_id:
        ext = db.scalar(select(CustomerExternalId).where(
            CustomerExternalId.source == ctx.source, CustomerExternalId.account == ctx.account,
            CustomerExternalId.external_id == external_id))
        if ext:
            c = db.get(Customer, ext.customer_id)
            while c and c.status == "merged" and c.merged_into_id:
                c = db.get(Customer, c.merged_into_id)
            if c and c.status == "active":
                return c, "external_id"
    pn = normalize_phone(phone)
    if pn:
        found = db.scalars(select(Customer).where(Customer.phone_normalized == pn, Customer.status == "active")).all()
        if len(found) == 1:
            return found[0], "phone"
    em = normalize_email(email)
    if em:
        found = db.scalars(select(Customer).where(Customer.email_normalized == em, Customer.status == "active")).all()
        if len(found) == 1:
            return found[0], "email"
    return None, None


def upsert_customer(db: Session, ctx: IngestContext, rec: dict) -> tuple[int, str]:
    name = (rec.get("name") or "").strip()
    if not name:
        raise ValidationError("고객명은 필수입니다.")
    ext_id = str(rec.get("external_id") or "").strip() or None
    if rec.get("phone") and not normalize_phone(rec.get("phone")):
        raise ValidationError(f"전화번호 형식 오류: {rec.get('phone')}")
    if rec.get("email") and not normalize_email(rec.get("email")):
        raise ValidationError(f"이메일 형식 오류: {rec.get('email')}")
    if not (ext_id or rec.get("phone") or rec.get("email")):
        raise ValidationError("외부 ID·전화번호·이메일 중 하나는 있어야 고객을 식별할 수 있습니다.")
    ext_id = ext_id or f"auto:{normalize_phone(rec.get('phone')) or normalize_email(rec.get('email'))}"
    h = payload_hash(rec)

    m = _mapping(db, ctx, "customers", ext_id)
    if m:
        c = db.get(Customer, m.entity_id)
        if m.payload_hash == h:
            m.last_seen_at = ctx.now
            return c.id, "skipped"
        _apply_customer_fields(c, rec)
        m.payload_hash, m.last_seen_at = h, ctx.now
        ctx.touched_customers.add(c.id)
        return c.id, "updated"

    c, how = resolve_customer(db, ctx, ext_id, rec.get("phone"), rec.get("email"))
    action = "linked"
    if not c:
        c = Customer(crm_no=next_crm_no(db), name=name, source_system=ctx.source, types=[], interests=[],
                     import_job_id=ctx.import_job_id, created_at=parse_dt(rec.get("created_at")) or ctx.now,
                     first_channel=rec.get("first_channel") or ctx.source)
        db.add(c)
        action = "created"
    _apply_customer_fields(c, rec, only_empty=(action == "linked"))
    db.flush()
    if not db.scalar(select(CustomerExternalId.id).where(
            CustomerExternalId.source == ctx.source, CustomerExternalId.account == ctx.account,
            CustomerExternalId.external_id == ext_id)):
        db.add(CustomerExternalId(customer_id=c.id, source=ctx.source, account=ctx.account, external_id=ext_id))
    _save_mapping(db, ctx, "customers", ext_id, c.id, h)
    ctx.touched_customers.add(c.id)
    return c.id, action


def _apply_customer_fields(c: Customer, rec: dict, only_empty: bool = False) -> None:
    def setf(attr, val):
        if val in (None, ""):
            return
        if only_empty and getattr(c, attr):
            return
        setattr(c, attr, val)

    if not only_empty:
        setf("name", rec.get("name"))
    pn = normalize_phone(rec.get("phone"))
    if pn:
        setf("phone_normalized", pn)
        setf("phone", format_phone(pn))
    em = normalize_email(rec.get("email"))
    if em:
        setf("email_normalized", em)
        setf("email", em)
    for attr in ("kind", "organization_name", "instrument", "major", "region", "country", "job"):
        setf(attr, rec.get(attr))
    types = rec.get("types")
    if isinstance(types, str):
        types = [t.strip() for t in types.replace("/", ",").split(",") if t.strip()]
    if types:
        c.types = sorted(set(c.types or []) | set(types))
    if "marketing_consent" in rec and rec["marketing_consent"] not in (None, "") and not only_empty:
        c.marketing_consent = _bool(rec["marketing_consent"]) if not isinstance(rec["marketing_consent"], bool) \
            else rec["marketing_consent"]


# ---------------------------------------------------------------- 예약
def _facility(db: Session, rec: dict) -> Facility:
    key = (rec.get("facility_code") or rec.get("facility") or "").strip()
    if not key:
        raise ValidationError("시설 정보가 없습니다.")
    f = db.scalar(select(Facility).where((Facility.code == key) | (Facility.name == key)))
    if not f:
        raise ValidationError(f"등록되지 않은 시설: {key}")
    return f


def upsert_reservation(db: Session, ctx: IngestContext, rec: dict) -> tuple[int, str]:
    ext_id = str(rec.get("external_id") or "").strip()
    if not ext_id:
        raise ValidationError("예약번호(외부 ID)는 필수입니다.")
    status = str(rec.get("status") or "requested").strip()
    status = STATUS_ALIASES.get(status, status)
    if status not in RESERVATION_STATUS:
        raise ValidationError(f"알 수 없는 예약 상태: {rec.get('status')}")
    start, end = parse_dt(rec.get("start_at")), parse_dt(rec.get("end_at"))
    if not start:
        raise ValidationError("이용 시작일시는 필수입니다.")
    end = end or start + timedelta(hours=1)
    if end <= start:
        raise ValidationError("종료일시가 시작일시보다 빠릅니다.")
    amount = parse_money(rec.get("amount")) or Decimal(0)
    paid = parse_money(rec.get("paid_amount"))
    refund = parse_money(rec.get("refund_amount"))
    if paid is not None and refund is not None and refund > paid:
        raise ValidationError("환불액이 결제액보다 큽니다.")
    facility = _facility(db, rec)
    h = payload_hash(rec)

    m = _mapping(db, ctx, "reservations", ext_id)
    if m:
        r = db.get(Reservation, m.entity_id)
        if m.payload_hash == h:
            m.last_seen_at = ctx.now
            return r.id, "skipped"
        if r.status != status:
            db.add(ReservationStatusHistory(reservation_id=r.id, status=status, changed_at=ctx.now))
            if status == "cancelled":
                r.cancelled_at = ctx.now
        r.status, r.start_at, r.end_at, r.amount, r.facility_id = status, start, end, amount, facility.id
        r.source_updated_at, r.collected_at = parse_dt(rec.get("updated_at")) or ctx.now, ctx.now
        _sync_payments(db, ctx, r, ext_id, paid, refund)
        m.payload_hash, m.last_seen_at = h, ctx.now
        if r.customer_id:
            ctx.touched_customers.add(r.customer_id)
        return r.id, "updated"

    cust, _ = resolve_customer(db, ctx, rec.get("customer_external_id"), rec.get("customer_phone"),
                               rec.get("customer_email"))
    if not cust and rec.get("customer_name") and (rec.get("customer_phone") or rec.get("customer_email")):
        cid, _ = upsert_customer(db, ctx, {
            "external_id": rec.get("customer_external_id"), "name": rec.get("customer_name"),
            "phone": rec.get("customer_phone"), "email": rec.get("customer_email"),
            "first_channel": rec.get("channel") or ctx.source,
        })
        cust = db.get(Customer, cid)
    r = Reservation(
        source=ctx.source, source_account=ctx.account, external_id=ext_id, customer_id=cust.id if cust else None,
        facility_id=facility.id, reservation_type=rec.get("reservation_type") or _type_for(facility),
        status=status, channel=rec.get("channel") or ctx.source, requested_at=parse_dt(rec.get("requested_at")) or ctx.now,
        start_at=start, end_at=end, amount=amount, request_note=rec.get("note"), source_url=rec.get("source_url"),
        collected_at=ctx.now, source_updated_at=parse_dt(rec.get("updated_at")) or ctx.now,
        import_job_id=ctx.import_job_id, cancelled_at=ctx.now if status == "cancelled" else None,
    )
    db.add(r)
    db.flush()
    db.add(ReservationStatusHistory(reservation_id=r.id, status=status, changed_at=r.requested_at))
    _sync_payments(db, ctx, r, ext_id, paid, refund)
    _save_mapping(db, ctx, "reservations", ext_id, r.id, h)
    if r.customer_id:
        ctx.touched_customers.add(r.customer_id)
    return r.id, "created"


def _type_for(f: Facility) -> str:
    return {"hall": "rental", "practice": "practice", "room": "rental", "stay": "stay", "studio": "recording"}.get(
        f.category, "rental")


def _sync_payments(db, ctx, r: Reservation, ext_id: str, paid, refund):
    if paid is None:
        return
    pay = db.scalar(select(Payment).where(Payment.source == ctx.source, Payment.source_account == ctx.account,
                                          Payment.external_id == f"{ext_id}-P"))
    if not pay:
        pay = Payment(source=ctx.source, source_account=ctx.account, external_id=f"{ext_id}-P", reservation_id=r.id,
                      customer_id=r.customer_id, amount=paid, paid_at=r.requested_at, method="unknown",
                      collected_at=ctx.now, import_job_id=ctx.import_job_id)
        db.add(pay)
        db.flush()
    else:
        pay.amount = paid
    if refund:
        existing = db.scalar(select(func.coalesce(func.sum(Refund.amount), 0)).where(Refund.payment_id == pay.id))
        if Decimal(existing) != refund:
            db.query(Refund).filter(Refund.payment_id == pay.id).delete()
            db.add(Refund(payment_id=pay.id, amount=refund, refunded_at=ctx.now, reason="원본 시스템 환불",
                          source=ctx.source, source_account=ctx.account, external_id=f"{ext_id}-RF",
                          collected_at=ctx.now, import_job_id=ctx.import_job_id))


# ---------------------------------------------------------------- 상담
def upsert_conversation(db: Session, ctx: IngestContext, rec: dict) -> tuple[int, str]:
    ext_id = str(rec.get("external_id") or "").strip()
    if not ext_id:
        raise ValidationError("상담 외부 ID는 필수입니다.")
    channel = rec.get("channel") or "homepage"
    if channel not in CONV_CHANNELS:
        raise ValidationError(f"지원하지 않는 상담 채널: {channel}")
    subject = (rec.get("subject") or "").strip()
    if not subject:
        raise ValidationError("상담 제목(또는 첫 메시지)은 필수입니다.")
    h = payload_hash(rec)
    m = _mapping(db, ctx, "conversations", ext_id)
    created = parse_dt(rec.get("created_at")) or ctx.now
    msgs = rec.get("messages") or [{"direction": "in", "sender": rec.get("sender") or "고객",
                                    "body": rec.get("body") or subject, "sent_at": created}]
    if m:
        conv = db.get(Conversation, m.entity_id)
        if m.payload_hash == h:
            return conv.id, "skipped"
        existing = db.scalar(select(func.count(Message.id)).where(Message.conversation_id == conv.id)) or 0
        for msg in msgs[existing:]:
            sent = parse_dt(msg.get("sent_at")) or ctx.now
            db.add(Message(conversation_id=conv.id, direction=msg.get("direction", "in"),
                           sender=msg.get("sender", "고객"), body=msg["body"], sent_at=sent))
            conv.last_message_at = max(conv.last_message_at, sent)
        m.payload_hash = h
        return conv.id, "updated"

    cust = None
    # SNS 닉네임만으로는 고객과 연결하지 않는다: 전화번호/이메일/확인된 외부 ID 가 있을 때만 연결
    if rec.get("customer_phone") or rec.get("customer_email") or rec.get("customer_external_id"):
        cust, _ = resolve_customer(db, ctx, rec.get("customer_external_id"), rec.get("customer_phone"),
                                   rec.get("customer_email"))
    conv = Conversation(
        source=ctx.source, source_account=ctx.account, external_id=ext_id, channel=channel,
        status=rec.get("status") or "new", priority=rec.get("priority") or "normal",
        category=rec.get("category") or "일반 문의", subject=subject, customer_id=cust.id if cust else None,
        external_profile=None if cust else (rec.get("external_profile") or rec.get("sender")),
        created_at=created, last_message_at=created, due_at=created + timedelta(days=1),
        source_url=rec.get("source_url"), collected_at=ctx.now, import_job_id=ctx.import_job_id,
    )
    db.add(conv)
    db.flush()
    last = created
    for msg in msgs:
        sent = parse_dt(msg.get("sent_at")) or created
        last = max(last, sent)
        db.add(Message(conversation_id=conv.id, direction=msg.get("direction", "in"),
                       sender=msg.get("sender", "고객"), body=msg["body"], sent_at=sent))
    conv.last_message_at = last
    _save_mapping(db, ctx, "conversations", ext_id, conv.id, h)
    return conv.id, "created"


# ---------------------------------------------------------------- SNS 콘텐츠
def upsert_social_post(db: Session, ctx: IngestContext, rec: dict) -> tuple[int, str]:
    ext_id = str(rec.get("external_id") or rec.get("url") or "").strip()
    if not ext_id:
        raise ValidationError("게시물 ID 또는 URL은 필수입니다.")
    platform = rec.get("platform") or "instagram"
    account = db.scalar(select(SocialAccount).where(SocialAccount.platform == platform))
    if not account:
        raise ValidationError(f"등록되지 않은 SNS 계정: {platform}")
    posted = parse_dt(rec.get("posted_at"))
    if not posted:
        raise ValidationError("게시일은 필수입니다.")

    def num(k):
        v = rec.get(k)
        if v in (None, ""):
            return None
        try:
            return int(float(str(v).replace(",", "")))
        except ValueError:
            raise ValidationError(f"{k} 숫자 형식 오류: {v}")

    h = payload_hash(rec)
    m = _mapping(db, ctx, "social_posts", ext_id)
    fields = dict(views=num("views"), reach=num("reach"), likes=num("likes"), comments=num("comments"),
                  saves=num("saves"), shares=num("shares"))
    if m:
        p = db.get(SocialPost, m.entity_id)
        if m.payload_hash == h:
            return p.id, "skipped"
        for k, v in fields.items():
            if v is not None:
                setattr(p, k, v)
        p.collected_at = ctx.now
        m.payload_hash = h
        return p.id, "updated"
    p = SocialPost(source=ctx.source, source_account=ctx.account, external_id=ext_id, account_id=account.id,
                   post_type=rec.get("post_type") or "post", title=rec.get("title") or "(제목 없음)",
                   posted_at=posted, source_url=rec.get("url"), collected_at=ctx.now, content_tags=[],
                   thumbnail_theme=rec.get("thumbnail_theme") or "navy", import_job_id=ctx.import_job_id, **fields)
    db.add(p)
    db.flush()
    _save_mapping(db, ctx, "social_posts", ext_id, p.id, h)
    return p.id, "created"


HANDLERS = {
    "customers": upsert_customer,
    "reservations": upsert_reservation,
    "conversations": upsert_conversation,
    "social_posts": upsert_social_post,
}
