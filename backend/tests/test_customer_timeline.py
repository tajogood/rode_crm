from datetime import datetime, timedelta, timezone
from app.api.customers import reservation_timeline_group

def test_reservation_timeline_groups():
    n=datetime(2026,12,14,9,tzinfo=timezone.utc)
    before=n-timedelta(hours=2)
    after=n+timedelta(hours=2)
    assert reservation_timeline_group("confirmed",after,after+timedelta(hours=1),n)=="upcoming"
    assert reservation_timeline_group("requested",after,after+timedelta(hours=1),n)=="upcoming"
    assert reservation_timeline_group("confirmed",before,after,n)=="ongoing"
    assert reservation_timeline_group("confirmed",before,n,n)=="review"
    assert reservation_timeline_group("requested",before,after,n)=="review"
    assert reservation_timeline_group("completed",before,n,n)=="completed"
    assert reservation_timeline_group("cancelled",after,after+timedelta(hours=1),n)=="cancelled"
    assert reservation_timeline_group("no_show",before,n,n)=="cancelled"

def test_customer_timeline_metadata(client,admin,db):
    from sqlalchemy import text
    cid=db.execute(text("SELECT customer_id FROM reservations WHERE customer_id IS NOT NULL LIMIT 1")).scalar()
    r=client.get(f"/api/customers/{cid}",headers=admin)
    assert r.status_code==200,r.text
    activities=r.json()["timeline"]
    reservations=[t for t in activities if t["kind"]=="reservation"]
    assert reservations
    assert all(t["reservation_group"] in ("upcoming","ongoing","review","completed","cancelled") for t in reservations)
    assert all(t["activity_id"].startswith("reservation:") and t["scheduled_at"] and t["end_at"] for t in reservations)
    keys=[t["activity_id"] for t in activities]
    assert len(keys)==len(set(keys))
