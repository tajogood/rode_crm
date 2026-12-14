from datetime import date, datetime, timezone, timedelta
from app.services.list_window import bounds, pagination

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func, or_, select, and_
from sqlalchemy.orm import Session, selectinload

from app.api.common import customer_brief
from app.core.db import get_db
from app.core.deps import audit, has_perm, require
from app.core.security import mask_name
from app.models import Conversation, Customer, Message, Reservation, Task, User

router = APIRouter(prefix="/api/inbox", tags=["inbox"])

STATUSES = ["new", "checking", "in_progress", "waiting_customer", "follow_up", "done"]
# 원본 채널 발송 API 가 확보되지 않은 채널 → '원본 채널에서 답변' 링크 제공
REPLY_SUPPORT = {"homepage": False, "instagram_dm": False, "instagram_comment": False, "kakao": False,
                 "email": False, "phone": False, "visit": False}
ORIGIN_LINKS = {"instagram_dm": "https://www.instagram.com/direct/inbox/", "instagram_comment": "https://www.instagram.com/",
                "kakao": "https://center-pf.kakao.com/", "homepage": "https://www.rodeartscenter.com/main/"}


def conv_out(c: Conversation, user: User) -> dict:
    now = datetime.now(timezone.utc)
    name = c.customer.name if c.customer else (c.external_profile or "미확인 문의자")
    return {
        "id": c.id, "channel": c.channel, "status": c.status, "priority": c.priority, "category": c.category,
        "subject": c.subject, "customer_id": c.customer_id,
        "display_name": name if has_perm(user, "pii.view") or not c.customer else mask_name(name),
        "linked": c.customer_id is not None, "external_profile": c.external_profile,
        "assignee": {"id": c.assignee.id, "name": c.assignee.name} if c.assignee else None,
        "due_at": c.due_at, "overdue": c.status != "done" and c.due_at is not None and c.due_at < now,
        "last_message_at": c.last_message_at, "created_at": c.created_at, "source": c.source,
        "external_id": c.external_id, "reservation_id": c.reservation_id, "performance_id": c.performance_id,
    }


@router.get("")
def list_conversations(status: str | None = None, channel: str | None = None, assignee_id: int | None = None,
                       q: str | None = None, overdue: bool = False, mine: bool = False, page: int = 1, size: int = 40,
                       start: date | None = None, end: date | None = None, include_open: bool = True,
                       user: User = Depends(require("inbox.view")), db: Session = Depends(get_db)):
    pagination(page,size)
    s,e=bounds(start,end)
    recent=and_(Conversation.last_message_at>=s,Conversation.last_message_at<e)
    window=or_(recent,Conversation.status!='done') if include_open else recent
    stmt = select(Conversation).where(window)
    if status == "open":
        stmt = stmt.where(Conversation.status != "done")
    elif status:
        stmt = stmt.where(Conversation.status == status)
    if channel:
        stmt = stmt.where(Conversation.channel == channel)
    if assignee_id:
        stmt = stmt.where(Conversation.assignee_id == assignee_id)
    if mine:
        stmt = stmt.where(Conversation.assignee_id == user.id)
    if overdue:
        stmt = stmt.where(Conversation.status != "done", Conversation.due_at < datetime.now(timezone.utc))
    if q:
        stmt = stmt.outerjoin(Customer, Customer.id == Conversation.customer_id).where(
            or_(Conversation.subject.ilike(f"%{q}%"), Customer.name.ilike(f"%{q}%"),
                Conversation.external_profile.ilike(f"%{q}%")))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.options(selectinload(Conversation.customer),selectinload(Conversation.assignee)).order_by(Conversation.last_message_at.desc(),Conversation.id.desc()).offset((page - 1) * size).limit(size)).all()
    counts = dict(db.execute(select(Conversation.status, func.count()).where(window).group_by(Conversation.status)).all())
    ch_counts = dict(db.execute(select(Conversation.channel, func.count()).where(window,Conversation.status != "done")
                                .group_by(Conversation.channel)).all())
    return {"total": total, "items": [conv_out(c, user) for c in rows], "status_counts": counts,
            "open_by_channel": ch_counts, "start":s.date(), "end":(e.date()-timedelta(days=1)), "page":page,"size":size}


