"""Deterministic reporting and bounded, aggregate-only AI data context."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import text
from app.services.facility_insights import calculate

KST=ZoneInfo("Asia/Seoul")

def window(day):
    return datetime.combine(day,time.min,tzinfo=KST)

def query(db,sql,**p):
    return [dict(r) for r in db.execute(text(sql),p).mappings()]

def summary(db,start,end,permissions,capacity=True,facility_cash=True):
    s,e=window(start),window(end)
    result={"start":start.isoformat(),"end_exclusive":end.isoformat()}
    def q(sql): return query(db,sql,s=s,e=e)
    if "analytics.view" in permissions or "dashboard.view" in permissions:
        r=q("""SELECT (SELECT SUM(amount) FROM payments WHERE paid_at>=:s AND paid_at<:e) paid,
                       (SELECT SUM(amount) FROM refunds WHERE refunded_at>=:s AND refunded_at<:e) refunded""")[0]
        result["paid"]=int(r["paid"]) if r["paid"] is not None else None
        result["refunded"]=int(r["refunded"]) if r["refunded"] is not None else None
        result["net"]=int((r["paid"] or 0)-(r["refunded"] or 0)) if any(v is not None for v in r.values()) else None
    if "customers.view" in permissions:
        result["new_customers"]=q("SELECT COUNT(*) n FROM customers WHERE status='active' AND created_at>=:s AND created_at<:e")[0]["n"]
        result["customer_channels"]=q("""SELECT COALESCE(first_channel,'unknown') channel,COUNT(*) count FROM customers
            WHERE status='active' AND created_at>=:s AND created_at<:e GROUP BY 1 ORDER BY 2 DESC""")
    if "reservations.view" in permissions:
        r=q("""SELECT (SELECT COUNT(*) FROM reservations WHERE requested_at>=:s AND requested_at<:e) requested,
                      (SELECT COUNT(*) FROM reservations WHERE cancelled_at>=:s AND cancelled_at<:e) cancelled,
                      (SELECT COUNT(*) FROM reservations WHERE status='completed' AND end_at>=:s AND end_at<:e) completed,
                      (SELECT COUNT(*) FROM reservations WHERE status IN ('confirmed','completed') AND start_at>=:s AND start_at<:e) scheduled""")[0]
        result.update(r)
    if ("reservations.view" in permissions or (facility_cash and "analytics.view" in permissions)) and (capacity or facility_cash):
        fs=q("SELECT id,name,category,open_hour,close_hour FROM facilities WHERE is_active ORDER BY sort_order")
        bookings=q("""SELECT facility_id,start_at,end_at FROM reservations WHERE status IN ('confirmed','completed')
            AND start_at<:e AND end_at>:s""") if capacity else []
        closures=q("SELECT facility_id,start_at,end_at FROM facility_closures WHERE start_at<:e AND end_at>:s") if capacity else []
        receipts={}
        if facility_cash and ("analytics.view" in permissions or "dashboard.view" in permissions):
            cash=q("""SELECT facility_id,SUM(paid) paid,SUM(refunded) refunded FROM (
                SELECT r.facility_id,p.amount paid,0 refunded FROM payments p JOIN reservations r ON r.id=p.reservation_id
                    WHERE p.paid_at>=:s AND p.paid_at<:e
                UNION ALL SELECT r.facility_id,0,rf.amount FROM refunds rf JOIN payments p ON p.id=rf.payment_id
                    JOIN reservations r ON r.id=p.reservation_id WHERE rf.refunded_at>=:s AND rf.refunded_at<:e
                ) t GROUP BY facility_id""")
            receipts={r["facility_id"]:{"paid":int(r["paid"]),"refunded":int(r["refunded"])} for r in cash}
        if capacity:
            cap=calculate(fs,bookings,closures,receipts,s,e)
            result["facilities"]=cap["facilities"]
            result["hourly_occupancy"]= [r for r in cap["heatmap"] if r["rate"] is not None]
        elif facility_cash:
            result["facilities"]=[{"name":f["name"],"net":receipts[f["id"]]["paid"]-receipts[f["id"]]["refunded"] if f["id"] in receipts else None} for f in fs]
    if "inbox.view" in permissions:
        result["new_inquiries"]=q("SELECT COUNT(*) n FROM conversations WHERE created_at>=:s AND created_at<:e")[0]["n"]
        result["closed_inquiries"]=q("SELECT COUNT(*) n FROM conversations WHERE closed_at>=:s AND closed_at<:e")[0]["n"]
    if "performances.view" in permissions:
        result["performances"]=q("SELECT COUNT(*) n FROM performances WHERE starts_at>=:s AND starts_at<:e")[0]["n"]
    if "social.view" in permissions:
        result["sns"]=query(db,"""SELECT a.platform,COUNT(m.id) observed_days,SUM(m.reach) reach,SUM(m.views) views
             FROM social_accounts a JOIN social_daily_metrics m ON m.account_id=a.id
             WHERE m.date>=:start AND m.date<:end GROUP BY a.platform ORDER BY a.platform""",start=start,end=end)
    return result

def current_status(db,permissions):
    result={}
    if "inbox.view" in permissions:
        result.update(query(db,"""SELECT COUNT(*) FILTER(WHERE status<>'done') open_inquiries,
              COUNT(*) FILTER(WHERE status<>'done' AND due_at<now()) overdue_inquiries FROM conversations""")[0])
    if "tasks.view" in permissions:
        result.update(query(db,"""SELECT COUNT(*) FILTER(WHERE status<>'done') open_tasks,
              COUNT(*) FILTER(WHERE status<>'done' AND due_at<now()) overdue_tasks FROM tasks""")[0])
    if "integrations.view" in permissions:
        result["integrations"]=query(db,"SELECT code,name,status,last_success_at FROM integrations ORDER BY id")
    return result

def report(db,start,end,permissions,demo_mode):
    days=(end-start).days
    current=summary(db,start,end,permissions)
    prior=summary(db,start-timedelta(days=days),start,permissions)
    # Return no historical fiction: current open tasks/inquiries are explicitly current, not as-of report date.
    return {"period":current,"previous":{k:v for k,v in prior.items() if k not in ("facilities","hourly_occupancy","customer_channels","sns")},
            "current_status":current_status(db,permissions),"demo_mode":demo_mode,
            "generated_at":datetime.now(KST).isoformat(),
            "notice":"수집 자료 기준 자동 집계. 거래일 순수납은 회계 매출·이익이 아니며, 가동률은 확정·완료 예약 기준입니다. 미처리 업무와 연동 상태는 현재 시점입니다."}
