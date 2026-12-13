"""동적 세그먼트 규칙 엔진.

규칙 예시
{"match": "all", "conditions": [
    {"field": "types", "op": "contains", "value": "아티스트"},
    {"field": "last_visit_days", "op": ">=", "value": 365}
]}

허용된 필드/연산자만 SQL 로 변환하므로 임의 SQL 주입이 불가능하다.
"""
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import and_, exists, func, not_, or_, select
from sqlalchemy.sql import ColumnElement

from app.models import Conversation, Customer, CustomerTag, Facility, Reservation, Tag

ACTIVE_RES = ("confirmed", "completed")

FIELD_DEFS: dict[str, dict[str, Any]] = {
    "types": {"label": "고객 유형", "ops": ["contains"], "type": "lookup:customer_type"},
    "grade": {"label": "고객 등급", "ops": ["eq", "in"], "type": "enum", "options": ["VIP", "골드", "실버", "일반"]},
    "kind": {"label": "개인/단체", "ops": ["eq"], "type": "enum", "options": ["individual", "group"]},
    "instrument": {"label": "악기", "ops": ["eq"], "type": "text"},
    "region": {"label": "지역", "ops": ["eq"], "type": "text"},
    "first_channel": {"label": "최초 유입 채널", "ops": ["eq", "in"], "type": "lookup:channel"},
    "marketing_consent": {"label": "마케팅 수신 동의", "ops": ["eq"], "type": "bool"},
    "total_amount": {"label": "누적 이용금액(원)", "ops": [">=", "<="], "type": "number"},
    "reservation_count": {"label": "이용 횟수", "ops": [">=", "<=", "eq"], "type": "number"},
    "last_visit_days": {"label": "최근 이용 후 경과일", "ops": [">=", "<="], "type": "number"},
    "first_visit_days": {"label": "최초 이용 후 경과일", "ops": ["<="], "type": "number"},
    "used_category": {"label": "이용한 시설 유형", "ops": ["has", "not_has"], "type": "enum",
                      "options": ["hall", "practice", "room", "stay", "studio"]},
    "practice_count_180d": {"label": "최근 6개월 연습실 이용 횟수", "ops": [">="], "type": "number"},
    "distinct_categories": {"label": "이용 서비스 종류 수", "ops": [">="], "type": "number"},
    "has_conversation": {"label": "상담 이력", "ops": ["eq"], "type": "bool"},
    "tag": {"label": "태그", "ops": ["has"], "type": "text"},
}


class SegmentRuleError(ValueError):
    pass


def _cmp(col, op: str, value):
    if op == ">=":
        return col >= value
    if op == "<=":
        return col <= value
    if op == "eq":
        return col == value
    if op == "in":
        return col.in_(value if isinstance(value, list) else [value])
    raise SegmentRuleError(f"지원하지 않는 연산자: {op}")


def condition_to_sql(cond: dict, now: datetime | None = None) -> ColumnElement[bool]:
    now = now or datetime.now(timezone.utc)
    field, op, value = cond.get("field"), cond.get("op"), cond.get("value")
    if field not in FIELD_DEFS:
        raise SegmentRuleError(f"허용되지 않은 필드: {field}")
    if op not in FIELD_DEFS[field]["ops"]:
        raise SegmentRuleError(f"{field} 필드에 허용되지 않은 연산자: {op}")

    if field == "types":
        return Customer.types.any(value)
    if field in ("grade", "kind", "instrument", "region", "first_channel"):
        return _cmp(getattr(Customer, field), op, value)
    if field == "marketing_consent":
        return Customer.marketing_consent.is_(bool(value))
    if field in ("total_amount", "reservation_count"):
        return _cmp(getattr(Customer, field), op, float(value) if field == "total_amount" else int(value))
    if field == "last_visit_days":
        threshold = now - timedelta(days=int(value))
        if op == ">=":
            return and_(Customer.last_visit_at.is_not(None), Customer.last_visit_at <= threshold)
        return Customer.last_visit_at >= threshold
    if field == "first_visit_days":
        return Customer.first_visit_at >= now - timedelta(days=int(value))
    if field == "used_category":
        sub = exists().where(
            Reservation.customer_id == Customer.id,
            Reservation.status.in_(ACTIVE_RES),
            Reservation.facility_id == Facility.id,
            Facility.category == value,
        )
        return sub if op == "has" else not_(sub)
    if field == "practice_count_180d":
        cnt = (
            select(func.count(Reservation.id))
            .join(Facility, Facility.id == Reservation.facility_id)
            .where(
                Reservation.customer_id == Customer.id,
                Facility.category == "practice",
                Reservation.status.in_(ACTIVE_RES),
                Reservation.start_at >= now - timedelta(days=180),
            )
            .scalar_subquery()
        )
        return cnt >= int(value)
    if field == "distinct_categories":
        cnt = (
            select(func.count(func.distinct(Facility.category)))
            .select_from(Reservation)
            .join(Facility, Facility.id == Reservation.facility_id)
            .where(Reservation.customer_id == Customer.id, Reservation.status.in_(ACTIVE_RES))
            .scalar_subquery()
        )
        return cnt >= int(value)
    if field == "has_conversation":
        sub = exists().where(Conversation.customer_id == Customer.id)
        return sub if value else not_(sub)
    if field == "tag":
        return exists().where(CustomerTag.customer_id == Customer.id, CustomerTag.tag_id == Tag.id, Tag.name == value)
    raise SegmentRuleError(field)


