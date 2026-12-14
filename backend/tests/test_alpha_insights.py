from datetime import datetime, timedelta, timezone
from app.services.facility_insights import slot_capacity, calculate
from app.services.customer_context import build_prompt

def test_overlapping_reservations_and_closures():
    s=datetime(2026,12,14,9,tzinfo=timezone.utc)
    m=lambda n:s+timedelta(minutes=n)
    a,u=slot_capacity([(m(-30),m(40)),(m(20),m(60))],[(m(15),m(30)),(m(25),m(45))],s,m(60))
    assert (a,u)==(30,30)

def test_capacity_and_receipts():
    s=datetime(2026,12,14,tzinfo=timezone.utc)
    e=s+timedelta(days=1)
    f=[{"id":1,"name":"Hall","category":"hall","open_hour":9,"close_hour":11},
       {"id":2,"name":"Stay","category":"stay","open_hour":0,"close_hour":24}]
    r=[{"facility_id":1,"start_at":s+timedelta(hours=8,minutes=30),"end_at":s+timedelta(hours=10)}]
    data=calculate(f,r,[],{1:{"paid":10000,"refunded":2000}},s,e)
    assert data["facilities"][0]["rate"]==50
    assert data["facilities"][0]["net_per_available_hour"]==4000
    assert data["facilities"][1]["rate"] is None
    assert data["facilities"][1]["net"] is None
    assert next(c for c in data["heatmap"] if c["dow"]==1 and c["hour"]==9)["rate"]==100

def test_context_prompt():
    assert '"schema_version": 1' in build_prompt({"schema_version":1})
    assert "추천을 보류" in build_prompt({})

def test_context_and_permissions(client, admin, counselor):
    rows=client.get("/api/customers?size=1",headers=admin).json()["items"]
    cid=rows[0]["id"]
    url=f"/api/customers/{cid}/recommendation-context"
    assert client.get(url,headers=counselor).status_code==403
    r=client.get(url,headers=admin)
    assert r.status_code==200,r.text
    d=r.json()
    assert "name" not in d["context"]["customer"]
    assert "phone" not in d["context"]["customer"]
    assert "email" not in d["context"]["customer"]
    assert d["context"]["demo_mode"] is True

def test_facility_endpoint(client, admin):
    r=client.get("/api/facility-insights?start=2026-12-01&end=2027-01-01&category=practice",headers=admin)
    assert r.status_code==200,r.text
    data=r.json()
    assert all(f["category"]=="practice" for f in data["facilities"])
    assert all(c["rate"] is None or 0<=c["rate"]<=100 for c in data["heatmap"])
    assert client.get("/api/facility-insights?start=2026-01-01&end=2027-01-01",headers=admin).status_code==400
