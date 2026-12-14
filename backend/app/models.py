"""RODE CRM 데이터 모델.

원칙
- 금액은 Numeric(14, 0) (원 단위, 부동소수점 금지)
- 시간은 timezone-aware UTC 로 저장하고 화면에서 Asia/Seoul 로 표시
- 외부에서 수집한 레코드는 (source, source_account, external_id) 고유키 + collected_at / source_updated_at 기록
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base

Money = Numeric(14, 0)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SourceMixin:
    """외부 시스템 출처 추적용 공통 컬럼."""

    source: Mapped[str] = mapped_column(String(40), default="crm")  # crm | homepage | naver_booking | csv_import ...
    source_account: Mapped[str] = mapped_column(String(80), default="default")
    external_id: Mapped[str | None] = mapped_column(String(120))
    source_url: Mapped[str | None] = mapped_column(String(500))
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    import_job_id: Mapped[int | None] = mapped_column(ForeignKey("import_jobs.id", ondelete="SET NULL"))


# ---------------------------------------------------------------- 사용자/조직
class Organization(Base, TimestampMixin):
    __tablename__ = "organizations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(60), unique=True)


class Role(Base):
    __tablename__ = "roles"
    code: Mapped[str] = mapped_column(String(40), primary_key=True)  # executive, ops_manager, marketing, counselor, admin
    name: Mapped[str] = mapped_column(String(60))
    permissions: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)


class User(Base, TimestampMixin):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    email: Mapped[str] = mapped_column(String(160), unique=True)
    name: Mapped[str] = mapped_column(String(60))
    password_hash: Mapped[str] = mapped_column(String(200))
    role_code: Mapped[str] = mapped_column(ForeignKey("roles.code"))
    department: Mapped[str | None] = mapped_column(String(80))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    role: Mapped[Role] = relationship(lazy="joined")


# ---------------------------------------------------------------- 시설/서비스
class Facility(Base, TimestampMixin):
    __tablename__ = "facilities"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(40))  # hall, practice, room, stay, studio
    capacity: Mapped[int | None] = mapped_column(Integer)
    hourly_rate: Mapped[Decimal] = mapped_column(Money, default=0)
    open_hour: Mapped[int] = mapped_column(Integer, default=9)
    close_hour: Mapped[int] = mapped_column(Integer, default=22)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    booking_url: Mapped[str | None] = mapped_column(String(500))


class FacilityClosure(Base):
    __tablename__ = "facility_closures"
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id", ondelete="CASCADE"))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(String(200))


class Service(Base):
    __tablename__ = "services"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(40))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class LookupValue(Base):
    """관리자가 추가/변경 가능한 코드값 (고객 유형, 유입 채널, 상담 분류 등)."""

    __tablename__ = "lookup_values"
    __table_args__ = (UniqueConstraint("group", "code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    group: Mapped[str] = mapped_column(String(40))
    code: Mapped[str] = mapped_column(String(60))
    label: Mapped[str] = mapped_column(String(80))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


# ---------------------------------------------------------------- 고객
class Tag(Base):
    __tablename__ = "tags"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    color: Mapped[str] = mapped_column(String(20), default="gold")


class CustomerTag(Base):
    __tablename__ = "customer_tags"
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), primary_key=True)
    tag_id: Mapped[int] = mapped_column(ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True)


class Customer(Base, TimestampMixin):
    __tablename__ = "customers"
    __table_args__ = (
        Index("ix_customers_phone_norm", "phone_normalized"),
        Index("ix_customers_email_norm", "email_normalized"),
        Index("ix_customers_status", "status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    crm_no: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(80), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="individual")  # individual | group
    types: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    phone: Mapped[str | None] = mapped_column(String(40))
    phone_normalized: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(160))
    email_normalized: Mapped[str | None] = mapped_column(String(160))
    country: Mapped[str | None] = mapped_column(String(40))
    region: Mapped[str | None] = mapped_column(String(40))
    organization_name: Mapped[str | None] = mapped_column(String(120))
    major: Mapped[str | None] = mapped_column(String(60))
    instrument: Mapped[str | None] = mapped_column(String(40))
    job: Mapped[str | None] = mapped_column(String(60))
    first_channel: Mapped[str | None] = mapped_column(String(40))
    first_visit_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_visit_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    owner_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    grade: Mapped[str] = mapped_column(String(20), default="일반")  # VIP | 골드 | 실버 | 일반
    interests: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    marketing_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    source_system: Mapped[str] = mapped_column(String(40), default="crm")
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | merged | deleted
    merged_into_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    import_job_id: Mapped[int | None] = mapped_column(ForeignKey("import_jobs.id", ondelete="SET NULL"))
    # 집계 캐시 (원본: reservations/payments/refunds, services.stats.recalc_customer_stats 로 재계산)
    total_amount: Mapped[Decimal] = mapped_column(Money, default=0)
    reservation_count: Mapped[int] = mapped_column(Integer, default=0)

    tags: Mapped[list[Tag]] = relationship(secondary="customer_tags", lazy="selectin")
    external_ids: Mapped[list[CustomerExternalId]] = relationship(back_populates="customer", lazy="selectin")
    owner: Mapped[User | None] = relationship(foreign_keys=[owner_user_id])


class CustomerExternalId(Base):
    __tablename__ = "customer_external_ids"
    __table_args__ = (UniqueConstraint("source", "account", "external_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(40))
    account: Mapped[str] = mapped_column(String(80), default="default")
    external_id: Mapped[str] = mapped_column(String(120))
    verified: Mapped[bool] = mapped_column(Boolean, default=True)
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    customer: Mapped[Customer] = relationship(back_populates="external_ids")


class CustomerRelationship(Base):
    __tablename__ = "customer_relationships"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"))
    related_customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"))
    relation: Mapped[str] = mapped_column(String(40))  # member_of, contact_of, parent_of


class CustomerConsent(Base):
    __tablename__ = "customer_consents"
    __table_args__ = (UniqueConstraint("customer_id", "channel"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"))
    channel: Mapped[str] = mapped_column(String(20))  # email | sms | kakao
    granted: Mapped[bool] = mapped_column(Boolean, default=False)
    granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(40), default="homepage")


class CustomerActivity(Base):
    __tablename__ = "customer_activities"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    kind: Mapped[str] = mapped_column(String(40))  # campaign, merge, consent, import, profile
    title: Mapped[str] = mapped_column(String(200))
    detail: Mapped[str | None] = mapped_column(Text)
    source_system: Mapped[str] = mapped_column(String(40), default="crm")
    source_record_id: Mapped[str | None] = mapped_column(String(120))


class CustomerNote(Base):
    __tablename__ = "customer_notes"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    author: Mapped[User | None] = relationship()


class CustomerMergeHistory(Base):
    __tablename__ = "customer_merge_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    primary_customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    merged_customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    mode: Mapped[str] = mapped_column(String(20))  # auto | manual
    reason: Mapped[str] = mapped_column(String(200))
    snapshot: Mapped[dict] = mapped_column(JSON)
    merged_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    merged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    undone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CustomerSegment(Base, TimestampMixin):
    __tablename__ = "customer_segments"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(20), default="dynamic")  # system | dynamic | manual
    rules: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class SegmentMember(Base):
    __tablename__ = "segment_members"
    segment_id: Mapped[int] = mapped_column(ForeignKey("customer_segments.id", ondelete="CASCADE"), primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), primary_key=True)


# ---------------------------------------------------------------- 예약/결제 (원본: 기존 예약 시스템, CRM 은 조회·분석만)
class Reservation(Base, SourceMixin):
    __tablename__ = "reservations"
    __table_args__ = (
        UniqueConstraint("source", "source_account", "external_id", name="uq_reservation_source"),
        Index("ix_reservations_start", "start_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), index=True)
    service_id: Mapped[int | None] = mapped_column(ForeignKey("services.id"))
    reservation_type: Mapped[str] = mapped_column(String(30))  # rental, practice, stay, recording, lesson
    status: Mapped[str] = mapped_column(String(20))  # requested, confirmed, completed, cancelled, no_show
    channel: Mapped[str] = mapped_column(String(30))  # homepage, naver, phone, visit, email
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    amount: Mapped[Decimal] = mapped_column(Money, default=0)  # 예약금액 (결제액과 구분)
    request_note: Mapped[str | None] = mapped_column(Text)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    customer: Mapped[Customer | None] = relationship()
    facility: Mapped[Facility] = relationship(lazy="joined")


class ReservationStatusHistory(Base):
    __tablename__ = "reservation_status_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    reservation_id: Mapped[int] = mapped_column(ForeignKey("reservations.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Contract(Base, SourceMixin):
    __tablename__ = "contracts"
    id: Mapped[int] = mapped_column(primary_key=True)
    reservation_id: Mapped[int] = mapped_column(ForeignKey("reservations.id", ondelete="CASCADE"))
    contract_amount: Mapped[Decimal] = mapped_column(Money)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Payment(Base, SourceMixin):
    __tablename__ = "payments"
    __table_args__ = (UniqueConstraint("source", "source_account", "external_id", name="uq_payment_source"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    reservation_id: Mapped[int | None] = mapped_column(ForeignKey("reservations.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    method: Mapped[str] = mapped_column(String(30))  # card, transfer, naverpay, giftcard
    status: Mapped[str] = mapped_column(String(20), default="paid")


class Refund(Base, SourceMixin):
    __tablename__ = "refunds"
    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[int] = mapped_column(ForeignKey("payments.id", ondelete="CASCADE"), index=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    refunded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str | None] = mapped_column(String(200))


# ---------------------------------------------------------------- 공연
class Performance(Base, SourceMixin):
    __tablename__ = "performances"
    __table_args__ = (UniqueConstraint("source", "source_account", "external_id", name="uq_performance_source"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    perf_type: Mapped[str] = mapped_column(String(30))  # 자체기획, 대관공연, 마스터클래스, 콩쿠르
    genre: Mapped[str | None] = mapped_column(String(40))
    facility_id: Mapped[int | None] = mapped_column(ForeignKey("facilities.id"))
    artists: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    organizer: Mapped[str | None] = mapped_column(String(120))
    rental_customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    detail_url: Mapped[str | None] = mapped_column(String(500))
    ticket_url: Mapped[str | None] = mapped_column(String(500))
    poster_theme: Mapped[str | None] = mapped_column(String(20))
    tickets_sold: Mapped[int | None] = mapped_column(Integer)  # 확보 가능한 경우만
    seats: Mapped[int | None] = mapped_column(Integer)

    facility: Mapped[Facility | None] = relationship(lazy="joined")


# ---------------------------------------------------------------- 상담
class Conversation(Base, SourceMixin):
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conv_status", "status"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    channel: Mapped[str] = mapped_column(String(30))  # homepage, instagram_dm, instagram_comment, kakao, email, phone, visit
    status: Mapped[str] = mapped_column(String(30), default="new")
    priority: Mapped[str] = mapped_column(String(10), default="normal")  # low normal high urgent
    category: Mapped[str] = mapped_column(String(40))
    subject: Mapped[str] = mapped_column(String(200))
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    external_profile: Mapped[str | None] = mapped_column(String(120))  # 고객과 연결되지 않은 SNS 문의자
    reservation_id: Mapped[int | None] = mapped_column(ForeignKey("reservations.id"))
    performance_id: Mapped[int | None] = mapped_column(ForeignKey("performances.id"))
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_message_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    customer: Mapped[Customer | None] = relationship()
    assignee: Mapped[User | None] = relationship()


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    direction: Mapped[str] = mapped_column(String(10))  # in | out | note
    sender: Mapped[str] = mapped_column(String(80))
    body: Mapped[str] = mapped_column(Text)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# ---------------------------------------------------------------- SNS
class SocialAccount(Base):
    __tablename__ = "social_accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    platform: Mapped[str] = mapped_column(String(30))  # instagram, naver_blog, kakao_channel, youtube
    handle: Mapped[str] = mapped_column(String(120))
    display_name: Mapped[str] = mapped_column(String(120))
    url: Mapped[str | None] = mapped_column(String(300))
    integration_code: Mapped[str | None] = mapped_column(String(40))


class SocialPost(Base, SourceMixin):
    __tablename__ = "social_posts"
    __table_args__ = (UniqueConstraint("source", "source_account", "external_id", name="uq_social_post_source"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("social_accounts.id"), index=True)
    post_type: Mapped[str] = mapped_column(String(20))  # post, reel, carousel, blog, video, short, message
    title: Mapped[str] = mapped_column(String(300))
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    thumbnail_theme: Mapped[str | None] = mapped_column(String(20))
    performance_id: Mapped[int | None] = mapped_column(ForeignKey("performances.id"))
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id"))
    content_tags: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    # 플랫폼 공식 지표 (플랫폼마다 정의가 다르므로 채널 간 단순 합산 금지)
    views: Mapped[int | None] = mapped_column(Integer)
    reach: Mapped[int | None] = mapped_column(Integer)
    likes: Mapped[int | None] = mapped_column(Integer)
    comments: Mapped[int | None] = mapped_column(Integer)
    saves: Mapped[int | None] = mapped_column(Integer)
    shares: Mapped[int | None] = mapped_column(Integer)

    account: Mapped[SocialAccount] = relationship(lazy="joined")


class SocialDailyMetric(Base):
    __tablename__ = "social_daily_metrics"
    __table_args__ = (UniqueConstraint("account_id", "date"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("social_accounts.id"))
    date: Mapped[date] = mapped_column(Date)
    followers: Mapped[int | None] = mapped_column(Integer)
    reach: Mapped[int | None] = mapped_column(Integer)
    views: Mapped[int | None] = mapped_column(Integer)
    profile_visits: Mapped[int | None] = mapped_column(Integer)
    website_clicks: Mapped[int | None] = mapped_column(Integer)


# ---------------------------------------------------------------- 마케팅
class Campaign(Base, TimestampMixin):
    __tablename__ = "campaigns"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    objective: Mapped[str] = mapped_column(String(60))
    channel: Mapped[str] = mapped_column(String(30))  # email, sms, kakao, instagram, blog
    segment_id: Mapped[int | None] = mapped_column(ForeignKey("customer_segments.id"))
    performance_id: Mapped[int | None] = mapped_column(ForeignKey("performances.id"))
    status: Mapped[str] = mapped_column(String(30), default="draft")  # draft, pending_approval, approved, scheduled, sent, done
    message: Mapped[str | None] = mapped_column(Text)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    audience_count: Mapped[int] = mapped_column(Integer, default=0)
    sent_count: Mapped[int] = mapped_column(Integer, default=0)
    click_count: Mapped[int] = mapped_column(Integer, default=0)
    inquiry_count: Mapped[int] = mapped_column(Integer, default=0)
    reservation_count: Mapped[int] = mapped_column(Integer, default=0)
    attributed_revenue: Mapped[Decimal] = mapped_column(Money, default=0)
    utm_campaign: Mapped[str | None] = mapped_column(String(80))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class TrackingLink(Base):
    __tablename__ = "tracking_links"
    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"))
    target_url: Mapped[str] = mapped_column(String(500))
    utm_source: Mapped[str] = mapped_column(String(60))
    utm_medium: Mapped[str] = mapped_column(String(60))
    utm_campaign: Mapped[str] = mapped_column(String(80))
    utm_content: Mapped[str | None] = mapped_column(String(80))
    full_url: Mapped[str] = mapped_column(String(900))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------------------------------------------------------------- 업무/알림/감사
class Task(Base, TimestampMixin):
    __tablename__ = "tasks"
    category: Mapped[str] = mapped_column(String(40), default="other", index=True, server_default="other")
    department: Mapped[str | None] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(Text)
    start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="todo")  # todo, in_progress, done
    priority: Mapped[str] = mapped_column(String(10), default="normal")
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    conversation_id: Mapped[int | None] = mapped_column(ForeignKey("conversations.id"))
    performance_id: Mapped[int | None] = mapped_column(ForeignKey("performances.id"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    assignee: Mapped[User | None] = relationship()
    customer: Mapped[Customer | None] = relationship()


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str | None] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(60))
    entity: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[str | None] = mapped_column(String(60))
    detail: Mapped[dict | None] = mapped_column(JSON)
    ip: Mapped[str | None] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    user: Mapped[User | None] = relationship()


# ---------------------------------------------------------------- 데이터 연동
class Integration(Base, TimestampMixin):
    __tablename__ = "integrations"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(40))
    method: Mapped[str] = mapped_column(String(40))  # rest_api, webhook, readonly_db, file, manual
    # Connected | Not Connected | Synchronizing | Partial Sync | Authentication Required | Error | Manual Import | Demo Mode
    status: Mapped[str] = mapped_column(String(40), default="Not Connected")
    auth_status: Mapped[str] = mapped_column(String(40), default="미설정")
    capabilities: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    sync_interval_minutes: Mapped[int] = mapped_column(Integer, default=60)
    auto_sync: Mapped[bool] = mapped_column(Boolean, default=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    record_count: Mapped[int] = mapped_column(Integer, default=0)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str | None] = mapped_column(Text)
    readiness: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)


class IntegrationCredential(Base):
    __tablename__ = "integration_credentials"
    id: Mapped[int] = mapped_column(primary_key=True)
    integration_id: Mapped[int] = mapped_column(ForeignKey("integrations.id", ondelete="CASCADE"), unique=True)
    encrypted_payload: Mapped[str] = mapped_column(Text)  # Fernet 암호화, 로그·API 응답에 원문 노출 금지
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SyncJob(Base):
    __tablename__ = "sync_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    integration_id: Mapped[int] = mapped_column(ForeignKey("integrations.id", ondelete="CASCADE"), index=True)
    trigger: Mapped[str] = mapped_column(String(20), default="manual")  # manual, schedule, webhook, initial
    status: Mapped[str] = mapped_column(String(20))  # running, success, partial, failed
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fetched: Mapped[int] = mapped_column(Integer, default=0)
    created: Mapped[int] = mapped_column(Integer, default=0)
    updated: Mapped[int] = mapped_column(Integer, default=0)
    skipped: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str | None] = mapped_column(Text)


class SyncLog(Base):
    __tablename__ = "sync_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("sync_jobs.id", ondelete="CASCADE"), index=True)
    level: Mapped[str] = mapped_column(String(10))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SyncCheckpoint(Base):
    __tablename__ = "sync_checkpoints"
    integration_id: Mapped[int] = mapped_column(ForeignKey("integrations.id", ondelete="CASCADE"), primary_key=True)
    resource: Mapped[str] = mapped_column(String(40), primary_key=True)
    cursor: Mapped[str | None] = mapped_column(String(200))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class QuarantinedRecord(Base):
    """유효성 검증에 실패한 외부 데이터 격리 보관."""

    __tablename__ = "quarantined_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    integration_id: Mapped[int] = mapped_column(ForeignKey("integrations.id", ondelete="CASCADE"))
    job_id: Mapped[int | None] = mapped_column(ForeignKey("sync_jobs.id", ondelete="SET NULL"))
    resource: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSON)
    error: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FieldMapping(Base, TimestampMixin):
    __tablename__ = "field_mappings"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    data_type: Mapped[str] = mapped_column(String(40))
    source_system: Mapped[str] = mapped_column(String(40), default="csv")
    mapping: Mapped[dict] = mapped_column(JSON)  # {"원본컬럼": "crm_field"}


class ImportJob(Base):
    __tablename__ = "import_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(200))
    file_hash: Mapped[str] = mapped_column(String(64), index=True)
    data_type: Mapped[str] = mapped_column(String(40))
    sheet: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default="uploaded")  # uploaded, validated, committed, rolled_back, cancelled
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    success_rows: Mapped[int] = mapped_column(Integer, default=0)
    error_rows: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_rows: Mapped[int] = mapped_column(Integer, default=0)
    mapping: Mapped[dict | None] = mapped_column(JSON)
    rows: Mapped[list | None] = mapped_column(JSON)  # 업로드 원본 (커밋 전 임시 보관, 커밋 후 삭제)
    headers: Mapped[list | None] = mapped_column(JSON)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rolled_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ImportError_(Base):
    __tablename__ = "import_errors"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("import_jobs.id", ondelete="CASCADE"), index=True)
    row_no: Mapped[int] = mapped_column(Integer)
    raw: Mapped[dict] = mapped_column(JSON)
    error: Mapped[str] = mapped_column(Text)


class ExternalRecordMapping(Base):
    __tablename__ = "external_record_mappings"
    __table_args__ = (UniqueConstraint("source", "account", "resource", "external_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(40))
    account: Mapped[str] = mapped_column(String(80), default="default")
    resource: Mapped[str] = mapped_column(String(40))
    external_id: Mapped[str] = mapped_column(String(120))
    entity_id: Mapped[int] = mapped_column(Integer)
    payload_hash: Mapped[str | None] = mapped_column(String(64))
    import_job_id: Mapped[int | None] = mapped_column(ForeignKey("import_jobs.id", ondelete="SET NULL"), index=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
