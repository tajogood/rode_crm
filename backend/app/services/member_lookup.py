"""Local member lookup; names and individual records never sent to an external model."""
import re
from sqlalchemy import select,text
from app.models import Customer
from app.core.deps import has_perm

def lookup(db,user,question):
    # Match explicit member number, quoted name, or name adjacent to member/customer.
    m=re.search(r"\bC\d{5,12}\b",question,re.I)
    name=None
    if not m:
        n=re.search(r"(?:회원|고객)\s*([가-힣]{2,5})(?=\s|님|$)",question)
        if not n: n=re.search(r"^([가-힣]{2,5})\s*(?:회원|고객)\s*(?:정보|상세|이력|조회)(?:\s*.*)?$",question)
        if not n: n=re.search(r"([가-힣]{2,5}?)\s*(?:님|회원|고객)(?=\s|의|$)",question)
        if n: name=n[1].removesuffix("님")
        if name in {"정보","조회","관리","분석","현황","목록","유입","등급","전체","신규","기존","재방문","상담","예약","매출","검색","보여줘","알려줘","수가","수","데이터","이용","최근","이번","지난","별로"}: name=None
    if not m and not name:return None
    if not has_perm(user,"customers.view") or not has_perm(user,"pii.view"):
        return {"answer":"개별 회원 조회 권한이 없습니다.","blocked":True}
    stmt=select(Customer.id,Customer.crm_no,Customer.name,Customer.grade,Customer.instrument,Customer.last_visit_at,Customer.total_amount,Customer.reservation_count).where(Customer.status=="active")
    stmt=stmt.where(Customer.crm_no==m[0].upper()) if m else stmt.where(Customer.name==name)
    rows=db.execute(stmt.order_by(Customer.id).limit(21)).mappings().all()
    if not rows:
        if not m and not re.search(r"^[가-힣]{2,5}\s*(?:회원|고객)\s*(?:정보|상세|이력|조회)|(?:회원|고객)\s+[가-힣]{2,5}\s*(?:정보|상세|이력|조회)|[가-힣]{2,5}님",question):
            return None
        return {"answer":"일치하는 활성 회원이 없습니다. 정확한 이름 또는 고객번호를 입력하세요.","mode":"CRM 직접 조회"}
    links=[{"label":f"{r['name']} ({r['crm_no']})","href":f"/customers/{r['id']}"} for r in rows[:20]]
    if len(rows)>1:
        return {"answer":"동명이인이 있습니다. 고객번호로 다시 조회하거나 상세 화면을 선택하세요.","links":links,"mode":"CRM 직접 조회"}
    c=rows[0]
    bookings=db.execute(text("""SELECT f.name,r.start_at,r.status,r.amount FROM reservations r JOIN facilities f ON f.id=r.facility_id
        WHERE r.customer_id=:id ORDER BY r.start_at DESC LIMIT 10"""),{"id":c["id"]}).mappings().all()
    return {"answer":f"{c['name']} 회원 ({c['crm_no']})\n등급: {c['grade']} / 악기: {c['instrument'] or '미확인'}\n누적 순수납: {int(c['total_amount'] or 0):,}원 / 이용 횟수(캐시): {c['reservation_count']}회\n최근 예약 최대 10건입니다. 연락처와 전체 이력은 고객 상세에서 확인하세요.",
        "table":{"columns":["시설","예약일","상태","예약금액"],"rows":[[r["name"],r["start_at"].astimezone(__import__("zoneinfo").ZoneInfo("Asia/Seoul")).strftime("%Y-%m-%d %H:%M"),r["status"],f"{int(r['amount']):,}원"] for r in bookings]},
        "links":links,"basis":"CRM 고객 집계 캐시 및 예약 원본","mode":"CRM 직접 조회 (AI 미사용)"}
