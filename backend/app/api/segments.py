from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import customer_brief
from app.core.db import get_db
from app.core.deps import require
from app.models import Customer, CustomerSegment, User
from app.services.segments import FIELD_DEFS, SegmentRuleError, rules_to_sql

router = APIRouter(prefix="/api/segments", tags=["segments"])


def _count(db, rules) -> int:
    return db.scalar(select(func.count(Customer.id)).where(rules_to_sql(rules))) or 0


def _consent_count(db, rules) -> int:
    return db.scalar(select(func.count(Customer.id)).where(rules_to_sql(rules), Customer.marketing_consent)) or 0


@router.get("/fields")
def fields(user: User = Depends(require("customers.view"))):
    return FIELD_DEFS


@router.get("")
def list_segments(user: User = Depends(require("customers.view")), db: Session = Depends(get_db)):
    out = []
    for s in db.scalars(select(CustomerSegment).order_by(CustomerSegment.kind.desc(), CustomerSegment.id)):
        try:
            cnt, consent = _count(db, s.rules), _consent_count(db, s.rules)
        except SegmentRuleError:
            cnt = consent = None
        out.append({"id": s.id, "name": s.name, "description": s.description, "kind": s.kind, "rules": s.rules,
                    "count": cnt, "consent_count": consent, "updated_at": s.updated_at})
    return out


class RulesIn(BaseModel):
    rules: dict


@router.post("/preview")
def preview(body: RulesIn, user: User = Depends(require("customers.view")), db: Session = Depends(get_db)):
    try:
        cond = rules_to_sql(body.rules)
    except SegmentRuleError as e:
        raise HTTPException(400, str(e))
    rows = db.scalars(select(Customer).where(cond).order_by(Customer.total_amount.desc()).limit(20)).all()
    return {"count": _count(db, body.rules), "consent_count": _consent_count(db, body.rules),
            "sample": [customer_brief(c, user) for c in rows]}


class SegmentIn(BaseModel):
    name: str
    description: str | None = None
    rules: dict


@router.post("")
def create_segment(body: SegmentIn, user: User = Depends(require("customers.edit")), db: Session = Depends(get_db)):
    try:
        rules_to_sql(body.rules)
    except SegmentRuleError as e:
        raise HTTPException(400, str(e))
    s = CustomerSegment(name=body.name, description=body.description, kind="dynamic", rules=body.rules,
                        created_by=user.id)
    db.add(s)
    db.commit()
    return {"id": s.id}


@router.delete("/{sid}")
def delete_segment(sid: int, user: User = Depends(require("customers.edit")), db: Session = Depends(get_db)):
    s = db.get(CustomerSegment, sid)
    if not s:
        raise HTTPException(404)
    if s.kind == "system":
        raise HTTPException(400, "기본 세그먼트는 삭제할 수 없습니다.")
    db.delete(s)
    db.commit()
    return {"ok": True}
