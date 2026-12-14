from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import require, audit
from app.core.security import MANAGEMENT_PERMISSIONS
from app.models import AuditLog, Role, User
from app.services.task_workflow import effective_department

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/users")
def users(user: User = Depends(require("admin.users")), db: Session = Depends(get_db)):
    roles = {r.code: {"name": r.name, "permissions": [p for p in r.permissions if p not in MANAGEMENT_PERMISSIONS or r.code == "admin"]} for r in db.scalars(select(Role))}
    return {
        "users": [{"id": u.id, "email": u.email, "name": u.name, "role": u.role_code, "role_name": u.role.name,
                   "department": effective_department(u), "is_active": u.is_active, "mfa_enabled": u.mfa_enabled, "last_login_at": u.last_login_at}
                  for u in db.scalars(select(User).where(User.organization_id==user.organization_id).order_by(User.id))],
        "roles": roles,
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
