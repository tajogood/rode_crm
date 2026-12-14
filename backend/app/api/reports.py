from datetime import date, datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import require
from app.models import User
from app.services import reporting

router=APIRouter(prefix="/api/reports",tags=["reports"])

@router.get("/briefing")
def briefing(day: date | None=None, kind: str="daily", user:User=Depends(require("dashboard.view")),db:Session=Depends(get_db)):
    today=datetime.now(reporting.KST).date()
    day=day or today-timedelta(days=1)
    if day>today or kind not in ("daily","weekly","monthly"):
        raise HTTPException(400,"조회 날짜 및 보고서 유형을 확인하세요.")
    if kind=="weekly":
        start=day-timedelta(days=day.weekday())
        end=min(start+timedelta(days=7),today+timedelta(days=1))
    elif kind=="monthly":
        start=day.replace(day=1)
        end=min((start+timedelta(days=32)).replace(day=1),today+timedelta(days=1))
    else:
        start,end=day,day+timedelta(days=1)
    out=reporting.report(db,start,end,set(user.role.permissions or []),get_settings().demo_mode)
    out["kind"]=kind
    out["selected_day"]=day.isoformat()
    out["today"]=today.isoformat()
    return out
