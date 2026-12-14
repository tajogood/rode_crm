"""경영분석 · AI Assistant."""
import httpx
import re
import logging
from time import perf_counter
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.common import num
from app.core.db import get_db
from app.core.deps import audit, has_perm, require, effective_permissions
from app.models import User
from app.core.security import mask_name
from app.services import ai, assistant_context, customer_context, member_lookup, analytics_plan
from app.core.config import get_settings

router = APIRouter(prefix="/api", tags=["intelligence"])

NET_PAYMENTS = """(SELECT p.*, p.amount - COALESCE((SELECT SUM(rf.amount) FROM refunds rf WHERE rf.payment_id=p.id),0) AS net
                   FROM payments p)"""


@router.get("/analytics")
def analytics(months: int = 12, user: User = Depends(require("analytics.view")), db: Session = Depends(get_db)):
    p = {"m": months}

    def q(sql):
        return [{k: num(v) for k, v in dict(r).items()} for r in db.execute(text(sql), p).mappings()]

    since = "p.paid_at >= date_trunc('month', now() AT TIME ZONE 'Asia/Seoul') - make_interval(months => :m - 1)"
    monthly = q(f"""SELECT to_char(date_trunc('month', p.paid_at AT TIME ZONE 'Asia/Seoul'), 'YYYY-MM') AS month,
                    SUM(p.amount) paid, SUM(p.amount - p.net) refunded, SUM(p.net) net
                    FROM {NET_PAYMENTS} p WHERE {since} GROUP BY 1 ORDER BY 1""")
    by_facility = q(f"""WITH collected AS (
                        SELECT p.reservation_id,SUM(p.net) net FROM {NET_PAYMENTS} p WHERE {since} GROUP BY p.reservation_id
                        ) SELECT CASE WHEN f.category='practice' THEN '레슨실' ELSE f.name END AS name, SUM(p.net) net,
                        COUNT(*) cnt, SUM(EXTRACT(EPOCH FROM (r.end_at-r.start_at))/3600) hours
                        FROM collected p JOIN reservations r ON r.id=p.reservation_id JOIN facilities f ON f.id=r.facility_id
                        GROUP BY 1 ORDER BY 2 DESC""")
    for f in by_facility:
        f["per_hour"] = round(f["net"] / f["hours"]) if f["hours"] else None
    by_type = q(f"""SELECT t.type, SUM(p.net) net FROM {NET_PAYMENTS} p JOIN customers c ON c.id=p.customer_id
                    CROSS JOIN LATERAL (SELECT c.types[1] AS type) t WHERE {since} GROUP BY 1 ORDER BY 2 DESC""")
    by_channel = q(f"""SELECT r.channel, SUM(p.net) net, COUNT(*) cnt FROM {NET_PAYMENTS} p
                       JOIN reservations r ON r.id=p.reservation_id WHERE {since} GROUP BY 1 ORDER BY 2 DESC""")
    new_vs = q(f"""SELECT CASE WHEN c.created_at >= p.paid_at - interval '90 days' THEN '신규 고객(90일 내 등록)' ELSE '기존 고객' END seg,
                   SUM(p.net) net FROM {NET_PAYMENTS} p JOIN customers c ON c.id=p.customer_id WHERE {since} GROUP BY 1""")
    top = q("""SELECT c.id, c.crm_no, c.name, c.grade, c.total_amount, c.reservation_count FROM customers c
               WHERE c.status='active' ORDER BY c.total_amount DESC LIMIT 10""")
    kpi = q("""SELECT
        (SELECT ROUND(AVG(total_amount)) FROM customers WHERE status='active' AND reservation_count > 0) ltv,
        (SELECT ROUND(COUNT(*) FILTER (WHERE reservation_count >= 2)::numeric / NULLIF(COUNT(*) FILTER (WHERE reservation_count >= 1),0) * 100, 1)
           FROM customers WHERE status='active') revisit_rate,
        (SELECT ROUND(COUNT(*) FILTER (WHERE status='cancelled')::numeric / NULLIF(COUNT(*),0) * 100, 1) FROM reservations
           WHERE start_at >= now() - interval '365 days') cancel_rate,
        (SELECT ROUND(COUNT(DISTINCT r.customer_id)::numeric / NULLIF((SELECT COUNT(DISTINCT customer_id) FROM conversations
           WHERE customer_id IS NOT NULL AND created_at >= now() - interval '365 days'),0) * 100, 1)
           FROM reservations r JOIN conversations cv ON cv.customer_id = r.customer_id
           AND r.requested_at BETWEEN cv.created_at AND cv.created_at + interval '30 days'
           WHERE cv.created_at >= now() - interval '365 days') inquiry_conversion,
        (SELECT ROUND(COUNT(*) FILTER (WHERE n >= 2)::numeric / NULLIF(COUNT(*),0) * 100, 1) FROM (
           SELECT r.customer_id, COUNT(DISTINCT f.category) n FROM reservations r JOIN facilities f ON f.id=r.facility_id
           WHERE r.status IN ('confirmed','completed') GROUP BY 1) x) cross_use_rate""")[0]
    camps = q("""SELECT name, channel, sent_count, reservation_count, attributed_revenue FROM campaigns
                 WHERE status='done' ORDER BY attributed_revenue DESC LIMIT 8""")
    if not has_perm(user, "pii.view"):
        for row in top:
            row["name"] = mask_name(row["name"])
    return {"monthly": monthly, "by_facility": by_facility, "by_customer_type": by_type, "by_channel": by_channel,
            "new_vs_existing": new_vs, "top_customers": top, "kpi": kpi, "campaigns": [],
            "notice": "회계 시스템 미연동: 결제액-환불액 기준 추정 매출이며 확정 회계 매출이 아닙니다. 예약금액·계약금액과 구분됩니다."}


