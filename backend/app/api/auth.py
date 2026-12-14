from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import audit, get_current_user, effective_permissions
from app.core.security import create_access_token, verify_password
from app.models import Facility, LookupValue, Notification, Tag, User

router = APIRouter(prefix="/api", tags=["auth"])


class LoginIn(BaseModel):
    email: str
    password: str


def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role_code, "role_name": u.role.name,
            "permissions": effective_permissions(u), "mfa_enabled": u.mfa_enabled}


@router.post("/auth/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if not u or not u.is_active or not verify_password(body.password, u.password_hash):
        audit(db, None, "login_failed", "user", None, {"email": body.email[:3] + "***","user_agent":request.headers.get("user-agent","")[:250]}, request)
        db.commit()
        raise HTTPException(401, "이메일 또는 비밀번호가 올바르지 않습니다.")
    u.last_login_at = datetime.now(timezone.utc)
    audit(db, u, "login", "user", u.id, {"user_agent":request.headers.get("user-agent","")[:250]}, request)
    db.commit()
    return {"access_token": create_access_token(u.id, u.role_code), "token_type": "bearer", "user": user_out(u),
            "mfa_notice": "관리자 MFA 는 운영 전환 시 TOTP 로 활성화됩니다 (데모에서는 생략)." if u.mfa_enabled else None}


@router.get("/auth/me")
def me(user: User = Depends(get_current_user)):
    return user_out(user)


@router.get("/meta")
def meta(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_settings()
    lookups: dict[str, list] = {}
    for lv in db.scalars(select(LookupValue).where(LookupValue.is_active).order_by(LookupValue.sort_order)):
        lookups.setdefault(lv.group, []).append({"code": lv.code, "label": lv.label})
    return {
        "demo_mode": s.demo_mode, "environment": s.environment,
        "facilities": [{"id": f.id, "code": f.code, "name": f.name, "category": f.category,
                        "open_hour": f.open_hour, "close_hour": f.close_hour}
                       for f in db.scalars(select(Facility).order_by(Facility.sort_order))],
        "lookups": lookups,
        "users": [{"id": u.id, "name": u.name, "role": u.role_code} for u in db.scalars(select(User).where(User.is_active))],
        "tags": [{"id": t.id, "name": t.name, "color": t.color} for t in db.scalars(select(Tag).order_by(Tag.id))],
    }


@router.get("/notifications")
def notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where((Notification.user_id.is_(None)) | (Notification.user_id == user.id))
                      .order_by(Notification.created_at.desc()).limit(30)).all()
    return [{"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "link": n.link, "created_at": n.created_at,
             "read": n.read_at is not None} for n in rows]


@router.post("/notifications/{nid}/read")
def read_notification(nid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, nid)
    if n:
        n.read_at = datetime.now(timezone.utc)
        db.commit()
    return {"ok": True}

@router.post("/auth/logout")
def logout(request:Request,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    audit(db,user,"logout","user",user.id,{"user_agent":request.headers.get("user-agent","")[:250]},request)
    db.commit()
    return {"ok":True}
