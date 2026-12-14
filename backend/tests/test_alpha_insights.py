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


def test_partial_day_capacity():
    s=datetime(2026,12,14,9,30,tzinfo=timezone.utc)
    e=s+timedelta(hours=1)
    f=[{"id":1,"name":"Hall","category":"hall","open_hour":9,"close_hour":11}]
    data=calculate(f,[{"facility_id":1,"start_at":s,"end_at":e}],[],{},s,e)
    assert data["facilities"][0]["available_hours"]==1
    assert data["facilities"][0]["rate"]==100

def test_gpt_provider_mock(monkeypatch):
    from types import SimpleNamespace
    from app.services import customer_context
    settings=SimpleNamespace(llm_provider="openai",llm_api_key="test-only",llm_model="test-model",
                             demo_mode=False,llm_allow_customer_data=False)
    assert not customer_context.enabled(settings)
    settings.demo_mode=True
    assert customer_context.enabled(settings)
    import httpx
    def handle(req):
        import json
        body=json.loads(req.content)
        assert body["model"]=="test-model"
        assert body["store"] is False
        assert '"schema_version": 1' in body["messages"][0]["content"]
        return httpx.Response(200,json={"choices":[{"message":{"content":"검토용 추천"}}]})
    real_client=httpx.Client
    monkeypatch.setattr(customer_context.httpx,"Client",lambda **kw:real_client(transport=httpx.MockTransport(handle),**kw))
    assert customer_context.recommend(settings,{"schema_version":1})=="검토용 추천"


def test_gemini_provider_mock(monkeypatch):
    from types import SimpleNamespace
    import httpx
    import json
    from app.services import customer_context
    settings = SimpleNamespace(llm_provider="gemini", gemini_api_key="gen-lang-client-example",
                               gemini_model="gemini-3.8-flash", demo_mode=True, llm_allow_customer_data=False)
    assert not customer_context.enabled(settings)
    settings.gemini_api_key = "mock-api-key"
    assert customer_context.enabled(settings)
    def handle(req):
        assert str(req.url) == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"
        assert req.headers["x-goog-api-key"] == "mock-api-key"
        assert '"schema_version": 1' in json.loads(req.content)["contents"][0]["parts"][0]["text"]
        return httpx.Response(200, json={"candidates":[{"finishReason":"STOP","content":{"parts":[
            {"thought":True,"text":"internal"},{"text":"검토용 Gemini 추천"}]}}]})
    real_client = httpx.Client
    monkeypatch.setattr(customer_context.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handle), **kw))
    assert customer_context.recommend(settings, {"schema_version":1}) == "검토용 Gemini 추천"
    settings.demo_mode = False
    assert not customer_context.enabled(settings)


def test_gemini_truncated_response_shows_warning():
    from app.services.customer_context import gemini_answer
    answer = gemini_answer({"candidates":[{"finishReason":"MAX_TOKENS",
        "content":{"parts":[{"thought":True,"text":"private"},{"text":"추천 일부"}]}}]})
    assert "미완성 응답" in answer
    assert "추천 일부" in answer
    assert "private" not in answer

def test_gemini_empty_and_blocked_response():
    import pytest
    from app.services.customer_context import gemini_answer, AIResponseError
    with pytest.raises(AIResponseError, match="토큰 한도"):
        gemini_answer({"candidates":[{"finishReason":"MAX_TOKENS","content":{"parts":[{"thought":True,"text":"private"}]}}]})
    with pytest.raises(AIResponseError, match="입력을 차단"):
        gemini_answer({"promptFeedback":{"blockReason":"SAFETY"}})
    with pytest.raises(AIResponseError, match="본문이 비어"):
        gemini_answer({"candidates":[{"finishReason":"STOP","content":{"parts":[{"thought":True,"text":"private"}]}}]})
    with pytest.raises(AIResponseError, match="안전"):
        gemini_answer({"candidates":[{"finishReason":"SAFETY","content":{"parts":[{"text":"not shown"}]}}]})

def test_gemini_api_error_diagnostics(client, admin, monkeypatch):
    import httpx
    from app.services import customer_context
    monkeypatch.setattr(customer_context, "enabled", lambda settings: True)
    cid=client.get("/api/customers?size=1",headers=admin).json()["items"][0]["id"]
    url=f"/api/customers/{cid}/recommendation"
    def timeout(*args):
        raise httpx.ReadTimeout("test timeout")
    monkeypatch.setattr(customer_context,"recommend",timeout)
    r=client.post(url,headers=admin)
    assert r.status_code==504 and "90초" in r.json()["detail"]
    def empty(*args):
        raise customer_context.AIResponseError("Gemini 호출은 성공했지만 추천 본문이 비어 있습니다.")
    monkeypatch.setattr(customer_context,"recommend",empty)
    r=client.post(url,headers=admin)
    assert r.status_code==502 and "본문이 비어" in r.json()["detail"]
