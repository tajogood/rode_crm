from app.services import analytics_plan
from datetime import date
import pytest

def test_plan_validation():
    p=analytics_plan.Plan(dataset="cash",metrics=["net"],dimensions=["month"],start=date(2026,8,1),end_exclusive=date(2026,12,16))
    assert analytics_plan.validate(p,{"analytics.view"})
    with pytest.raises(ValueError):analytics_plan.validate(p,set())
    with pytest.raises(ValueError):analytics_plan.validate(p.model_copy(update={"dimensions":["month; DROP TABLE customers"]}),{"analytics.view"})

def test_structured_monthly(client,admin,monkeypatch):
    from app.services import customer_context
    monkeypatch.setattr(customer_context,"enabled",lambda s:True)
    monkeypatch.setattr(analytics_plan,"interpret",lambda *a:analytics_plan.Plan(dataset="cash",metrics=["paid","refunded","net"],dimensions=["month"],start=date(2026,8,1),end_exclusive=date(2026,12,16)))
    r=client.post("/api/ai/ask",headers=admin,json={"question":"다섯 달 매출","structured":True})
    assert r.status_code==200,r.text
    d=r.json()
    assert len(d["result"]["rows"])==5
    for row in d["result"]["rows"]:
        if row["net"] is not None:assert row["net"]==row["paid"]-row["refunded"]

def test_ai_default_no_silent_fallback(client,admin,monkeypatch):
    from app.services import customer_context,assistant_context
    monkeypatch.setattr(customer_context,"enabled",lambda s:False)
    def fail(*a,**k):raise AssertionError("must not use rule fallback")
    monkeypatch.setattr(assistant_context,"build",fail)
    r=client.post("/api/ai/ask",headers=admin,json={"question":"11월 매출은?"})
    assert r.status_code==503,r.text

def test_ai_default_calls_planner(client,admin,monkeypatch):
    from app.services import customer_context
    monkeypatch.setattr(customer_context,"enabled",lambda s:True)
    calls=[]
    def interpret(settings,question,permissions,previous):
        calls.append(question)
        return analytics_plan.Plan(dataset="cash",metrics=["net"],dimensions=["month"],start=date(2026,11,1),end_exclusive=date(2026,12,1))
    monkeypatch.setattr(analytics_plan,"interpret",interpret)
    r=client.post("/api/ai/ask",headers=admin,json={"question":"11월 매출은?"})
    assert r.status_code==200,r.text
    assert calls==["11월 매출은?"]
    assert r.json()["result"]["rows"]
