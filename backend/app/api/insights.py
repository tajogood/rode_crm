"""Alpha insights: data preparation and filtered capacity analytics."""
import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import audit, has_perm, require
from app.models import Customer, User
from app.services import customer_context, facility_insights

router = APIRouter(prefix="/api", tags=["alpha-insights"])
KST = ZoneInfo("Asia/Seoul")

def context_for(cid, user, db):
    if not has_perm(user, "ai.use"):
        raise HTTPException(403, "AI 분석 권한이 없습니다.")
    customer = db.get(Customer, cid)
    if not customer or customer.status != "active":
        raise HTTPException(404, "활성 고객을 찾을 수 없습니다.")
    return customer_context.prepare(db, customer, get_settings().demo_mode)

@router.get("/customers/{cid}/recommendation-context")
def recommendation_context(cid: int, user: User = Depends(require("customers.view")), db: Session = Depends(get_db)):
    context = context_for(cid, user, db)
    audit(db, user, "prepare_ai_context", "customer", cid)
    db.commit()
    settings = get_settings()
    provider, model, _ = customer_context.provider_config(settings)
    return {"context": context, "prompt": customer_context.build_prompt(context),
            "ai_available": customer_context.enabled(settings), "provider": provider, "model": model}

@router.post("/customers/{cid}/recommendation")
def recommendation(cid: int, user: User = Depends(require("customers.view")), db: Session = Depends(get_db)):
    settings = get_settings()
    if not has_perm(user, "ai.use"):
        raise HTTPException(403, "AI 분석 권한이 없습니다.")
    if not customer_context.enabled(settings):
        raise HTTPException(409, "AI API 미설정 또는 운영 데이터 전송 미승인")
    context = context_for(cid, user, db)
    try:
        answer = customer_context.recommend(settings, context)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            raise HTTPException(429, "AI API 호출 한도 초과. 할당량 및 결제 설정을 확인하세요.")
        raise HTTPException(502, "AI 추천 호출 실패. API 키, 모델 및 권한을 확인하세요.")
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        raise HTTPException(502, "AI 추천 호출 실패. 모델·API 설정 및 연결을 확인하세요.")
    provider, model, _ = customer_context.provider_config(settings)
    audit(db, user, "ai_recommendation", "customer", cid, {"provider": provider, "model": model})
    db.commit()
    return {"answer":answer,"provider":provider,"model":model,"demo_mode":settings.demo_mode}

@router.get("/facility-insights")
def capacity(start: date, end: date, category: str | None = None, facility_id: int | None = None,
             user: User = Depends(require("reservations.view")), db: Session = Depends(get_db)):
    if not 1 <= (end-start).days <= 92:
        raise HTTPException(400, "조회 기간은 1~92일입니다.")
    s = datetime.combine(start, datetime.min.time(), tzinfo=KST)
    e = datetime.combine(end, datetime.min.time(), tzinfo=KST)
    params = {"s":s,"e":e,"category":category,"fid":facility_id}
    def rows(sql):
        return [dict(r) for r in db.execute(text(sql),params).mappings()]
    filters = "f.is_active AND (CAST(:category AS text) IS NULL OR f.category=:category) AND (CAST(:fid AS integer) IS NULL OR f.id=:fid)"
    facilities = rows("SELECT f.id,f.name,f.category,f.open_hour,f.close_hour FROM facilities f WHERE "+filters+" ORDER BY f.sort_order")
    bookings = rows("""SELECT r.facility_id,r.start_at,r.end_at FROM reservations r JOIN facilities f ON f.id=r.facility_id
                       WHERE r.status IN ('confirmed','completed') AND r.start_at<:e AND r.end_at>:s AND """+filters)
    closures = rows("""SELECT c.facility_id,c.start_at,c.end_at FROM facility_closures c JOIN facilities f ON f.id=c.facility_id
                       WHERE c.start_at<:e AND c.end_at>:s AND """+filters)
    # Cash receipts and refunds are counted separately by their own timestamps.
    cash = rows("""SELECT facility_id,SUM(paid) paid,SUM(refunded) refunded FROM (
                   SELECT r.facility_id,p.amount paid,0 refunded FROM payments p
                   JOIN reservations r ON r.id=p.reservation_id JOIN facilities f ON f.id=r.facility_id
                   WHERE p.paid_at>=:s AND p.paid_at<:e AND """+filters+"""
                   UNION ALL SELECT r.facility_id,0 paid,rf.amount refunded FROM refunds rf
                   JOIN payments p ON p.id=rf.payment_id JOIN reservations r ON r.id=p.reservation_id
                   JOIN facilities f ON f.id=r.facility_id WHERE rf.refunded_at>=:s AND rf.refunded_at<:e AND """+filters+
                   ") transactions GROUP BY facility_id")
    receipts = {r["facility_id"]:{"paid":int(r["paid"]),"refunded":int(r["refunded"])} for r in cash}
    return {**facility_insights.calculate(facilities,bookings,closures,receipts,s,e),
            "start":start,"end":end,"demo_mode":get_settings().demo_mode,
            "notice":"수집된 확정·완료 예약 기준 점유율(실제 출입 아님). 운영시간·휴관 반영. 숙박은 객실 데이터 확보 전 제외. 순수납은 결제일·환불일 기준이며 회계 매출/이익이 아님."}
