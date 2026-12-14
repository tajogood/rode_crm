from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.common import KST, num, pct_change, period_window
from app.core.db import get_db
from app.core.deps import require
from app.models import User
from app.services.facility_insights import calculate

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


def _filters(facility_id, customer_type, channel, alias_r="r", alias_c="c"):
    parts, params = [], {}
    if facility_id:
        parts.append(f"{alias_r}.facility_id = :fid")
        params["fid"] = facility_id
    if customer_type:
        parts.append(f":ctype = ANY({alias_c}.types)")
        params["ctype"] = customer_type
    if channel:
        parts.append(f"{alias_r}.channel = :ch")
        params["ch"] = channel
    return (" AND " + " AND ".join(parts)) if parts else "", params


@router.get("")
def dashboard(period: str = "30d", facility_id: int | None = None, customer_type: str | None = None,
              channel: str | None = None, user: User = Depends(require("dashboard.view")),
              db: Session = Depends(get_db)):
    start, end, prev_start, days = period_window(period)
    f_sql, f_params = _filters(facility_id, customer_type, channel)
    base = {"s": start, "e": end, "ps": prev_start, **f_params}

    def one(sql, **extra):
        return db.execute(text(sql), {**base, **extra}).mappings().first()

    def all_(sql, **extra):
        return [dict(r) for r in db.execute(text(sql), {**base, **extra}).mappings()]

    cust_type_sql = " AND :ctype = ANY(c.types)" if customer_type else ""
    cust_ch_sql = " AND c.first_channel = :cch" if channel else ""
    cparams = {"cch": {"naver_booking": "naver"}.get(channel, channel)} if channel else {}
    cust = one(f"""SELECT
        COUNT(*) FILTER (WHERE c.status='active') total,
        COUNT(*) FILTER (WHERE c.status='active' AND c.created_at >= :s) new_cur,
        COUNT(*) FILTER (WHERE c.status='active' AND c.created_at >= :ps AND c.created_at < :s) new_prev,
        COUNT(*) FILTER (WHERE c.status='active' AND c.last_visit_at >= :e - interval '90 days') active,
        COUNT(*) FILTER (WHERE c.status='active' AND c.reservation_count >= 2) revisit,
        COUNT(*) FILTER (WHERE c.status='active' AND c.reservation_count >= 1) visited,
        COUNT(*) FILTER (WHERE c.status='active' AND c.grade IN ('VIP','골드')) vip
        FROM customers c WHERE TRUE {cust_type_sql}{cust_ch_sql}""", **cparams)

    res = one(f"""SELECT
        COUNT(*) FILTER (WHERE r.requested_at >= :s) cur,
        COUNT(*) FILTER (WHERE r.requested_at >= :ps AND r.requested_at < :s) prev,
        COUNT(*) FILTER (WHERE r.requested_at >= :s AND r.reservation_type='rental') rental_cur,
        COUNT(*) FILTER (WHERE r.requested_at >= :s AND r.status='cancelled') cancel_cur
        FROM reservations r LEFT JOIN customers c ON c.id=r.customer_id WHERE r.requested_at >= :ps {f_sql}""")

    rev = one(f"""SELECT
        COALESCE(SUM(p.amount) FILTER (WHERE p.paid_at >= :s),0) pay_cur,
        COALESCE(SUM(p.amount) FILTER (WHERE p.paid_at >= :ps AND p.paid_at < :s),0) pay_prev,
        COUNT(DISTINCT p.customer_id) FILTER (WHERE p.paid_at >= :s) payers
        FROM payments p JOIN reservations r ON r.id=p.reservation_id LEFT JOIN customers c ON c.id=r.customer_id
        WHERE p.paid_at >= :ps {f_sql}""")
    refund = one(f"""SELECT
        COALESCE(SUM(rf.amount) FILTER (WHERE rf.refunded_at >= :s),0) cur,
        COALESCE(SUM(rf.amount) FILTER (WHERE rf.refunded_at >= :ps AND rf.refunded_at < :s),0) prev
        FROM refunds rf JOIN payments p ON p.id=rf.payment_id JOIN reservations r ON r.id=p.reservation_id
        LEFT JOIN customers c ON c.id=r.customer_id WHERE rf.refunded_at >= :ps {f_sql}""")
    net_cur = int(rev["pay_cur"]) - int(refund["cur"])
    net_prev = int(rev["pay_prev"]) - int(refund["prev"])

    conv = one("""SELECT
        COUNT(*) FILTER (WHERE created_at >= :s) new_cur,
        COUNT(*) FILTER (WHERE created_at >= :ps AND created_at < :s) new_prev,
        COUNT(*) FILTER (WHERE status <> 'done') open,
        COUNT(*) FILTER (WHERE status <> 'done' AND due_at < :e) overdue FROM conversations""")

    # SNS: 플랫폼별 공식 지표만, 채널 간 합산하지 않음
    ig = one("""SELECT
        (SELECT followers FROM social_daily_metrics WHERE account_id=1 ORDER BY date DESC LIMIT 1) now_f,
        (SELECT followers FROM social_daily_metrics WHERE account_id=1 AND date <= (:s AT TIME ZONE 'Asia/Seoul')::date
           ORDER BY date DESC LIMIT 1) start_f,
        (SELECT COALESCE(SUM(reach),0) FROM social_daily_metrics WHERE account_id=1 AND date >= (:s AT TIME ZONE 'Asia/Seoul')::date) reach_cur,
        (SELECT COALESCE(SUM(reach),0) FROM social_daily_metrics WHERE account_id=1
           AND date >= (:ps AT TIME ZONE 'Asia/Seoul')::date AND date < (:s AT TIME ZONE 'Asia/Seoul')::date) reach_prev""")
    sns_channels = all_("""SELECT a.platform, a.display_name,
        COUNT(p.id) FILTER (WHERE p.posted_at >= :s) posts,
        COALESCE(SUM(CASE WHEN a.platform='instagram' THEN p.reach ELSE p.views END) FILTER (WHERE p.posted_at >= :s),0) metric
        FROM social_accounts a LEFT JOIN social_posts p ON p.account_id=a.id GROUP BY a.id ORDER BY a.id""")
    for ch in sns_channels:
        ch["metric_label"] = {"instagram": "도달(공식)", "naver_blog": "조회수", "kakao_channel": "메시지 조회",
                              "youtube": "미연동"}.get(ch["platform"], "")
        ch["connected"] = ch["platform"] != "youtube"

    # 월별 추이 (최근 8개월)
    trend = all_(f"""WITH months AS (
          SELECT generate_series(date_trunc('month', now() AT TIME ZONE 'Asia/Seoul') - interval '7 months',
                                 date_trunc('month', now() AT TIME ZONE 'Asia/Seoul'), interval '1 month') m)
        SELECT to_char(m, 'YYYY-MM') AS month,
          (SELECT COALESCE(SUM(p.amount),0) FROM payments p JOIN reservations r ON r.id=p.reservation_id
             LEFT JOIN customers c ON c.id=r.customer_id
             WHERE date_trunc('month', p.paid_at AT TIME ZONE 'Asia/Seoul') = m {f_sql})
          - (SELECT COALESCE(SUM(rf.amount),0) FROM refunds rf JOIN payments p ON p.id=rf.payment_id
             JOIN reservations r ON r.id=p.reservation_id LEFT JOIN customers c ON c.id=r.customer_id
             WHERE date_trunc('month', rf.refunded_at AT TIME ZONE 'Asia/Seoul') = m {f_sql}) AS revenue,
          (SELECT COUNT(*) FROM reservations r LEFT JOIN customers c ON c.id=r.customer_id
             WHERE date_trunc('month', r.start_at AT TIME ZONE 'Asia/Seoul') = m AND r.status <> 'cancelled' {f_sql}) AS reservations
        FROM months ORDER BY m""")

    inflow = all_(f"""SELECT COALESCE(c.first_channel,'unknown') channel, COUNT(*) cnt FROM customers c
        WHERE c.status='active' AND c.created_at >= :e - interval '365 days' {cust_type_sql} GROUP BY 1 ORDER BY 2 DESC""")

    # Same capacity calculation as the facility analysis screen.
    facilities = all_(f"""SELECT f.id,f.name,f.category,f.open_hour,f.close_hour FROM facilities f
        WHERE f.is_active AND f.category<>'stay' {('AND f.id=:fid' if facility_id else '')} ORDER BY f.sort_order""")
    bookings = all_(f"""SELECT r.facility_id,r.start_at,r.end_at FROM reservations r
        LEFT JOIN customers c ON c.id=r.customer_id WHERE r.status IN ('confirmed','completed')
        AND r.start_at<:e AND r.end_at>:s {f_sql}""")
    closures = all_("SELECT facility_id,start_at,end_at FROM facility_closures WHERE start_at<:e AND end_at>:s")
    util = [{"name":x["name"],"category":x["category"],"booked":x["occupied_hours"] or 0,
             "available":x["available_hours"] or 0} for x in calculate(facilities,bookings,closures,{},start.astimezone(KST),end.astimezone(KST))["facilities"]]
    groups: dict[str, dict] = {}
    for u in util:
        label = "레슨실" if u["category"] == "practice" and not facility_id else u["name"]
        g = groups.setdefault(label, {"name": label, "booked": 0.0, "available": 0.0})
        g["booked"] += float(u["booked"])
        g["available"] += float(u["available"])
    utilization = [{"name": g["name"], "rate": round(g["booked"] / g["available"] * 100, 1) if g["available"] else None,
                    "booked_hours": round(g["booked"])} for g in groups.values()]

    camp = one("""SELECT COALESCE(SUM(sent_count),0) sent, COALESCE(SUM(reservation_count),0) conv,
                  COALESCE(SUM(inquiry_count),0) inq FROM campaigns WHERE status='done' AND scheduled_at >= :e - interval '365 days'""")
    integ = all_("SELECT code, name, status, last_synced_at FROM integrations ORDER BY id")

    total_res = res["cur"] or 0
    return {
        "period": {"key": period, "start": start, "end": end, "days": days, "tz": "Asia/Seoul"},
        "kpis": {
            "total_customers": {"value": cust["total"]},
            "new_customers": {"value": cust["new_cur"], "change": pct_change(cust["new_cur"], cust["new_prev"])},
            "active_customers": {"value": cust["active"], "note": "최근 90일 이용"},
            "revisit_rate": {"value": round(cust["revisit"] / cust["visited"] * 100, 1) if cust["visited"] else None},
            "vip_customers": {"value": cust["vip"]},
            "reservations": {"value": total_res, "change": pct_change(total_res, res["prev"])},
            "rental_requests": {"value": res["rental_cur"]},
            "cancel_rate": {"value": round(res["cancel_cur"] / total_res * 100, 1) if total_res else None},
            "revenue": {"value": net_cur, "change": pct_change(net_cur, net_prev),
                        "note": "결제-환불 기준 추정 매출 (회계 미연동)"},
            "avg_spend": {"value": round(net_cur / rev["payers"]) if rev["payers"] else None},
            "new_conversations": {"value": conv["new_cur"], "change": pct_change(conv["new_cur"], conv["new_prev"])},
            "open_conversations": {"value": conv["open"], "overdue": conv["overdue"]},
            "sns_followers": {"value": ig["now_f"], "change_abs": (ig["now_f"] - ig["start_f"]) if ig["start_f"] else None,
                              "note": "Instagram 팔로워"},
            "sns_reach": {"value": ig["reach_cur"], "change": pct_change(ig["reach_cur"], ig["reach_prev"]),
                          "note": "Instagram 공식 도달 합계 (데모)"},
            "campaign_conversion": {"value": None, "status": "미집계", "note": "전환 추적 데이터 확보 후 산출"},
            "web_visitors": {"value": None, "status": "미연동", "note": "GA4 설치 여부 확인 전"},
        },
        "trend": [{"month": t["month"], "revenue": num(t["revenue"]), "reservations": t["reservations"]} for t in trend],
        "inflow": inflow,
        "utilization": utilization,
        "sns_channels": [{**c, "metric": num(c["metric"])} for c in sns_channels],
        "integrations": integ,
    }


@router.get("/kpi/{key}")
def kpi_drilldown(key: str, period: str = "30d", user: User = Depends(require("dashboard.view")),
                  db: Session = Depends(get_db)):
    """KPI 클릭 시 이동할 상세 목록 경로."""
    routes = {"new_customers": f"/customers?created_within={period}", "total_customers": "/customers",
              "vip_customers": "/customers?grade=VIP,골드", "reservations": "/reservations",
              "open_conversations": "/inbox?status=open", "revenue": "/analytics", "sns_reach": "/social"}
    return {"href": routes.get(key, "/")}
