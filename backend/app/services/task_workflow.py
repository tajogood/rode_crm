
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import select, func
from app.models import User, Task
from app.core.deps import has_perm

CATEGORIES={"cleaning":"청소·환경관리","performance":"공연 운영","rental":"대관 관리","customer":"고객 관리","facility":"시설·장비 관리","marketing":"홍보·마케팅","admin":"경영·행정","other":"기타"}
DEMO_DEPARTMENTS={"admin":"경영지원","executive":"경영지원","ops_manager":"운영관리","marketing":"마케팅","counselor":"고객관리"}
SUGGESTED={"cleaning":"운영관리","performance":"운영관리","rental":"운영관리","customer":"고객관리","facility":"운영관리","marketing":"마케팅","admin":"경영지원"}

def staff(db,user):
    return list(db.scalars(select(User).where(User.organization_id==user.organization_id,User.is_active.is_(True)).order_by(User.name,User.id)))

def effective_department(u):
    from app.core.config import get_settings
    return u.department if u.department is not None else (DEMO_DEPARTMENTS.get(u.role_code,"") if get_settings().demo_mode else "")

def directory(db,user):
    people=staff(db,user)
    return {"categories":CATEGORIES,"departments":sorted({effective_department(u) for u in people if effective_department(u)}),
            "staff":[{"id":u.id,"name":u.name,"department":effective_department(u),"role":u.role.name} for u in people],
            "suggested_departments":SUGGESTED,"can_manage_staff":has_perm(user,"admin.users")}

def suggest(db,user,category,department=None):
    people=staff(db,user)
    ids=[u.id for u in people]
    open_counts=dict(db.execute(select(Task.assignee_id,func.count()).where(Task.assignee_id.in_(ids),Task.status!="done").group_by(Task.assignee_id)).all())
    history=dict(db.execute(select(Task.assignee_id,func.count()).where(Task.assignee_id.in_(ids),Task.category==category,Task.status=="done").group_by(Task.assignee_id)).all())
    dept=department
    basis="선택한 부서"
    if not dept:
        by_dept={}
        for u in people:
            d=effective_department(u)
            if d:
                by_dept[d]=by_dept.get(d,0)+history.get(u.id,0)
        experienced=[d for d,n in by_dept.items() if n>0]
        if experienced:
            dept=sorted(experienced,key=lambda d:(-by_dept[d],d))[0]
            basis="동일 유형 완료 이력"
        elif SUGGESTED.get(category) in by_dept:
            dept=SUGGESTED[category]
            basis="기본 업무 유형 매핑"
        else:
            basis="부서 매핑 및 이력 없음 · 전체 직원 후보"
    if dept:
        people=[u for u in people if effective_department(u)==dept]
    return {"department":dept,"basis":basis,"candidates":[{"id":u.id,"name":u.name,"department":effective_department(u),"open_tasks":open_counts.get(u.id,0),"similar_completed":history.get(u.id,0)} for u in sorted(people,key=lambda u:(open_counts.get(u.id,0),-history.get(u.id,0),u.id))]}


def validate(db,user,data,existing=None):
    def value(k,default=None): return data[k] if k in data else getattr(existing,k,default)
    title=value("title","")
    if not isinstance(title,str) or not title.strip() or len(title)>200:
        raise HTTPException(400,"업무 제목을 1~200자로 입력하세요.")
    if "title" in data: data["title"]=title.strip()
    if value("category","other") not in CATEGORIES or value("priority","normal") not in ("low","normal","high","urgent") or value("status","todo") not in ("todo","in_progress","done"):
        raise HTTPException(400,"업무 분류, 우선순위 또는 상태가 올바르지 않습니다.")
    start,due=value("start_at"),value("due_at")
    if any(x is not None and x.utcoffset() is None for x in (start,due)):
        raise HTTPException(400,"시간대가 포함된 일시를 입력하세요.")
    if start and due and start>due: raise HTTPException(400,"마감은 시작 이후여야 합니다.")
    dept=value("department")
    if dept is not None and len(dept)>80: raise HTTPException(400,"부서명이 너무 깁니다.")
    assignee=value("assignee_id")
    if assignee and ("assignee_id" in data or "department" in data):
        u=next((u for u in staff(db,user) if u.id==assignee),None)
        if not u: raise HTTPException(400,"활성 직원만 배정할 수 있습니다.")
        actual=effective_department(u)
        if dept and dept!=actual: raise HTTPException(400,"선택한 부서의 직원을 지정하세요.")
        if not dept: data["department"]=actual or None
