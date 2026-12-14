from app.services.list_window import bounds, pagination
"""공연관리 · SNS 통합관리 · 캠페인 · 업무."""
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode, urlparse, urlunparse, parse_qsl

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.orm import Session

from app.api.common import KST, num, period_window
from app.core.db import get_db
from app.core.deps import audit, require
from app.models import (
    Campaign,
    Conversation,
    Customer,
    CustomerSegment,
    Performance,
    SocialAccount,
    SocialDailyMetric,
    SocialPost,
    Task,
    TrackingLink,
    User,
)
from app.services.segments import rules_to_sql

router = APIRouter(prefix="/api", tags=["marketing"])


# ---------------------------------------------------------------- 공연
def perf_out(p: Performance) -> dict:
    return {"id": p.id, "title": p.title, "starts_at": p.starts_at, "type": p.perf_type, "genre": p.genre,
            "venue": p.facility.name if p.facility else None, "artists": p.artists, "organizer": p.organizer,
            "rental_customer_id": p.rental_customer_id, "detail_url": p.detail_url, "ticket_url": p.ticket_url,
            "poster_theme": p.poster_theme, "tickets_sold": p.tickets_sold, "seats": p.seats, "source": p.source,
            "external_id": p.external_id}


@router.get("/performances")
def list_performances(when: str = "upcoming", type: str | None = None, q: str | None = None, page: int = 1,
                      size: int = 24, user: User = Depends(require("performances.view")), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    stmt = select(Performance)
    if when == "upcoming":
        stmt = stmt.where(Performance.starts_at >= now).order_by(Performance.starts_at)
    else:
        stmt = stmt.where(Performance.starts_at < now).order_by(Performance.starts_at.desc())
    if type:
        stmt = stmt.where(Performance.perf_type == type)
    if q:
        stmt = stmt.where(or_(Performance.title.ilike(f"%{q}%"), Performance.organizer.ilike(f"%{q}%")))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.offset((page - 1) * size).limit(size)).all()
    ids = [p.id for p in rows]
    posts = dict(db.execute(select(SocialPost.performance_id, func.count()).where(SocialPost.performance_id.in_(ids))
                            .group_by(SocialPost.performance_id)).all()) if ids else {}
    inqs = dict(db.execute(select(Conversation.performance_id, func.count()).where(Conversation.performance_id.in_(ids))
                           .group_by(Conversation.performance_id)).all()) if ids else {}
    return {"total": total, "items": [{**perf_out(p), "sns_posts": posts.get(p.id, 0), "inquiries": inqs.get(p.id, 0)}
                                      for p in rows]}


@router.get("/performances/{pid}")
def get_performance(pid: int, user: User = Depends(require("performances.view")), db: Session = Depends(get_db)):
    p = db.get(Performance, pid)
    if not p:
        raise HTTPException(404)
    posts = db.scalars(select(SocialPost).where(SocialPost.performance_id == pid).order_by(SocialPost.posted_at)).all()
    camps = db.scalars(select(Campaign).where(Campaign.performance_id == pid)).all()
    convs = db.scalars(select(Conversation).where(Conversation.performance_id == pid)
                       .order_by(Conversation.created_at.desc()).limit(30)).all()
    rental = db.get(Customer, p.rental_customer_id) if p.rental_customer_id else None
    return {
        **perf_out(p),
        "rental_customer": {"id": rental.id, "name": rental.name, "crm_no": rental.crm_no} if rental else None,
        "sns_posts": [post_out(x) for x in posts],
        "campaigns": [camp_out(c) for c in camps],
        "inquiries": [{"id": c.id, "subject": c.subject, "channel": c.channel, "status": c.status,
                       "created_at": c.created_at} for c in convs],
        "ticket_stats": {"available": p.tickets_sold is not None, "sold": p.tickets_sold, "seats": p.seats,
                         "note": None if p.tickets_sold is not None else "티켓 판매 데이터 미연동 (대관공연은 주최사 보유)"},
    }


# ---------------------------------------------------------------- SNS
def engagement_rate(p: SocialPost) -> float | None:
    if p.reach:
        return round(((p.likes or 0) + (p.comments or 0) + (p.saves or 0) + (p.shares or 0)) / p.reach * 100, 2)
    return None


def post_out(p: SocialPost) -> dict:
    return {"id": p.id, "platform": p.account.platform, "type": p.post_type, "title": p.title, "posted_at": p.posted_at,
            "url": p.source_url, "theme": p.thumbnail_theme, "views": p.views, "reach": p.reach, "likes": p.likes,
            "comments": p.comments, "saves": p.saves, "shares": p.shares, "engagement_rate": engagement_rate(p),
            "performance_id": p.performance_id, "tags": p.content_tags, "source": p.source}


