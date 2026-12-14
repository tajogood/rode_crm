def test_no_login_data(client,admin):
    for structured in (True,False):
        r=client.post("/api/ai/ask",headers=admin,json={"question":"30일이상 비접속 회원은","structured":structured})
        assert r.status_code==200,r.text
        assert r.json()["route"]=="unsupported"
        assert "접속 기록" in r.json()["answer"]

def test_delayed_customer(client,admin):
    r=client.post("/api/ai/ask",headers=admin,json={"question":"30일이상 지연처리중인 고객은?"})
    assert r.status_code==200,r.text
    assert r.json()["route"]=="operational_local"
    assert "지연 일수" in r.json()["table"]["columns"]

def test_member_suffix(client,admin,db):
    from sqlalchemy import text
    name=db.execute(text("SELECT name FROM customers WHERE status='active' AND length(name) BETWEEN 2 AND 5 LIMIT 1")).scalar()
    r=client.post("/api/ai/ask",headers=admin,json={"question":name+" 회원정보","structured":False})
    assert r.status_code==200,r.text
    assert r.json()["route"]=="member_local"
