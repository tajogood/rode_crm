"""Explicit operational queries. Never substitute new-customer counts."""
import re
from datetime import datetime,timedelta
from sqlalchemy import text
from app.core.deps import has_perm
from app.services.reporting import KST

def lookup(db,user,question):
    q=re.sub(r"\s+","",question)
    if any(w in q for w in ("비접속","미접속","로그인","접속하지","접속안","접속기록")) and any(w in q for w in ("회원","고객")):
        return {"answer":"현재 CRM에는 고객의 홈페이지 로그인·접속 기록이 수집되지 않습니다. 마지막 시설 이용일과 마지막 접속일은 서로 다른 지표입니다. '30일 이상 미이용 회원'은 조회할 수 있습니다.","mode":"데이터 미수집","route":"unsupported"}
    m=re.search(r"(\d+)일이상",q)
    if not m:return None
    n=int(m[1])
    delayed=any(w in q for w in ("지연","미처리","미해결","처리지연"))
    inactive=any(w in q for w in ("미이용","미방문","이용하지","방문하지","휴면"))
    if not (delayed or inactive):return None
    if not any(w in q for w in ("고객","회원")):return None
    if not 1<=n<=3660:return {"answer":"기간은 1~3660일로 지정하세요.","route":"unsupported"}
    if not all(has_perm(user,p) for p in ("customers.view","pii.view")) or delayed and not has_perm(user,"inbox.view"):
        return {"answer":"개별 고객 조회 권한이 없습니다.","blocked":True}
    now=datetime.now(KST);cutoff=now-timedelta(days=n)
    if delayed:
        sql="""SELECT c.id,c.name,c.crm_no,cv.subject,cv.due_at,cv.status
        FROM conversations cv JOIN customers c ON c.id=cv.customer_id
        WHERE c.status='active' AND cv.status<>'done' AND cv.due_at<=:cutoff
        ORDER BY cv.due_at,cv.id LIMIT 201"""
        raw=db.execute(text(sql),{"cutoff":cutoff}).mappings().all()
        columns=["고객명","고객번호","상담 제목","마감일","지연 일수","상태"]
        rows=[[r["name"],r["crm_no"],r["subject"],r["due_at"].astimezone(KST).strftime("%Y-%m-%d %H:%M"),(now-r["due_at"]).days,r["status"]] for r in raw[:200]]
        basis=f"현재 미완료 상담 중 마감 일시가 현재보다 {n}일 이상 지난 활성 고객 연결 상담. 마감일 미지정 건 제외. 고객별 복수 상담 가능."
    else:
        raw=db.execute(text("""SELECT id,name,crm_no,last_visit_at FROM customers WHERE status='active'
        AND last_visit_at<=:cutoff ORDER BY last_visit_at,id LIMIT 201"""),{"cutoff":cutoff}).mappings().all()
        columns=["고객명","고객번호","최근 이용일","미이용 일수"]
        rows=[[r["name"],r["crm_no"],r["last_visit_at"].astimezone(KST).strftime("%Y-%m-%d"),(now-r["last_visit_at"]).days] for r in raw[:200]]
        basis=f"활성 고객의 마지막 기록된 시설 이용일이 현재보다 {n}일 이상 이전. 이용 기록 없는 고객 제외. 홈페이지 접속 여부 아님."
    return {"answer":basis+"\n"+("200건 이상 · 처음 200건 표시" if len(raw)>200 else f"조회 결과 {len(rows)}건"),"basis":basis,"mode":"CRM 직접 조회 (AI 미사용)","route":"operational_local","table":{"columns":columns,"rows":rows},"links":[{"label":r["name"]+" ("+r["crm_no"]+")","href":"/customers/"+str(r["id"])} for r in {x["id"]:x for x in raw[:20]}.values()]}