@router.get("/social/overview")
def social_overview(period: str = "30d", user: User = Depends(require("social.view")), db: Session = Depends(get_db)):
    start, end, prev_start, days = period_window(period)
    accounts = []
    for a in db.scalars(select(SocialAccount).order_by(SocialAccount.id)):
        latest = db.scalar(select(SocialDailyMetric).where(SocialDailyMetric.account_id == a.id)
                           .order_by(SocialDailyMetric.date.desc()).limit(1))
        before = db.scalar(select(SocialDailyMetric).where(SocialDailyMetric.account_id == a.id,
                                                           SocialDailyMetric.date <= start.astimezone(KST).date())
                           .order_by(SocialDailyMetric.date.desc()).limit(1))
        cnt = db.scalar(select(func.count(SocialPost.id)).where(SocialPost.account_id == a.id, SocialPost.posted_at >= start))
        views = db.scalar(select(func.sum(SocialPost.views)).where(SocialPost.account_id == a.id, SocialPost.posted_at >= start))
        reach = db.scalar(select(func.sum(SocialPost.reach)).where(SocialPost.account_id == a.id, SocialPost.posted_at >= start))
        connected = a.platform != "youtube"
        accounts.append({
            "id": a.id, "platform": a.platform, "name": a.display_name, "handle": a.handle, "url": a.url,
            "connected": connected, "status": "미연동" if not connected else (
                "파일 업로드" if a.platform == "naver_blog" else ("인증 필요" if a.platform == "kakao_channel" else "데모")),
            "followers": latest.followers if latest else None,
            "follower_label": {"instagram": "팔로워", "naver_blog": "이웃", "kakao_channel": "채널 친구", "youtube": "구독자"}[a.platform],
            "growth": (latest.followers - before.followers) if latest and before else None,
            "growth_rate": round((latest.followers - before.followers) / before.followers * 100, 2) if latest and before and before.followers else None,
            "posts": cnt, "views": views, "reach": reach,
        })
    trend = [dict(r) for r in db.execute(text("""
        SELECT a.platform, to_char(date_trunc('week', m.date), 'YYYY-MM-DD') wk, MAX(m.followers) followers,
               SUM(m.reach) reach, SUM(m.views) views
        FROM social_daily_metrics m JOIN social_accounts a ON a.id=m.account_id
        WHERE m.date >= (now() AT TIME ZONE 'Asia/Seoul')::date - 180 GROUP BY 1, 2 ORDER BY 2"""), {}).mappings()]
    heat = [dict(r) for r in db.execute(text("""
        SELECT EXTRACT(ISODOW FROM posted_at AT TIME ZONE 'Asia/Seoul')::int dow,
               EXTRACT(HOUR FROM posted_at AT TIME ZONE 'Asia/Seoul')::int AS hour, COUNT(*) posts,
               ROUND(AVG((COALESCE(likes,0)+COALESCE(comments,0)+COALESCE(saves,0)+COALESCE(shares,0))::numeric
                         / NULLIF(reach,0) * 100), 2) er
        FROM social_posts p JOIN social_accounts a ON a.id=p.account_id WHERE a.platform='instagram'
        GROUP BY 1, 2"""), {}).mappings()]
    by_type = [dict(r) for r in db.execute(text("""
        SELECT post_type, COUNT(*) posts, ROUND(AVG(views)) avg_views, ROUND(AVG(reach)) avg_reach,
          ROUND(AVG((COALESCE(likes,0)+COALESCE(comments,0)+COALESCE(saves,0)+COALESCE(shares,0))::numeric
                    / NULLIF(reach,0) * 100), 2) er
        FROM social_posts p JOIN social_accounts a ON a.id=p.account_id WHERE a.platform='instagram' GROUP BY 1"""), {}).mappings()]
    by_tag = [dict(r) for r in db.execute(text("""
        SELECT t.tag, COUNT(*) posts, ROUND(AVG(p.reach)) avg_reach FROM social_posts p
        CROSS JOIN LATERAL unnest(p.content_tags) t(tag) JOIN social_accounts a ON a.id=p.account_id
        WHERE a.platform='instagram' GROUP BY 1 ORDER BY 3 DESC"""), {}).mappings()]
    return {"accounts": accounts, "trend": trend, "heatmap": [{**h, "er": num(h["er"])} for h in heat],
            "by_type": [{k: num(v) for k, v in b.items()} for b in by_type],
            "by_tag": [{k: num(v) for k, v in b.items()} for b in by_tag],
            "notice": "플랫폼별 지표 정의가 달라 채널 간 조회수·도달·참여율을 합산하지 않습니다. 참여율은 CRM 계산 지표입니다."}


