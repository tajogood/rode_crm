def test_user_management(client,admin,counselor):
    body={"name":"테스트 직원","email":"new.employee@example.test","password":"Long-test-password-123","role":"counselor","department":"운영"}
    assert client.post("/api/admin/users",headers=counselor,json=body).status_code==403
    r=client.post("/api/admin/users",headers=admin,json=body)
    assert r.status_code==200,r.text
    uid=r.json()["id"]
    login=client.post("/api/auth/login",json={"email":body["email"],"password":body["password"]})
    assert login.status_code==200,login.text
    h={"Authorization":"Bearer "+login.json()["access_token"]}
    assert client.post("/api/auth/logout",headers=h).status_code==200
    assert client.patch(f"/api/admin/users/{uid}",headers=admin,json={"is_active":False}).status_code==200
    assert client.get("/api/auth/me",headers=h).status_code==401
    assert client.get("/api/admin/login-logs",headers=admin).status_code==200
    assert client.get("/api/admin/login-logs",headers=counselor).status_code==403
    assert client.patch("/api/admin/roles/counselor",headers=admin,json={"permissions":["analytics.view"]}).status_code==400
