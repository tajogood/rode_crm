
def test_task_workflow(client,admin):
    d=client.get("/api/tasks/directory",headers=admin).json()
    assert "cleaning" in d["categories"]
    u=d["staff"][0]
    r=client.post("/api/tasks",headers=admin,json={"title":"청소 점검","category":"cleaning","department":u["department"] or None,"assignee_id":u["id"],"start_at":"2026-12-14T09:00:00+09:00","due_at":"2026-12-14T10:00:00+09:00"})
    assert r.status_code==200,r.text
    t=r.json()
    assert t["assignee"]["id"]==u["id"] and t["category"]=="cleaning"
    r=client.post("/api/tasks",headers=admin,json={"title":"미배정"})
    assert r.status_code==200 and r.json()["assignee"] is None
    assert client.post("/api/tasks",headers=admin,json={"title":"잘못된 마감","start_at":"2026-12-15T09:00:00+09:00","due_at":"2026-12-14T09:00:00+09:00"}).status_code==400
    assert client.post("/api/tasks",headers=admin,json={"title":"잘못된 담당자","assignee_id":999999}).status_code==400
    assert client.patch("/api/tasks/"+str(t["id"]),headers=admin,json={"status":"done"}).json()["completed_at"]
    assert client.patch("/api/tasks/"+str(t["id"]),headers=admin,json={"status":"todo"}).json()["completed_at"] is None
    s=client.get("/api/tasks/suggest?category=cleaning",headers=admin)
    assert s.status_code==200
    assert all("open_tasks" in x and "similar_completed" in x for x in s.json()["candidates"])

def test_task_create_completed_and_department_history(client,admin):
    staff=client.get("/api/tasks/directory",headers=admin).json()["staff"]
    u=staff[0]
    r=client.post("/api/tasks",headers=admin,json={"title":"완료 기록","category":"facility","assignee_id":u["id"],"status":"done"})
    assert r.status_code==200,r.text
    assert r.json()["status"]=="done" and r.json()["completed_at"]
    suggested=client.get("/api/tasks/suggest?category=facility",headers=admin).json()
    if u["department"]:
        assert suggested["department"]==u["department"]
        assert suggested["basis"]=="동일 유형 완료 이력"


def test_personal_task_scope_uses_authenticated_employee(client,admin,counselor):
    me=client.get("/api/auth/me",headers=counselor).json()
    r=client.post("/api/tasks",headers=admin,json={"title":"개인 업무 조회 검증","assignee_id":me["id"]})
    assert r.status_code==200,r.text
    tid=r.json()["id"]
    own=client.get("/api/tasks?mine=true",headers=counselor).json()
    assert any(t["id"]==tid for t in own)
    assert all(t["assignee"]["id"]==me["id"] for t in own)
    everyone=client.get("/api/tasks",headers=counselor).json()
    assert any(t["id"]==tid for t in everyone)
    admin_own=client.get("/api/tasks?mine=true",headers=admin).json()
    assert not any(t["id"]==tid for t in admin_own)
