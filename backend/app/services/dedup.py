"""고객 식별 및 중복 제거.

- 신뢰도 높은 식별정보(정규화 전화번호, 이메일, 확인된 외부 ID)로만 후보를 찾는다.
- 이름·닉네임만 같은 경우는 후보로 보지 않는다.
- 전화번호 + 이메일 모두 일치: 자동 병합 가능(auto). 하나만 일치: 관리자 승인 필요(manual).
- 병합 시 스냅샷을 남겨 취소(undo)할 수 있다.
"""
from datetime import datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import (
    Conversation,
    Customer,
    CustomerActivity,
    CustomerConsent,
    CustomerExternalId,
    CustomerMergeHistory,
    CustomerNote,
    CustomerTag,
    Payment,
    Reservation,
    Task,
)
from app.services.stats import recalc_customer_stats


def find_duplicate_candidates(db: Session, limit: int = 100) -> list[dict]:
    pairs: dict[tuple[int, int], set[str]] = {}
    for col, reason in ((Customer.phone_normalized, "phone"), (Customer.email_normalized, "email")):
        groups = db.execute(
            select(col, func.array_agg(Customer.id))
            .where(Customer.status == "active", col.is_not(None))
            .group_by(col)
            .having(func.count(Customer.id) > 1)
        ).all()
        for _, ids in groups:
            ids = sorted(ids)
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    pairs.setdefault((ids[i], ids[j]), set()).add(reason)
    result = []
    for (a, b), reasons in list(pairs.items())[:limit]:
        result.append(
            {
                "customer_ids": [a, b],
                "reasons": sorted(reasons),
                "mode": "auto" if {"phone", "email"} <= reasons else "manual",
                "confidence": "high" if {"phone", "email"} <= reasons else "medium",
            }
        )
    return result


MOVABLE = [
    (Reservation, Reservation.customer_id),
    (Payment, Payment.customer_id),
    (Conversation, Conversation.customer_id),
    (CustomerExternalId, CustomerExternalId.customer_id),
    (CustomerNote, CustomerNote.customer_id),
    (CustomerActivity, CustomerActivity.customer_id),
    (Task, Task.customer_id),
]


def merge_customers(db: Session, primary_id: int, secondary_id: int, mode: str, user_id: int | None,
                    reason: str = "") -> CustomerMergeHistory:
    if primary_id == secondary_id:
        raise ValueError("같은 고객은 병합할 수 없습니다.")
    primary = db.get(Customer, primary_id)
    secondary = db.get(Customer, secondary_id)
    if not primary or not secondary or primary.status != "active" or secondary.status != "active":
        raise ValueError("병합 가능한 활성 고객이 아닙니다.")

    snapshot: dict = {"moved": {}, "tags": [], "secondary": {
        "types": secondary.types, "interests": secondary.interests, "marketing_consent": secondary.marketing_consent,
    }, "primary_before": {"types": primary.types, "interests": primary.interests,
                          "phone": primary.phone, "email": primary.email,
                          "phone_normalized": primary.phone_normalized, "email_normalized": primary.email_normalized,
                          "marketing_consent": primary.marketing_consent}}
    for model, col in MOVABLE:
        ids = db.scalars(select(model.id).where(col == secondary_id)).all()
        snapshot["moved"][model.__tablename__] = list(ids)
        if ids:
            db.execute(update(model).where(model.id.in_(ids)).values({col.key: primary_id}))
    tag_ids = db.scalars(select(CustomerTag.tag_id).where(CustomerTag.customer_id == secondary_id)).all()
    existing = set(db.scalars(select(CustomerTag.tag_id).where(CustomerTag.customer_id == primary_id)).all())
    for t in tag_ids:
        if t not in existing:
            db.add(CustomerTag(customer_id=primary_id, tag_id=t))
            snapshot["tags"].append(t)

    primary.types = sorted(set(primary.types or []) | set(secondary.types or []))
    primary.interests = sorted(set(primary.interests or []) | set(secondary.interests or []))
    primary.phone = primary.phone or secondary.phone
    primary.phone_normalized = primary.phone_normalized or secondary.phone_normalized
    primary.email = primary.email or secondary.email
    primary.email_normalized = primary.email_normalized or secondary.email_normalized
    # 수신 동의는 보수적으로: 둘 다 동의한 경우에만 유지 (철회 이력이 있으면 철회 우선)
    primary.marketing_consent = bool(primary.marketing_consent and secondary.marketing_consent)
    secondary.status = "merged"
    secondary.merged_into_id = primary_id

    hist = CustomerMergeHistory(
        primary_customer_id=primary_id, merged_customer_id=secondary_id, mode=mode,
        reason=reason or "식별정보 일치", snapshot=snapshot, merged_by=user_id,
    )
    db.add(hist)
    db.add(CustomerActivity(customer_id=primary_id, kind="merge", title=f"고객 병합: {secondary.crm_no}",
                            detail=reason, source_system="crm"))
    db.flush()
    recalc_customer_stats(db, [primary_id, secondary_id])
    return hist


def undo_merge(db: Session, history_id: int) -> None:
    hist = db.get(CustomerMergeHistory, history_id)
    if not hist or hist.undone_at:
        raise ValueError("취소할 수 없는 병합 이력입니다.")
    snap = hist.snapshot
    sec_id, pri_id = hist.merged_customer_id, hist.primary_customer_id
    table_map = {m.__tablename__: (m, c) for m, c in MOVABLE}
    for table, ids in snap["moved"].items():
        model, col = table_map[table]
        if ids:
            db.execute(update(model).where(model.id.in_(ids)).values({col.key: sec_id}))
    for t in snap.get("tags", []):
        db.query(CustomerTag).filter_by(customer_id=pri_id, tag_id=t).delete()
    primary = db.get(Customer, pri_id)
    pb = snap["primary_before"]
    primary.types, primary.interests = pb["types"], pb["interests"]
    primary.marketing_consent = pb["marketing_consent"]
    primary.phone, primary.email = pb["phone"], pb["email"]
    if "phone_normalized" in pb:
        primary.phone_normalized = pb["phone_normalized"]
    if "email_normalized" in pb:
        primary.email_normalized = pb["email_normalized"]
    secondary = db.get(Customer, sec_id)
    secondary.status = "active"
    secondary.merged_into_id = None
    hist.undone_at = datetime.now(timezone.utc)
    db.flush()
    recalc_customer_stats(db, [pri_id, sec_id])


def revoke_consent(db: Session, customer: Customer, channel: str | None = None) -> None:
    """마케팅 수신 동의 철회. channel 이 없으면 전체 철회."""
    now = datetime.now(timezone.utc)
    q = db.query(CustomerConsent).filter_by(customer_id=customer.id)
    if channel:
        q = q.filter_by(channel=channel)
    for c in q.all():
        c.granted = False
        c.revoked_at = now
    db.flush()
    remaining = db.query(CustomerConsent).filter_by(customer_id=customer.id, granted=True).count()
    customer.marketing_consent = remaining > 0
    db.add(CustomerActivity(customer_id=customer.id, kind="consent", title="마케팅 수신 동의 철회",
                            detail=channel or "전체 채널", source_system="crm"))
