"""Allowlisted semantic query engine. Model output is data, never executable SQL."""
import json
from datetime import date,datetime,timedelta
from typing import Literal
import httpx
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import text
from app.services import customer_context,reporting

# Fixed SQL expressions and joins, never supplied by the model.
CATALOG={
 "cash":{"permission":"analytics.view","description":"순수납=결제일 결제액-환불일 환불액. 회계 매출/이익 아님.","metrics":{"paid":"결제액","refunded":"환불액","net":"순수납"},"dimensions":["month","day","facility","category","channel"]},
 "reservations":{"permission":"reservations.view","description":"예약 시작일 기준 건수. 취소 포함, status 필터 가능.","metrics":{"count":"예약 건수"},"dimensions":["month","day","facility","category","channel","status"]},
 "customers":{"permission":"customers.view","description":"등록일 기준 활성 고객 수.","metrics":{"count":"신규 고객"},"dimensions":["month","day","channel","grade"]},
 "inquiries":{"permission":"inbox.view","description":"상담 생성일 기준 상담 건수.","metrics":{"count":"상담 건수"},"dimensions":["month","day","channel","status"]},
 "tasks":{"permission":"tasks.view","description":"업무 등록일 기준 건수. 상태는 현재 상태.","metrics":{"count":"업무 건수"},"dimensions":["month","day","category","status","department"]},
 "social":{"permission":"social.view","description":"일별 수집 지표 합계. 도달 중복 가능.","metrics":{"reach":"도달","views":"조회"},"dimensions":["month","day","channel"]},
 "performances":{"permission":"performances.view","description":"공연 시작일 기준 건수.","metrics":{"count":"공연 건수"},"dimensions":["month","day","status"]},
}
DIM_LABEL={"month":"월","day":"일","facility":"시설","category":"분류","channel":"채널","status":"상태","grade":"등급","department":"부서"}
class Filter(BaseModel):
    model_config=ConfigDict(extra="forbid")
    dimension:str
    value:str=Field(min_length=1,max_length=100)
class Plan(BaseModel):
    model_config=ConfigDict(extra="forbid")
    dataset:str
    metrics:list[str]=Field(min_length=1,max_length=3)
    dimensions:list[str]=Field(max_length=2)
    start:date
    end_exclusive:date
    months:list[str]=Field(default_factory=list,max_length=12)
    filters:list[Filter]=Field(default_factory=list,max_length=5)
    sort:Literal["time_asc","value_desc","value_asc"]="time_asc"
    limit:int=Field(default=100,ge=1,le=200)
    view:Literal["table","bar","line","text"]="table"

def validate(plan,permissions):
    spec=CATALOG.get(plan.dataset)
    if not spec or spec["permission"] not in permissions:raise ValueError("조회할 수 없는 데이터입니다.")
    if not 1<=(plan.end_exclusive-plan.start).days<=366:raise ValueError("조회 기간은 최대 366일입니다.")
    if len(set(plan.metrics))!=len(plan.metrics) or any(m not in spec["metrics"] for m in plan.metrics):raise ValueError("지원하지 않는 지표입니다.")
    if len(set(plan.dimensions))!=len(plan.dimensions) or any(d not in spec["dimensions"] for d in plan.dimensions):raise ValueError("지원하지 않는 그룹입니다.")
    if any(f.dimension not in spec["dimensions"] or f.dimension in ("month","day") for f in plan.filters):raise ValueError("지원하지 않는 필터입니다.")
    if plan.months:
        if "month" not in plan.dimensions or len(set(plan.months))!=len(plan.months):raise ValueError("월 비교 조건 오류")
        for m in plan.months:
            d=date.fromisoformat(m+"-01")
            if not plan.start<=d<plan.end_exclusive:raise ValueError("월 비교 범위 오류")
    return spec