class AskIn(BaseModel):
    question: str
    previous_question: str | None = None
    previous_plan: analytics_plan.Plan | None = None
    structured: bool = False


@router.post("/ai/ask")
def ask(body: AskIn, user: User = Depends(require("ai.use")), db: Session = Depends(get_db)):
    if not body.question.strip():
        raise HTTPException(400, "질문을 입력하세요.")
    question=body.question.strip()
    if len(question)>1500:
        raise HTTPException(400,"질문은 1500자 이하로 입력하세요.")
    if any(t in question.lower() for t in ai.BLOCKED_TERMS) or any(t in question for t in ai.WRITE_TERMS) or re.search(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}|\b01[016789][- ]?\d{3,4}[- ]?\d{4}\b",question):
        return {"blocked":True,"answer":"민감정보·연락처 조회 및 데이터 변경/발송 요청은 허용되지 않습니다."}
    started=perf_counter()
    result=member_lookup.lookup(db,user,question)
    if result is not None:
        audit(db,user,"ai_member_lookup","customer",None)
        db.commit()
        return {**result,"timing_ms":{"db":round((perf_counter()-started)*1000),"ai":0}}
    graph=any(w in question for w in ("그래프","차트"))
    if graph and not assistant_context.topics(question) and body.previous_question:
        previous=body.previous_question[:1500]
        if not any(t in previous.lower() for t in ai.BLOCKED_TERMS) and not re.search(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}|\b01[016789][- ]?\d{3,4}[- ]?\d{4}\b",previous) and not member_lookup.lookup(db,user,previous):
            question=previous
    settings=get_settings()
    if body.structured and customer_context.enabled(settings):
        permissions=set(effective_permissions(user))
        ai_start=perf_counter()
        try:
            previous=body.previous_plan
            if previous:analytics_plan.validate(previous,permissions)
            plan=analytics_plan.interpret(settings,question,permissions,previous.model_dump(mode="json") if previous else None)
        except (httpx.HTTPError,ValueError,KeyError,TypeError,AttributeError):
            raise HTTPException(422,"AI 조회 조건을 생성하지 못했습니다. 질문을 구체적으로 입력하거나 빠른 조회 모드를 사용하세요.")
        ai_ms=round((perf_counter()-ai_start)*1000)
        db_start=perf_counter()
        result=analytics_plan.execute(db,plan,permissions,settings.demo_mode)
        audit(db,user,"ai_query","ai",None,{"mode":"structured","dataset":plan.dataset,"ai_ms":ai_ms})
        db.commit()
        return {**result,"timing_ms":{"ai":ai_ms,"db":round((perf_counter()-db_start)*1000)}}
    if customer_context.enabled(settings) or graph or assistant_context.topics(question):
        provider,model,_=customer_context.provider_config(settings)
        permissions=set(user.role.permissions or [])
        try:
            data=assistant_context.build(db,question,permissions,settings.demo_mode)
        except ValueError as e:
            raise HTTPException(400,str(e))
        db_ms=round((perf_counter()-started)*1000)
        chart=assistant_context.chart_for(data)
        if graph and chart:
            audit(db,user,"ai_query","ai",None,{"mode":"chart"})
            db.commit()
            return {"answer":chart["title"]+"입니다. CRM 집계값을 직접 표시합니다.","chart":chart,"basis":"CRM 원본 집계","mode":"CRM 직접 조회 (AI 미사용)","timing_ms":{"db":db_ms,"ai":0}}
        def local_response(notice=None):
            p=data["period"]
            audit(db,user,"ai_query","ai",None,{"mode":"direct","db_ms":db_ms})
            db.commit()
            return {"answer":assistant_context.direct_answer(data)+("\n\n"+notice if notice else ""),"chart":chart,"basis":"CRM 원본 집계","mode":"CRM 직접 조회 (AI 미사용)","period":p["start"]+" ~ "+p["end_exclusive"]+" (종료일 미포함)","timing_ms":{"db":db_ms,"ai":round((perf_counter()-ai_start)*1000) if notice and ai_start else 0}}
        ai_start=None
        if assistant_context.simple_query(question):
            return local_response()
        if not customer_context.enabled(settings):
            return local_response("AI 미설정: 해석 대신 집계값을 표시합니다.")
        ai_start=perf_counter()
        try:
            response=customer_context.generate(settings,assistant_context.prompt(question,data))
        except customer_context.AIResponseError as e:
            raise HTTPException(502,str(e))
        except httpx.TimeoutException:
            return local_response("AI 응답 시간 초과: 위 숫자는 CRM에서 직접 조회한 결과입니다.")
        except httpx.HTTPStatusError as e:
            if e.response.status_code==429:
                raise HTTPException(429,"AI API 호출 한도 초과")
            raise HTTPException(502,f"AI 제공자 오류 (HTTP {e.response.status_code})")
        except (httpx.HTTPError,ValueError,KeyError,TypeError,AttributeError):
            raise HTTPException(502,"AI API 연결 또는 응답 처리 오류")
        ai_ms=round((perf_counter()-ai_start)*1000)
        logging.getLogger("rode.ai").info("assistant db_ms=%s ai_ms=%s",db_ms,ai_ms)
        audit(db,user,"ai_query","ai",None,{"provider":provider,"model":model,"db_ms":db_ms,"ai_ms":ai_ms})
        db.commit()
        p=data["period"]
        return {"answer":response,"provider":provider,"model":model,"chart":chart,"timing_ms":{"db":db_ms,"ai":ai_ms},
                "mode":provider+" · 실제 CRM 집계 기반",
                "period":p["start"]+" ~ "+p["end_exclusive"]+" (종료일 미포함)",
                "basis":"권한별 CRM 집계 · "+("가상 데이터" if settings.demo_mode else "수집 데이터"),
                "links":[{"label":"경영 브리핑","href":"/briefing"}] if "dashboard.view" in permissions else []}
    # Existing local functions remain for unconfigured demo; respect permissions even without LLM.
    if not all(has_perm(user,p) for p in ("customers.view","reservations.view","analytics.view","social.view","inbox.view","performances.view")):
        return {"answer":"AI API 미설정입니다. 기존 데이터 조회 메뉴를 이용하세요.","mode":"미연동"}
    try:
        result = ai.answer(db, question)
    except ai.AIRequestBlocked as e:
        return {"blocked":True,"answer":str(e)}
    if not has_perm(user, "pii.view") and result.get("table"):
        table = result["table"]
        for col in ("고객명", "이름"):
            if col in table["columns"]:
                idx = table["columns"].index(col)
                for row in table["rows"]:
                    original = row[idx]
                    if isinstance(original, str):
                        row[idx] = mask_name(original)
                        result["answer"] = result["answer"].replace(original, row[idx])
    audit(db, user, "ai_query", "ai", None)
    db.commit()
    return result


@router.get("/ai/suggestions")
def suggestions(user: User = Depends(require("ai.use"))):
    return assistant_context.SUGGESTIONS


@router.get("/ai/status")
def ai_status(user: User = Depends(require("ai.use"))):
    settings=get_settings()
    provider,model,_=customer_context.provider_config(settings)
    return {"available":customer_context.enabled(settings),"provider":provider,"model":model,"demo_mode":settings.demo_mode}
