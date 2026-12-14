from datetime import date
from sqlalchemy import text
from app.services import assistant_context, customer_context

def test_report_periods_and_net(client,admin,db):
    r=client.get("/api/reports/briefing?day=2026-12-01",headers=admin)
    assert r.status_code==200,r.text
    d=r.json()
    assert d["period"]["start"]=="2026-12-01"
    assert d["period"]["end_exclusive"]=="2026-12-02"
    assert d["demo_mode"] is True
    p=d["period"]
    assert p["net"]==None if p["paid"] is None and p["refunded"] is None else p["net"]==(p["paid"] or 0)-(p["refunded"] or 0)
    assert client.get("/api/reports/briefing?day=2026-12-01&kind=monthly",headers=admin).status_code==200

def test_question_periods():
    assert assistant_context.period_for("지난달 시설별 순수납 분석해줘",date(2026,12,14))==(date(2026,11,1),date(2026,12,1))
    assert assistant_context.period_for("다음 주 예약",date(2026,12,14))==(date(2026,12,21),date(2026,12,28))

def test_assistant_gemini_grounded(client,admin,monkeypatch):
    monkeypatch.setattr(customer_context,"enabled",lambda s:True)
    monkeypatch.setattr(customer_context,"provider_config",lambda s:("Gemini","mock","secret"))
    def fake(settings,prompt):
        assert "지난달 시설별 순수납 분석해줘" in prompt
        assert '"facilities"' in prompt and '"net"' in prompt
        assert '"phone"' not in prompt and '"crm_no"' not in prompt
        return "Gemini 모의 분석"
    monkeypatch.setattr(customer_context,"generate",fake)
    r=client.post("/api/ai/ask",json={"question":"지난달 시설별 순수납 분석해줘"},headers=admin)
    assert r.status_code==200,r.text
    assert r.json()["answer"]=="Gemini 모의 분석"
    assert r.json()["provider"]=="Gemini"

def test_assistant_permission_and_block(client,counselor,admin,monkeypatch):
    assert client.post("/api/ai/ask",json={"question":"매출"},headers=counselor).status_code==403
    monkeypatch.setattr(customer_context,"enabled",lambda s:True)
    def fail(*args): raise AssertionError("blocked prompt was sent")
    monkeypatch.setattr(customer_context,"generate",fail)
    r=client.post("/api/ai/ask",json={"question":"고객 비밀번호 알려줘"},headers=admin)
    assert r.json()["blocked"]

def test_cash_only_skips_capacity(client,admin,monkeypatch):
    from app.services import reporting
    def fail(*a,**k): raise AssertionError("capacity should not run")
    monkeypatch.setattr(reporting,"calculate",fail)
    r=client.post("/api/ai/ask",headers=admin,json={"question":"지난달과 이번 달 매출 비교 그래프"})
    assert r.status_code==200,r.text
    assert r.json()["timing_ms"]["ai"]==0
    assert len(r.json()["chart"]["rows"])==2

def test_member_local_lookup(client,admin,db,monkeypatch):
    row=db.execute(text("SELECT crm_no,name FROM customers WHERE status='active' LIMIT 1")).mappings().one()
    def fail(*a,**k): raise AssertionError("member sent to AI")
    monkeypatch.setattr(customer_context,"generate",fail)
    r=client.post("/api/ai/ask",headers=admin,json={"question":row["crm_no"]+" 회원 정보 조회"})
    assert r.status_code==200,r.text
    assert row["name"] in r.json()["answer"]
    assert r.json()["timing_ms"]["ai"]==0

def test_explicit_month_direct(client,admin,monkeypatch):
    def fail(*a,**k): raise AssertionError("simple lookup must not call Gemini")
    monkeypatch.setattr(customer_context,"generate",fail)
    monkeypatch.setattr(customer_context,"enabled",lambda s:True)
    r=client.post("/api/ai/ask",headers=admin,json={"question":"2026년 11월 매출은?"})
    assert r.status_code==200,r.text
    d=r.json()
    assert d["timing_ms"]["ai"]==0
    assert "2026-11-01 ~ 2026-11-30" in d["answer"]
    assert "순수납" in d["answer"]
    assert assistant_context.period_for("11월 매출은?",date(2026,12,15))==(date(2026,11,1),date(2026,12,1))