def interpret(settings,question,permissions,previous=None):
    catalog={k:v for k,v in CATALOG.items() if v["permission"] in permissions}
    today=datetime.now(reporting.KST).date()
    prompt="한국어 CRM 조회 요청을 JSON 객체 하나로 변환. SQL 또는 설명문 금지. 지원되지 않는 요청은 {\"unsupported\":true} 반환. 오늘 한국시간 "+str(today)+". 최근 N개월 월별은 당월 포함 N개 달력월, 당월은 오늘까지. 종료일 미포함. 비교는 해당 월 범위와 month 그룹. 비연속 월 비교(7월과 9월)는 months=[\"2026-07\",\"2026-09\"] 형태로 요청 월만 지정하되 연도는 질문에 맞춤. 고객 신규 등록과 미이용, 비접속, 미처리 상담은 서로 다른 지표이며 지원되지 않으면 unsupported 반환. 미래 일정은 요청 시 가능. 이름이나 연락처 등 개인 조회는 지원하지 않음. 이전 명세는 후속 질문일 때만 사용. 필터는 실제 사용자가 지정한 경우만. JSON 스키마: "+json.dumps(Plan.model_json_schema(),ensure_ascii=False)+"\n데이터 사전: "+json.dumps(catalog,ensure_ascii=False)+"\n이전 명세: "+json.dumps(previous,ensure_ascii=False,default=str)+"\n질문: "+json.dumps(question,ensure_ascii=False)
    provider,model,key=customer_context.provider_config(settings)
    with httpx.Client(timeout=httpx.Timeout(15,connect=5)) as client:
        if provider=="Gemini":
            config={"responseMimeType":"application/json","maxOutputTokens":2048}
            if model.startswith("gemini-3") and "flash" in model:config["thinkingConfig"]={"thinkingLevel":"LOW"}
            response=client.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",headers={"x-goog-api-key":key},json={"contents":[{"parts":[{"text":prompt}]}],"generationConfig":config})
            response.raise_for_status()
            raw=customer_context.gemini_answer(response.json())
        else:
            response=client.post("https://api.openai.com/v1/chat/completions",headers={"Authorization":"Bearer "+key},json={"model":model,"store":False,"response_format":{"type":"json_object"},"messages":[{"role":"user","content":prompt}]})
            response.raise_for_status()
            raw=response.json()["choices"][0]["message"]["content"]
    obj=json.loads(raw)
    if obj.get("unsupported"):raise ValueError("현재 지원하지 않는 조회입니다.")
    plan=Plan.model_validate(obj)
    validate(plan,permissions)
    return plan