@router.get("/{cid}")
def get_conversation(cid: int, message_page:int=1, message_size:int=50, user: User = Depends(require("inbox.view")), db: Session = Depends(get_db)):
    c = db.get(Conversation, cid)
    if not c:
        raise HTTPException(404)
    pagination(message_page,message_size)
    msg_total=db.scalar(select(func.count(Message.id)).where(Message.conversation_id==cid))
    msgs = list(reversed(db.scalars(select(Message).where(Message.conversation_id == cid).order_by(Message.sent_at.desc(),Message.id.desc()).offset((message_page-1)*message_size).limit(message_size)).all()))
    customer = None
    if c.customer:
        recent = db.scalars(select(Reservation).where(Reservation.customer_id == c.customer_id)
                            .order_by(Reservation.start_at.desc()).limit(5)).all()
        other = db.scalars(select(Conversation).where(Conversation.customer_id == c.customer_id, Conversation.id != cid)
                           .order_by(Conversation.created_at.desc()).limit(5)).all()
        customer = {**customer_brief(c.customer, user),
                    "recent_reservations": [{"id": r.id, "facility": r.facility.name, "start_at": r.start_at,
                                             "status": r.status, "amount": int(r.amount)} for r in recent],
                    "other_conversations": [{"id": o.id, "subject": o.subject, "status": o.status,
                                             "created_at": o.created_at} for o in other]}
    tasks = db.scalars(select(Task).where(Task.conversation_id == cid).order_by(Task.id.desc()).limit(100)).all()
    return {
        **conv_out(c, user),
        "messages": [{"id": m.id, "direction": m.direction, "sender": m.sender, "body": m.body, "sent_at": m.sent_at}
                     for m in msgs],
        "message_total":msg_total,"message_page":message_page,"message_size":message_size,
        "customer": customer,
        "reply_supported": REPLY_SUPPORT.get(c.channel, False),
        "origin_link": c.source_url or ORIGIN_LINKS.get(c.channel),
        "tasks": [{"id": t.id, "title": t.title, "status": t.status, "due_at": t.due_at} for t in tasks],
    }


class ConvPatch(BaseModel):
    status: str | None = None
    priority: str | None = None
    assignee_id: int | None = None
    category: str | None = None
    customer_id: int | None = None
    due_at: datetime | None = None


@router.patch("/{cid}")
def update_conversation(cid: int, body: ConvPatch, request: Request, user: User = Depends(require("inbox.edit")),
                        db: Session = Depends(get_db)):
    c = db.get(Conversation, cid)
    if not c:
        raise HTTPException(404)
    data = body.model_dump(exclude_unset=True)
    if "status" in data and data["status"] not in STATUSES:
        raise HTTPException(400, "알 수 없는 상담 상태")
    for k, v in data.items():
        setattr(c, k, v)
    if data.get("status") == "done":
        c.closed_at = datetime.now(timezone.utc)
    if "customer_id" in data and data["customer_id"]:
        c.external_profile = None  # 확인된 고객과 연결 (담당자 확인 기반)
    audit(db, user, "update", "conversation", cid, data, request)
    db.commit()
    return conv_out(c, user)


class MessageIn(BaseModel):
    body: str
    kind: str = "note"  # note: 내부 메모 | reply_log: 원본 채널에서 보낸 답변 기록


@router.post("/{cid}/messages")
def add_message(cid: int, body: MessageIn, user: User = Depends(require("inbox.edit")), db: Session = Depends(get_db)):
    c = db.get(Conversation, cid)
    if not c:
        raise HTTPException(404)
    if not body.body.strip():
        raise HTTPException(400, "내용을 입력하세요.")
    now = datetime.now(timezone.utc)
    m = Message(conversation_id=cid, direction="note" if body.kind == "note" else "out",
                sender=user.name, body=body.body.strip(), sent_at=now)
    db.add(m)
    c.last_message_at = now
    if body.kind != "note" and c.status in ("new", "checking"):
        c.status = "waiting_customer"
    if not c.assignee_id:
        c.assignee_id = user.id
    db.commit()
    return {"id": m.id, "sent_via_api": False,
            "notice": None if body.kind == "note" else "원본 채널 발송 API 미연동: 원본 채널에서 답변 후 기록용으로 저장했습니다."}


class TaskFromConv(BaseModel):
    title: str
    due_at: datetime | None = None
    assignee_id: int | None = None


@router.post("/{cid}/tasks")
def create_task(cid: int, body: TaskFromConv, user: User = Depends(require("inbox.edit")), db: Session = Depends(get_db)):
    c = db.get(Conversation, cid)
    if not c:
        raise HTTPException(404)
    from app.services.task_workflow import validate
    data={"title":body.title,"category":"customer","due_at":body.due_at,"assignee_id":body.assignee_id}
    validate(db,user,data)
    t = Task(**data, conversation_id=cid,
             customer_id=c.customer_id)
    db.add(t)
    c.status = "follow_up"
    db.commit()
    return {"id": t.id}
