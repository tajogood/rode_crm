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