def execute(db,plan,permissions,demo_mode):
    spec=validate(plan,permissions)
    params={"s":reporting.window(plan.start),"e":reporting.window(plan.end_exclusive),"lim":plan.limit+1}
    # All dataset sources expose a common timestamp and fixed dimension aliases.
    sources={
      "cash":"""SELECT p.paid_at ts, p.amount paid, 0 refunded, COALESCE(f.name,'미연결') facility, COALESCE(f.category,'unknown') category, COALESCE(r.channel,'unknown') channel FROM payments p LEFT JOIN reservations r ON r.id=p.reservation_id LEFT JOIN facilities f ON f.id=r.facility_id WHERE p.paid_at>=:s AND p.paid_at<:e UNION ALL SELECT rf.refunded_at,0,rf.amount,COALESCE(f.name,'미연결'),COALESCE(f.category,'unknown'),COALESCE(r.channel,'unknown') FROM refunds rf JOIN payments p ON p.id=rf.payment_id LEFT JOIN reservations r ON r.id=p.reservation_id LEFT JOIN facilities f ON f.id=r.facility_id WHERE rf.refunded_at>=:s AND rf.refunded_at<:e""",
      "reservations":"SELECT r.start_at ts,f.name facility,f.category,r.channel,r.status FROM reservations r JOIN facilities f ON f.id=r.facility_id WHERE r.start_at>=:s AND r.start_at<:e",
      "customers":"SELECT created_at ts,first_channel channel,grade FROM customers WHERE status='active' AND created_at>=:s AND created_at<:e",
      "inquiries":"SELECT created_at ts,channel,status FROM conversations WHERE created_at>=:s AND created_at<:e",
      "tasks":"SELECT created_at ts,category,status,department FROM tasks WHERE created_at>=:s AND created_at<:e",
      "social":"SELECT (m.date::timestamp AT TIME ZONE 'Asia/Seoul') ts,a.platform channel,m.reach,m.views FROM social_daily_metrics m JOIN social_accounts a ON a.id=m.account_id WHERE m.date>=:sd AND m.date<:ed",
      "performances":"SELECT starts_at ts,status FROM performances WHERE starts_at>=:s AND starts_at<:e"
    }
    params.update(sd=plan.start,ed=plan.end_exclusive)
    dims={"month":"to_char(ts AT TIME ZONE 'Asia/Seoul','YYYY-MM')","day":"to_char(ts AT TIME ZONE 'Asia/Seoul','YYYY-MM-DD')",**{d:"COALESCE("+d+",'미지정')" for d in DIM_LABEL if d not in ("month","day")}}
    metrics={"paid":"SUM(paid)","refunded":"SUM(refunded)","net":"SUM(paid-refunded)","count":"COUNT(*)","reach":"SUM(reach)","views":"SUM(views)"}
    select=[dims[d]+" AS "+d for d in plan.dimensions]+[metrics[m]+" AS "+m for m in plan.metrics]
    where=[]
    for i,f in enumerate(plan.filters):
        where.append(dims[f.dimension]+" = :f"+str(i));params["f"+str(i)]=f.value
    if plan.months:
        keys=[]
        for i,m in enumerate(plan.months):
            k="month_filter"+str(i);params[k]=m;keys.append(":"+k)
        where.append(dims["month"]+" IN ("+",".join(keys)+")")
    group=" GROUP BY "+",".join(str(i+1) for i in range(len(plan.dimensions))) if plan.dimensions else ""
    order=(" ORDER BY "+plan.metrics[0]+(" DESC" if plan.sort=="value_desc" else " ASC")+" NULLS LAST") if plan.sort!="time_asc" else (" ORDER BY "+",".join(plan.dimensions) if plan.dimensions else "")
    sql="WITH source AS ("+sources[plan.dataset]+") SELECT "+",".join(select)+" FROM source"+(" WHERE "+" AND ".join(where) if where else "")+group+order+" LIMIT :lim"
    db.execute(text("SET LOCAL statement_timeout = '5s'"))
    raw=db.execute(text(sql),params).mappings().all()
    truncated=len(raw)>plan.limit
    rows=[{k:(int(v) if k in plan.metrics and v is not None else v) for k,v in r.items()} for r in raw[:plan.limit]]
    # Missing calendar buckets are unknown, not invented zeros.
    if plan.dimensions==["month"] and not truncated and plan.sort=="time_asc":
        from app.services.assistant_context import month_shift
        by={r["month"]:r for r in rows};d=plan.start.replace(day=1);rows=[]
        while d<plan.end_exclusive:
            key=d.strftime("%Y-%m")
            if not plan.months or key in plan.months:rows.append(by.get(key,{"month":key,**{m:None for m in plan.metrics}}))
            d=month_shift(d,1)
    columns=[{"key":d,"label":DIM_LABEL[d],"type":"dimension"} for d in plan.dimensions]+[{"key":m,"label":spec["metrics"][m],"type":"number","unit":"원" if plan.dataset=="cash" else "명" if plan.dataset=="customers" else "건"} for m in plan.metrics]
    period=str(plan.start)+" ~ "+str(plan.end_exclusive-timedelta(days=1))
    answer=period+" 조회 결과 · "+str(len(rows))+"행. "+("가상 데이터. " if demo_mode else "")+spec["description"]
    if truncated:answer+=" 표시 한도 초과: 일부 결과만 표시합니다."
    return {"answer":answer,"period":period,"basis":spec["description"],"mode":"검증된 조회 명세 · CRM SQL","plan":plan.model_dump(mode="json"),"result":{"columns":columns,"rows":rows,"view":plan.view,"truncated":truncated}}
