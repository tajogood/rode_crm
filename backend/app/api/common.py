from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.core.deps import has_perm
from app.core.security import mask_email, mask_phone
from app.models import Customer, User

KST = ZoneInfo("Asia/Seoul")
PERIODS = {"7d": 7, "30d": 30, "90d": 90, "12m": 365}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def period_window(period: str) -> tuple[datetime, datetime, datetime, int]:
    days = PERIODS.get(period, 30)
    end = now_utc()
    start = end - timedelta(days=days)
    return start, end, start - timedelta(days=days), days


def num(v) -> float | int | None:
    if v is None:
        return None
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    return v


def pct_change(cur, prev) -> float | None:
    if prev in (None, 0):
        return None
    return round((float(cur) - float(prev)) / float(prev) * 100, 1)


def customer_brief(c: Customer, user: User) -> dict:
    can_pii = has_perm(user, "pii.view")
    return {
        "id": c.id, "crm_no": c.crm_no, "name": c.name, "kind": c.kind, "types": c.types,
        "phone": c.phone if can_pii else mask_phone(c.phone),
        "email": c.email if can_pii else mask_email(c.email),
        "grade": c.grade, "instrument": c.instrument, "organization_name": c.organization_name,
        "region": c.region, "first_channel": c.first_channel, "marketing_consent": c.marketing_consent,
        "total_amount": num(c.total_amount), "reservation_count": c.reservation_count,
        "first_visit_at": c.first_visit_at, "last_visit_at": c.last_visit_at, "created_at": c.created_at,
        "source_system": c.source_system, "status": c.status,
        "tags": [{"id": t.id, "name": t.name, "color": t.color} for t in c.tags],
        "pii_masked": not can_pii,
    }
