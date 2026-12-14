"""경영분석 · AI Assistant."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.common import num
from app.core.db import get_db
from app.core.deps import audit, has_perm, require
from app.models import User
from app.core.security import mask_name
from app.services import ai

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


@router.post("/ai/ask")
def ask(body: AskIn, user: User = Depends(require("ai.use")), db: Session = Depends(get_db)):
    if not body.question.strip():
        raise HTTPException(400, "질문을 입력하세요.")
    try:
        result = ai.answer(db, body.question)
    except ai.AIRequestBlocked as e:
        audit(db, user, "ai_blocked", "ai", None, {"q": body.question[:100]})
        db.commit()
        return {"blocked": True, "answer": str(e)}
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
    return ai.SUGGESTIONS
