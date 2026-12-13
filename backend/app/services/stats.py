from collections.abc import Iterable

from sqlalchemy import text
from sqlalchemy.orm import Session

GRADE_SQL = """
CASE
  WHEN total_amount >= 5000000 THEN 'VIP'
  WHEN total_amount >= 2000000 THEN '골드'
  WHEN total_amount >= 500000 THEN '실버'
  ELSE '일반'
END
"""


def recalc_customer_stats(db: Session, customer_ids: Iterable[int] | None = None) -> None:
    """원본(결제·환불·예약) 기준으로 고객 집계 캐시를 재계산한다.

    고객 누적 이용금액 = 결제액 합계 - 환불액 합계 (예약금액이 아니라 실제 수납 기준)
    따라서 sum(customers.total_amount) == sum(payments) - sum(refunds) 가 항상 성립한다.
    """
    where = ""
    params: dict = {}
    if customer_ids is not None:
        ids = list({i for i in customer_ids if i})
        if not ids:
            return
        where = "WHERE c.id = ANY(:ids)"
        params["ids"] = ids
    db.execute(
        text(
            f"""
            UPDATE customers c SET
              total_amount = COALESCE((SELECT SUM(p.amount) FROM payments p WHERE p.customer_id = c.id), 0)
                           - COALESCE((SELECT SUM(rf.amount) FROM refunds rf JOIN payments p ON p.id = rf.payment_id
                                       WHERE p.customer_id = c.id), 0),
              reservation_count = (SELECT COUNT(*) FROM reservations r WHERE r.customer_id = c.id
                                    AND r.status IN ('confirmed', 'completed')),
              last_visit_at = COALESCE((SELECT MAX(r.start_at) FROM reservations r WHERE r.customer_id = c.id
                                    AND r.status = 'completed'), c.last_visit_at),
              first_visit_at = COALESCE(LEAST(c.first_visit_at, (SELECT MIN(r.start_at) FROM reservations r
                                    WHERE r.customer_id = c.id AND r.status = 'completed')), c.first_visit_at)
            {where}
            """
        ),
        params,
    )
    db.execute(
        text(f"UPDATE customers c SET grade = {GRADE_SQL} {where}"),
        params,
    )