def rules_to_sql(rules: dict, now: datetime | None = None) -> ColumnElement[bool]:
    conds = rules.get("conditions") or []
    if not conds:
        raise SegmentRuleError("조건을 1개 이상 입력하세요.")
    parts = [condition_to_sql(c, now) for c in conds]
    combined = and_(*parts) if rules.get("match", "all") == "all" else or_(*parts)
    return and_(Customer.status == "active", combined)


SYSTEM_SEGMENTS: list[dict] = [
    {"name": "신규 고객", "description": "최근 90일 내 첫 이용", "rules": {"match": "all", "conditions": [{"field": "first_visit_days", "op": "<=", "value": 90}]}},
    {"name": "재방문 고객", "description": "2회 이상 이용", "rules": {"match": "all", "conditions": [{"field": "reservation_count", "op": ">=", "value": 2}]}},
    {"name": "우수 고객", "description": "VIP·골드 등급", "rules": {"match": "all", "conditions": [{"field": "grade", "op": "in", "value": ["VIP", "골드"]}]}},
    {"name": "장기 미방문 고객", "description": "최근 1년간 이용 없음", "rules": {"match": "all", "conditions": [{"field": "last_visit_days", "op": ">=", "value": 365}]}},
    {"name": "공연장 대관 고객", "description": "콘서트홀·체임버홀 대관 이력", "rules": {"match": "all", "conditions": [{"field": "used_category", "op": "has", "value": "hall"}]}},
    {"name": "연습실 정기 이용 고객", "description": "최근 6개월 연습실 10회 이상", "rules": {"match": "all", "conditions": [{"field": "practice_count_180d", "op": ">=", "value": 10}]}},
    {"name": "복수 서비스 이용 고객", "description": "2종 이상 시설·서비스 이용", "rules": {"match": "all", "conditions": [{"field": "distinct_categories", "op": ">=", "value": 2}]}},
    {"name": "녹음·녹화 잠재 고객", "description": "아티스트 중 녹음·녹화 미이용", "rules": {"match": "all", "conditions": [{"field": "types", "op": "contains", "value": "아티스트"}, {"field": "used_category", "op": "not_has", "value": "studio"}]}},
    {"name": "피아노 전공 고객", "description": "악기: 피아노", "rules": {"match": "all", "conditions": [{"field": "instrument", "op": "eq", "value": "피아노"}]}},
    {"name": "SNS 유입 잠재 고객", "description": "인스타그램·블로그 유입, 이용 이력 없음", "rules": {"match": "all", "conditions": [{"field": "first_channel", "op": "in", "value": ["instagram", "naver_blog"]}, {"field": "reservation_count", "op": "eq", "value": 0}]}},
    {"name": "상담 후 미예약 고객", "description": "상담 이력은 있으나 이용 이력 없음", "rules": {"match": "all", "conditions": [{"field": "has_conversation", "op": "eq", "value": True}, {"field": "reservation_count", "op": "eq", "value": 0}]}},
    {"name": "마케팅 수신 동의 고객", "description": "마케팅 정보 수신 동의", "rules": {"match": "all", "conditions": [{"field": "marketing_consent", "op": "eq", "value": True}]}},
]
