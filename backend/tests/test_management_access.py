def test_management_only(client,admin,marketer,counselor):
    from conftest import _login
    for headers in [marketer,counselor,_login(client,"ceo@rode.demo"),_login(client,"ops@rode.demo")]:
        me=client.get("/api/auth/me",headers=headers).json()
        assert not set(me["permissions"]) & {"dashboard.view","analytics.view","ai.use"}
        for path in ["/api/dashboard","/api/reports/briefing","/api/analytics","/api/ai/status"]:
            assert client.get(path,headers=headers).status_code==403,path
        assert client.post("/api/ai/ask",headers=headers,json={"question":"매출"}).status_code==403
        assert client.get("/api/tasks?mine=true",headers=headers).status_code==200
    for path in ["/api/dashboard","/api/reports/briefing","/api/analytics","/api/ai/status"]:
        assert client.get(path,headers=admin).status_code==200,path

def test_facility_finance_hidden(client,admin,counselor):
    path="/api/facility-insights?start=2026-12-01&end=2027-01-01"
    r=client.get(path,headers=counselor)
    assert r.status_code==200,r.text
    d=r.json()
    assert d["financial_visible"] is False
    assert all(f["paid"] is None and f["refunded"] is None and f["net"] is None and f["net_per_available_hour"] is None for f in d["facilities"])
    assert client.get(path,headers=admin).json()["financial_visible"] is True