@router.get("/social/posts")
def social_posts(platform: str | None = None, type: str | None = None, sort: str = "posted_at", q: str | None = None,
                 page: int = 1, size: int = 30, user: User = Depends(require("social.view")), db: Session = Depends(get_db)):
    stmt = select(SocialPost).join(SocialAccount)
    if platform:
        stmt = stmt.where(SocialAccount.platform == platform)
    if type:
        stmt = stmt.where(SocialPost.post_type == type)
    if q:
        stmt = stmt.where(SocialPost.title.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    col = {"views": SocialPost.views, "reach": SocialPost.reach, "likes": SocialPost.likes}.get(sort, SocialPost.posted_at)
    rows = db.scalars(stmt.order_by(col.desc().nulls_last()).offset((page - 1) * size).limit(size)).all()
    return {"total": total, "items": [post_out(p) for p in rows]}


class PostLink(BaseModel):
    performance_id: int | None = None
    campaign_id: int | None = None
    tags: list[str] | None = None


@router.patch("/social/posts/{pid}")
def link_post(pid: int, body: PostLink, user: User = Depends(require("campaigns.edit")), db: Session = Depends(get_db)):
    p = db.get(SocialPost, pid)
    if not p:
        raise HTTPException(404)
    data = body.model_dump(exclude_unset=True)
    if "tags" in data:
        p.content_tags = data.pop("tags") or []
    for k, v in data.items():
        setattr(p, k, v)
    db.commit()
    return post_out(p)


# ---------------------------------------------------------------- 캠페인
def camp_out(c: Campaign) -> dict:
    return {"id": c.id, "name": c.name, "objective": c.objective, "channel": c.channel, "status": c.status,
            "segment_id": c.segment_id, "performance_id": c.performance_id, "scheduled_at": c.scheduled_at,
            "audience_count": c.audience_count, "sent_count": c.sent_count, "click_count": c.click_count,
            "inquiry_count": c.inquiry_count, "reservation_count": None,
            "attributed_revenue": None, "utm_campaign": c.utm_campaign, "message": c.message,
            "ctr": round(c.click_count / c.sent_count * 100, 1) if c.sent_count else None,
            "conversion": None}


@router.get("/campaigns")
def list_campaigns(start:date|None=None,end:date|None=None,page:int=1,size:int=40,user: User = Depends(require("campaigns.view")), db: Session = Depends(get_db)):
    pagination(page,size)
    s,e=bounds(start,end,90)
    stmt=select(Campaign).where(or_(and_(Campaign.created_at>=s,Campaign.created_at<e),Campaign.status.not_in(["done","sent"])))
    total=db.scalar(select(func.count()).select_from(stmt.subquery()))
    return {"total":total,"items":[camp_out(c) for c in db.scalars(stmt.order_by(Campaign.created_at.desc(),Campaign.id.desc()).offset((page-1)*size).limit(size))]}


class CampaignIn(BaseModel):
    name: str
    objective: str
    channel: str
    segment_id: int | None = None
    performance_id: int | None = None
    message: str | None = None
    scheduled_at: datetime | None = None


@router.post("/campaigns")
def create_campaign(body: CampaignIn, user: User = Depends(require("campaigns.edit")), db: Session = Depends(get_db)):
    audience = 0
    if body.segment_id:
        seg = db.get(CustomerSegment, body.segment_id)
        # 발송 대상은 마케팅 수신 동의 고객만 집계
        audience = db.scalar(select(func.count(Customer.id)).where(rules_to_sql(seg.rules), Customer.marketing_consent)) or 0
    c = Campaign(**body.model_dump(), status="draft", audience_count=audience,
                 utm_campaign=f"rode_{datetime.now(KST):%y%m%d}_{body.channel}")
    db.add(c)
    db.commit()
    return camp_out(c)


@router.post("/campaigns/{cid}/request-approval")
def request_approval(cid: int, user: User = Depends(require("campaigns.edit")), db: Session = Depends(get_db)):
    c = db.get(Campaign, cid)
    if not c:
        raise HTTPException(404)
    c.status = "pending_approval"
    db.commit()
    return camp_out(c)


@router.post("/campaigns/{cid}/approve")
def approve(cid: int, request: Request, user: User = Depends(require("campaigns.approve")), db: Session = Depends(get_db)):
    c = db.get(Campaign, cid)
    if not c or c.status != "pending_approval":
        raise HTTPException(400, "승인 대기 상태가 아닙니다.")
    c.status = "approved"
    c.approved_by = user.id
    audit(db, user, "approve", "campaign", cid, None, request)
    db.commit()
    return {**camp_out(c), "notice": "실제 발송은 채널 API 연동 후 활성화됩니다 (현재 발송되지 않음)."}


class UTMIn(BaseModel):
    target_url: str
    source: str
    medium: str = "social"
    campaign: str
    content: str | None = None
    campaign_id: int | None = None


@router.post("/utm")
def build_utm(body: UTMIn, user: User = Depends(require("campaigns.view")), db: Session = Depends(get_db)):
    u = urlparse(body.target_url)
    if u.scheme not in ("http", "https"):
        raise HTTPException(400, "http(s) URL 을 입력하세요.")
    q = dict(parse_qsl(u.query))
    q.update({"utm_source": body.source, "utm_medium": body.medium, "utm_campaign": body.campaign})
    if body.content:
        q["utm_content"] = body.content
    full = urlunparse(u._replace(query=urlencode(q)))
    db.add(TrackingLink(campaign_id=body.campaign_id, target_url=body.target_url, utm_source=body.source,
                        utm_medium=body.medium, utm_campaign=body.campaign, utm_content=body.content, full_url=full))
    db.commit()
    return {"url": full, "notice": "예약 완료와 연결 가능한 식별자가 없으면 예약 버튼 클릭을 예약 전환으로 집계하지 않습니다."}


# ---------------------------------------------------------------- 업무

from app.services import task_workflow as tw
from app.core.deps import has_perm

def task_out(t: Task) -> dict:
    return {"id":t.id,"title":t.title,"description":t.description,"category":t.category,
            "department":t.department or (tw.effective_department(t.assignee) if t.assignee else None),
            "status":t.status,"priority":t.priority,"due_at":t.due_at,"start_at":t.start_at,
            "assignee":{"id":t.assignee.id,"name":t.assignee.name} if t.assignee else None,
            "customer":{"id":t.customer.id,"name":t.customer.name} if t.customer else None,
            "conversation_id":t.conversation_id,"performance_id":t.performance_id,
            "completed_at":t.completed_at,"created_at":t.created_at,
            "overdue":t.status!="done" and t.due_at is not None and t.due_at<datetime.now(timezone.utc)}

@router.get("/tasks/directory")
def task_directory(user:User=Depends(require("tasks.view")),db:Session=Depends(get_db)):
    return tw.directory(db,user)

@router.get("/tasks/suggest")
def task_suggest(category:str,department:str|None=None,user:User=Depends(require("tasks.view")),db:Session=Depends(get_db)):
    if category not in tw.CATEGORIES: raise HTTPException(400,"업무 분류 오류")
    return tw.suggest(db,user,category,department)

@router.get("/tasks")
def list_tasks(status:str|None=None,mine:bool=False,user:User=Depends(require("tasks.view")),db:Session=Depends(get_db)):
    stmt=select(Task).where(or_(Task.assignee_id.is_(None),Task.assignee_id.in_(select(User.id).where(User.organization_id==user.organization_id))))
    if status: stmt=stmt.where(Task.status==status)
    if mine: stmt=stmt.where(Task.assignee_id==user.id)
    return [task_out(t) for t in db.scalars(stmt.order_by(Task.due_at.nulls_last(),Task.id))]

class TaskIn(BaseModel):
    title:str
    description:str|None=None
    category:str="other"
    department:str|None=None
    priority:str="normal"
    status:str="todo"
    start_at:datetime|None=None
    due_at:datetime|None=None
    assignee_id:int|None=None
    customer_id:int|None=None
    performance_id:int|None=None

@router.post("/tasks")
def create_task(body:TaskIn,user:User=Depends(require("tasks.view")),db:Session=Depends(get_db)):
    data=body.model_dump()
    tw.validate(db,user,data)
    t=Task(**data)
    if t.status=="done": t.completed_at=datetime.now(timezone.utc)
    db.add(t)
    db.flush()
    audit(db,user,"create","task",t.id)
    db.commit()
    return task_out(t)

class TaskPatch(BaseModel):
    status:str|None=None
    priority:str|None=None
    due_at:datetime|None=None
    start_at:datetime|None=None
    assignee_id:int|None=None
    title:str|None=None
    category:str|None=None
    department:str|None=None
    description:str|None=None

@router.patch("/tasks/{tid}")
def update_task(tid:int,body:TaskPatch,user:User=Depends(require("tasks.view")),db:Session=Depends(get_db)):
    t=db.get(Task,tid)
    if not t or (t.assignee and t.assignee.organization_id!=user.organization_id): raise HTTPException(404)
    data=body.model_dump(exclude_unset=True)
    tw.validate(db,user,data,t)
    for k,v in data.items(): setattr(t,k,v)
    if "status" in data:
        t.completed_at=(t.completed_at or datetime.now(timezone.utc)) if t.status=="done" else None
    audit(db,user,"update","task",tid)
    db.commit()
    return task_out(t)
