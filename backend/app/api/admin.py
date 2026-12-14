from fastapi import APIRouter, Depends, HTTPException
from datetime import date,datetime,timedelta
from pydantic import BaseModel, Field
from sqlalchemy import select,func,or_
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import require, audit
from app.core.security import MANAGEMENT_PERMISSIONS, ALL_PERMISSIONS, hash_password
from app.services.list_window import bounds,pagination
from app.services.reporting import KST
from app.models import AuditLog, Role, User
from app.services.task_workflow import effective_department

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/users")
def users(user: User = Depends(require("admin.users")), db: Session = Depends(get_db)):
    roles = {r.code: {"name": r.name, "permissions": list(ALL_PERMISSIONS) if r.code=="admin" else [p for p in r.permissions if p not in MANAGEMENT_PERMISSIONS and p not in ("admin.users","admin.audit")]} for r in db.scalars(select(Role))}
    return {
        "users": [{"id": u.id, "email": u.email, "name": u.name, "role": u.role_code, "role_name": u.role.name,
                   "department": effective_department(u), "is_active": u.is_active, "mfa_enabled": u.mfa_enabled, "last_login_at": u.last_login_at}
                  for u in db.scalars(select(User).where(User.organization_id==user.organization_id).order_by(User.id))],
        "roles": roles, "all_permissions": ALL_PERMISSIONS, "locked_permissions": sorted(MANAGEMENT_PERMISSIONS|{"admin.users","admin.audit"}),
    }


@router.get("/audit-logs")
def audit_logs(action: str | None = None, page: int = 1, size: int = 50, user: User = Depends(require("admin.audit")),
               db: Session = Depends(get_db)):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    rows = db.scalars(stmt.order_by(AuditLog.created_at.desc()).offset((page - 1) * size).limit(size)).all()
    return [{"id": a.id, "user": a.user.name if a.user else None, "action": a.action, "entity": a.entity,
             "entity_id": a.entity_id, "detail": a.detail, "ip": a.ip, "created_at": a.created_at} for a in rows]

class DepartmentIn(BaseModel):
    department: str

@router.patch("/users/{uid}/department")
def set_department(uid:int,body:DepartmentIn,user:User=Depends(require("admin.users")),db:Session=Depends(get_db)):
    target=db.get(User,uid)
    if not target or target.organization_id!=user.organization_id: raise HTTPException(404)
    department=body.department.strip()
    if len(department)>80: raise HTTPException(400,"부서명은 80자 이하")
    target.department=department
    audit(db,user,"update","user",uid,{"department":department})
    db.commit()
    return {"department":department}

class UserCreate(BaseModel):
    name:str=Field(min_length=1,max_length=60)
    email:str=Field(min_length=3,max_length=160)
    password:str=Field(min_length=12,max_length=72)
    role:str
    department:str=Field(default="",max_length=80)

class UserUpdate(BaseModel):
    name:str|None=Field(default=None,min_length=1,max_length=60)
    role:str|None=None
    department:str|None=Field(default=None,max_length=80)
    is_active:bool|None=None
    password:str|None=Field(default=None,min_length=12,max_length=72)

def password_check(p):
    if len(p.encode("utf-8"))>72 or not p.strip():
        raise HTTPException(400,"비밀번호는 12자 이상, UTF-8 72바이트 이하로 입력하세요.")

def top_admin(user):
    if user.role_code!="admin":raise HTTPException(403,"최상위 관리자만 가능합니다.")

@router.post("/users")
def add_user(body:UserCreate,user:User=Depends(require("admin.users")),db:Session=Depends(get_db)):
    import re
    from sqlalchemy.exc import IntegrityError
    top_admin(user)
    email=body.email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email) or not body.name.strip():raise HTTPException(400,"이름과 이메일을 확인하세요.")
    if not db.get(Role,body.role):raise HTTPException(400,"존재하지 않는 역할입니다.")
    password_check(body.password)
    target=User(organization_id=user.organization_id,name=body.name.strip(),email=email,password_hash=hash_password(body.password),role_code=body.role,department=body.department.strip(),is_active=True,mfa_enabled=False)
    try:
        db.add(target);db.flush()
        audit(db,user,"user_create","user",target.id,{"role":body.role})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,"이미 사용 중인 이메일입니다.")
    return {"id":target.id}

@router.patch("/users/{uid}")
def edit_user(uid:int,body:UserUpdate,user:User=Depends(require("admin.users")),db:Session=Depends(get_db)):
    top_admin(user)
    target=db.get(User,uid)
    if not target or target.organization_id!=user.organization_id:raise HTTPException(404,"사용자가 없습니다.")
    if uid==user.id and (body.is_active is False or body.role is not None and body.role!="admin"):
        raise HTTPException(400,"자신의 관리자 권한을 제거하거나 비활성화할 수 없습니다.")
    if body.role is not None:
        if not db.get(Role,body.role):raise HTTPException(400,"존재하지 않는 역할입니다.")
        target.role_code=body.role
    if body.name is not None:
        if not body.name.strip():raise HTTPException(400,"이름을 입력하세요.")
        target.name=body.name.strip()
    if body.department is not None:target.department=body.department.strip()
    if body.is_active is not None:target.is_active=body.is_active
    if body.password is not None:
        password_check(body.password);target.password_hash=hash_password(body.password)
    audit(db,user,"user_update","user",uid,{"role":target.role_code,"active":target.is_active,"password_reset":body.password is not None})
    db.commit()
    return {"ok":True}

class RolePermissions(BaseModel):
    permissions:list[str]=Field(max_length=50)

@router.patch("/roles/{code}")
def edit_role(code:str,body:RolePermissions,user:User=Depends(require("admin.users")),db:Session=Depends(get_db)):
    top_admin(user)
    role=db.get(Role,code)
    if not role:raise HTTPException(404,"역할이 없습니다.")
    locked=MANAGEMENT_PERMISSIONS|{"admin.users","admin.audit"}
    if code=="admin" or set(body.permissions)&locked or set(body.permissions)-set(ALL_PERMISSIONS):
        raise HTTPException(400,"최상위 관리자 전용 권한은 변경할 수 없습니다.")
    role.permissions=sorted(set(body.permissions))
    audit(db,user,"role_update","role",code,{"permissions":role.permissions})
    db.commit()
    return {"ok":True}

@router.get("/login-logs")
def login_logs(start:date|None=None,end:date|None=None,page:int=1,size:int=40,action:str|None=None,uid:int|None=None,user:User=Depends(require("admin.audit")),db:Session=Depends(get_db)):
    top_admin(user)
    pagination(page,size)
    s,e=bounds(start,end,30)
    stmt=select(AuditLog).where(AuditLog.action.in_(["login","login_failed","logout"]),AuditLog.created_at>=s,AuditLog.created_at<e,
        or_(AuditLog.user_id.is_(None),AuditLog.user_id.in_(select(User.id).where(User.organization_id==user.organization_id))))
    if action:stmt=stmt.where(AuditLog.action==action)
    if uid:stmt=stmt.where(AuditLog.user_id==uid)
    total=db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows=db.scalars(stmt.order_by(AuditLog.created_at.desc(),AuditLog.id.desc()).offset((page-1)*size).limit(size)).all()
    return {"total":total,"items":[{"id":a.id,"user":a.user.name if a.user else None,"email":a.user.email if a.user else (a.detail or {}).get("email"),"action":a.action,"ip":a.ip,"created_at":a.created_at,"user_agent":(a.detail or {}).get("user_agent")} for a in rows]}
