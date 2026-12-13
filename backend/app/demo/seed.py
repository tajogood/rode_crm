"""Demo 데이터 생성기.

python -m app.demo.seed [--reset]

- 고객 3,000 / 예약 10,000 (최근 2년 + 향후 2개월) / 공연 300 / 상담 2,000 / SNS 500 / 캠페인 30
- 데이터 간 관계 일관성: 고객 누적 이용금액 합계 == 결제 합계 - 환불 합계
- 예약 취소·부분 환불·중복 고객·미응답 상담·휴면 고객·동기화 실패 로그 포함
- 모든 이름·연락처는 가상이며 이메일은 example 도메인을 사용한다.
"""
from __future__ import annotations

import argparse
import math
import random
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, insert, select, text
from sqlalchemy.orm import Session

from app.connectors.providers import REAL
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.security import ROLE_DEFINITIONS, hash_password
from app.demo import pools
from app.models import (
    Campaign,
    Conversation,
    Customer,
    CustomerConsent,
    CustomerExternalId,
    CustomerNote,
    CustomerSegment,
    CustomerTag,
    Facility,
    FacilityClosure,
    Integration,
    LookupValue,
    Message,
    Notification,
    Organization,
    Payment,
    Performance,
    Refund,
    Reservation,
    ReservationStatusHistory,
    Role,
    Service,
    SocialAccount,
    SocialDailyMetric,
    SocialPost,
    SyncJob,
    SyncLog,
    Tag,
    Task,
    TrackingLink,
    User,
)
from app.services.normalize import normalize_email, normalize_phone
from app.services.segments import SYSTEM_SEGMENTS
from app.services.stats import recalc_customer_stats

KST = ZoneInfo("Asia/Seoul")
UTC = timezone.utc

FACILITIES = [
    # code, name, category, capacity, hourly, open, close
    ("concert_hall", "콘서트홀", "hall", 400, 300000, 9, 22),
    ("chamber_hall", "체임버홀", "hall", 150, 150000, 9, 22),
    ("orchestra_room", "오케스트라실", "room", 80, 80000, 9, 22),
    *[(f"lesson_{i:02d}", f"레슨실 {i}", "practice", 4, 15000 if i <= 8 else 20000, 8, 23) for i in range(1, 12)],
    ("multipurpose", "다목적실", "room", 40, 40000, 9, 22),
    ("rode_stay", "로데스테이", "stay", 4, 0, 0, 24),
    ("studio", "녹음·녹화 스튜디오", "studio", 10, 100000, 9, 22),
]
SERVICES = [
    ("rental_concert", "공연장 대관", "rental"), ("practice", "연습실", "practice"), ("stay", "로데스테이 숙박", "stay"),
    ("recording", "녹음 및 녹화", "recording"), ("own_performance", "자체 기획공연", "performance"),
    ("rental_performance", "외부 대관공연", "performance"), ("masterclass", "마스터클래스", "education"),
    ("competition", "음악 콩쿠르", "education"), ("membership", "멤버십 및 기프트카드", "membership"),
]
LOOKUPS = {
    "customer_type": pools.CUSTOMER_TYPES + ["기타"],
    "channel": ["homepage", "naver", "instagram", "naver_blog", "kakao", "referral", "phone", "email"],
    "conversation_category": ["대관 문의", "연습실", "녹음·녹화", "숙박", "공연", "마스터클래스", "콩쿠르", "결제·환불", "멤버십", "일반 문의"],
}
USERS = [
    ("admin@rode.demo", "시스템관리자", "admin"),
    ("ceo@rode.demo", "김대표", "executive"),
    ("ops@rode.demo", "박운영", "ops_manager"),
    ("rental@rode.demo", "이대관", "ops_manager"),
    ("marketing@rode.demo", "최마케팅", "marketing"),
    ("cs1@rode.demo", "정상담", "counselor"),
    ("cs2@rode.demo", "한응대", "counselor"),
]
DEMO_PASSWORD = "rode1234!"


def kst(y, m, d, h=0, mi=0) -> datetime:
    return datetime(y, m, d, h, mi, tzinfo=KST).astimezone(UTC)


def reset_database(db: Session) -> None:
    from app.core.db import Base

    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    db.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    db.commit()


def fix_sequences(db: Session) -> None:
    from app.core.db import Base

    for t in Base.metadata.sorted_tables:
        if "id" in t.c and t.c.id.autoincrement and t.c.id.primary_key and str(t.c.id.type) == "INTEGER":
            db.execute(text(f"SELECT setval(pg_get_serial_sequence('{t.name}', 'id'), "
                            f"COALESCE((SELECT MAX(id) FROM \"{t.name}\"), 0) + 1, false)"))


def is_seeded(db: Session) -> bool:
    return (db.scalar(select(func.count(User.id))) or 0) > 0


def seed(db: Session, scale: float = 1.0) -> dict:
    s = get_settings()
    rng = random.Random(s.demo_seed)
    now = datetime.now(UTC)
    now_kst = now.astimezone(KST)
    start = now - timedelta(days=730)
    horizon = now + timedelta(days=60)

    n_cust = max(50, int(s.demo_customers * scale))
    n_res = max(150, int(s.demo_reservations * scale))
    n_perf = max(20, int(s.demo_performances * scale))
    n_conv = max(60, int(s.demo_conversations * scale))
    n_posts = max(40, int(s.demo_social_posts * scale))
    n_camp = max(6, int(s.demo_campaigns * scale))

    # ---------------------------------------------------- 조직/권한/사용자
    db.add(Organization(id=1, name="로데아트센터", slug="rode"))
    for code, (name, perms) in ROLE_DEFINITIONS.items():
        db.add(Role(code=code, name=name, permissions=perms))
    db.flush()
    pw = hash_password(DEMO_PASSWORD)
    for i, (email, name, role) in enumerate(USERS, start=1):
        db.add(User(id=i, organization_id=1, email=email, name=name, password_hash=pw, role_code=role,
                    mfa_enabled=(role == "admin")))
    db.flush()
    counselor_ids = [6, 7, 3]

    # ---------------------------------------------------- 시설/서비스/코드
    for i, (code, name, cat, cap, rate, o, c) in enumerate(FACILITIES, start=1):
        db.add(Facility(id=i, code=code, name=name, category=cat, capacity=cap, hourly_rate=Decimal(rate),
                        open_hour=o, close_hour=c, sort_order=i, booking_url="https://www.rodeartscenter.com/main/"))
    fac = {f[0]: i for i, f in enumerate(FACILITIES, start=1)}
    fac_info = {i: f for i, f in enumerate(FACILITIES, start=1)}
    for i, (code, name, cat) in enumerate(SERVICES, start=1):
        db.add(Service(id=i, code=code, name=name, category=cat))
    for group, values in LOOKUPS.items():
        for j, v in enumerate(values):
            db.add(LookupValue(group=group, code=v, label=v, sort_order=j))
    # 휴관/점검 (가동률 계산에 반영)
    for k in range(6):
        d = (now_kst - timedelta(days=30 * k + 10)).date()
        db.add(FacilityClosure(facility_id=fac["concert_hall"], start_at=kst(d.year, d.month, d.day, 9),
                               end_at=kst(d.year, d.month, d.day, 22), reason="무대 설비 정기 점검"))
    for i, (name, color) in enumerate(pools.TAGS, start=1):
        db.add(Tag(id=i, name=name, color=color))
    db.flush()

    # ---------------------------------------------------- 고객
    customers: list[dict] = []
    weights: list[float] = []
    profile: list[str] = []
    span = (now - start).total_seconds()
    group_names_used: set[str] = set()
    for i in range(1, n_cust + 1):
        is_group = rng.random() < 0.08
        u = rng.random() ** 0.75
        created = start + timedelta(seconds=span * u) - timedelta(days=rng.randint(0, 40))
        if is_group:
            base = rng.choice(pools.GROUP_NAMES)
            name = base if base not in group_names_used else f"{base} {rng.choice(['기획팀', '사무국', '2기', '운영위'])}"
            group_names_used.add(name)
            types = [rng.choice(["공연기획사", "음악단체", "기업 및 기관"])]
            prof = "group"
        else:
            name = pools.person_name(rng)
            t = rng.choices(["아티스트", "음악 전공생", "교수 및 강사", "일반 관객", "해외 음악인", "학부모", "잠재 고객"],
                            [22, 30, 8, 22, 3, 8, 7])[0]
            types = [t]
            if t == "아티스트" and rng.random() < 0.3:
                types.append("교수 및 강사")
            prof = {"아티스트": "artist", "음악 전공생": "student", "교수 및 강사": "artist", "일반 관객": "audience",
                    "해외 음악인": "artist", "학부모": "parent", "잠재 고객": "prospect"}[t]
        phone = pools.phone(rng)
        email = pools.email(rng, i) if rng.random() < 0.82 else None
        channel = rng.choices(pools.CHANNELS, pools.CHANNEL_WEIGHTS)[0]
        instrument = rng.choices(pools.INSTRUMENTS, pools.INSTRUMENT_WEIGHTS)[0] if prof in ("artist", "student") else (
            rng.choice(pools.INSTRUMENTS) if prof == "parent" and rng.random() < 0.6 else None)
        foreign = "해외 음악인" in types
        consent = rng.random() < 0.58
        interests = []
        if prof in ("audience", "parent", "student") and rng.random() < 0.7:
            interests.append("interest:" + rng.choice(["피아노", "실내악", "오케스트라", "성악", "현악"]))
        customers.append(dict(
            id=i, crm_no=f"C{i:06d}", name=name, kind="group" if is_group else "individual", types=types,
            phone=phone if not foreign else f"+81-90-{rng.randint(1000, 9999)}-{rng.randint(1000, 9999)}",
            phone_normalized=normalize_phone(phone) if not foreign else None,
            email=email, email_normalized=normalize_email(email),
            country=rng.choice(pools.COUNTRIES_FOREIGN) if foreign else "대한민국",
            region=None if foreign else rng.choice(pools.REGIONS),
            organization_name=rng.choice(pools.UNIVERSITIES) if prof == "student" else (
                rng.choice(pools.UNIVERSITIES + pools.GROUP_NAMES) if prof == "artist" and rng.random() < 0.5 else None),
            major=instrument if prof == "student" else None, instrument=instrument,
            job={"artist": "연주자", "student": "학생", "audience": rng.choice(["회사원", "자영업", "교사", "의사", None]),
                 "parent": "학부모", "group": None, "prospect": None}[prof],
            first_channel="naver" if channel == "naver" else channel, owner_user_id=rng.choice([3, 4, 5, None, None]),
            grade="일반", interests=interests, marketing_consent=consent,
            source_system="naver_booking" if channel == "naver" else "homepage", status="active",
            created_at=created, updated_at=created, total_amount=Decimal(0), reservation_count=0,
        ))
        w = {"artist": 3.2, "student": 2.6, "group": 4.5, "audience": 0.25, "parent": 1.2, "prospect": 0.0}[prof]
        if rng.random() < 0.12 and prof in ("artist", "student"):
            w *= 6  # 연습실 헤비 유저
        if rng.random() < 0.2:
            w = 0.0
        weights.append(w * rng.lognormvariate(0, 0.6))
        profile.append(prof)
    db.execute(insert(Customer), customers)

    # 외부 ID / 수신 동의 / 태그 / 메모
    ext_rows, consent_rows, tag_rows, note_rows = [], [], [], []
    for c in customers:
        src = c["source_system"]
        ext_rows.append(dict(customer_id=c["id"], source=src, account="default",
                             external_id=(f"HPM-{10000 + c['id']}" if src == "homepage" else f"NB-U{500000 + c['id']}"),
                             verified=True, linked_at=c["created_at"]))
        for ch in ("email", "sms", "kakao"):
            granted = c["marketing_consent"] and rng.random() < 0.9
            revoked = (not granted) and rng.random() < 0.08
            consent_rows.append(dict(customer_id=c["id"], channel=ch, granted=granted,
                                     granted_at=c["created_at"] if granted or revoked else None,
                                     revoked_at=now - timedelta(days=rng.randint(1, 300)) if revoked else None,
                                     source=src))
        for t in rng.sample(range(1, len(pools.TAGS) + 1), k=rng.choice([0, 0, 1, 1, 2])):
            tag_rows.append(dict(customer_id=c["id"], tag_id=t))
        if rng.random() < 0.06:
            note_rows.append(dict(customer_id=c["id"], user_id=rng.choice([3, 4, 6, 7]),
                                  body=rng.choice(["리허설 시간 넉넉히 원함. 다음 대관 시 오전 리허설 제안.",
                                                   "피아노 조율 상태에 민감함. 이용 전 조율 확인 필요.",
                                                   "단체 할인 문의 이력 있음. 정기 이용 시 견적 재안내.",
                                                   "해외 연주자 동반 예정 — 로데스테이 연계 안내.",
                                                   "콩쿠르 영상 녹화 관심. 녹화 패키지 소개 예정."]),
                                  created_at=now - timedelta(days=rng.randint(1, 400))))
    db.execute(insert(CustomerExternalId), ext_rows)
    db.execute(insert(CustomerConsent), consent_rows)
    if tag_rows:
        db.execute(insert(CustomerTag), tag_rows)
    if note_rows:
        db.execute(insert(CustomerNote), note_rows)

    # ---------------------------------------------------- 예약 / 결제 / 환불
    booked: dict[tuple[int, date], set[int]] = {}
    res_rows, hist_rows, pay_rows, ref_rows = [], [], [], []
    total_w = sum(weights)
    cum = []
    acc = 0.0
    for w in weights:
        acc += w
        cum.append(acc)

    def pick_customer() -> int:
        x = rng.random() * total_w
        lo, hi = 0, len(cum) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if cum[mid] < x:
                lo = mid + 1
            else:
                hi = mid
        return lo

    def choose_facility(prof: str) -> str:
        if prof == "group":
            return rng.choices(["concert_hall", "chamber_hall", "orchestra_room", "multipurpose", "studio", "rode_stay"],
                               [22, 25, 25, 12, 8, 8])[0]
        if prof == "artist":
            return rng.choices(["practice", "chamber_hall", "concert_hall", "studio", "rode_stay", "multipurpose"],
                               [58, 7, 3, 16, 10, 6])[0]
        if prof == "student":
            return rng.choices(["practice", "studio", "chamber_hall", "multipurpose", "rode_stay"], [78, 10, 3, 4, 5])[0]
        if prof == "parent":
            return rng.choices(["practice", "multipurpose", "studio"], [70, 20, 10])[0]
        return rng.choices(["practice", "rode_stay", "multipurpose"], [50, 35, 15])[0]

    rid = 0
    pid = 0
    attempts = 0
    while rid < n_res and attempts < n_res * 6:
        attempts += 1
        ci = pick_customer()
        c = customers[ci]
        prof = profile[ci]
        lo = max(c["created_at"], start)
        t = lo + timedelta(seconds=rng.random() * (horizon - lo).total_seconds())
        d = t.astimezone(KST).date()
        fcode = choose_facility(prof)
        if fcode == "practice":
            fcode = f"lesson_{rng.randint(1, 11):02d}"
        fid = fac[fcode]
        _, _, cat, _, rate, o, cl = fac_info[fid]
        if cat == "stay":
            st = kst(d.year, d.month, d.day, 15)
            nights = rng.choice([1, 1, 1, 2, 3])
            en = st + timedelta(hours=20 + 24 * (nights - 1))
            amount = Decimal(140000 * nights)
            rtype = "stay"
            hours = []
        else:
            dur = {"hall": rng.choice([3, 4, 5, 6, 8]), "room": rng.choice([2, 3, 4]), "practice": rng.choice([1, 1, 2, 2, 3]),
                   "studio": rng.choice([2, 3, 4])}[cat]
            hour = rng.choice([h for h in range(o, cl - dur + 1)] or [o])
            hours = list(range(hour, hour + dur))
            key = (fid, d)
            if booked.get(key, set()) & set(hours):
                continue
            booked.setdefault(key, set()).update(hours)
            st = kst(d.year, d.month, d.day, hour)
            en = st + timedelta(hours=dur)
            base = Decimal(rate) * dur
            if cat == "hall" and rng.random() < 0.6:
                base += Decimal(rng.choice([200000, 350000, 500000]))  # 무대·음향 옵션
            amount = base
            rtype = {"hall": "rental", "room": "rental", "practice": "practice", "studio": "recording"}[cat]
        rid += 1
        lead = {"hall": rng.randint(20, 120), "room": rng.randint(3, 40), "practice": rng.randint(0, 7),
                "studio": rng.randint(3, 30), "stay": rng.randint(5, 45)}[cat]
        requested = st - timedelta(days=lead, hours=rng.randint(1, 20))
        requested = max(requested, c["created_at"])
        channel = rng.choices(["homepage", "naver", "phone", "visit", "email"],
                              [30, 55, 8, 5, 2] if cat in ("practice", "stay") else [62, 5, 20, 5, 8])[0]
        future = st > now
        if future:
            status = rng.choices(["confirmed", "requested", "cancelled"], [68, 24, 8])[0]
        else:
            status = rng.choices(["completed", "cancelled", "no_show"], [88, 9, 3])[0]
        source = "naver_booking" if channel == "naver" else "homepage"
        cancelled_at = None
        if status == "cancelled":
            cancelled_at = min(now, requested + (st - requested) * rng.random())
        res_rows.append(dict(
            id=rid, source=source, source_account="default",
            external_id=(f"NB-{st.astimezone(KST):%y%m}-{rid:06d}" if source == "naver_booking" else f"HPR-{rid:06d}"),
            customer_id=c["id"], facility_id=fid, service_id=None, reservation_type=rtype, status=status,
            channel=channel, requested_at=requested, start_at=st, end_at=en, amount=amount,
            request_note=rng.choice([None, None, None, "리허설 1시간 추가 요청", "피아노 조율 요청", "주차 2대 필요",
                                     "보면대 6개 요청", "영상 촬영 동반 예정"]),
            collected_at=min(now, requested + timedelta(hours=1)), source_updated_at=cancelled_at or requested,
            cancelled_at=cancelled_at,
        ))
        hist_rows.append(dict(reservation_id=rid, status="requested", changed_at=requested))
        if status != "requested":
            hist_rows.append(dict(reservation_id=rid, status="confirmed",
                                  changed_at=min(now, requested + timedelta(hours=rng.randint(2, 48)))))
        if status in ("completed", "no_show", "cancelled"):
            hist_rows.append(dict(reservation_id=rid, status=status, changed_at=cancelled_at or en))
        paid = status in ("completed", "no_show", "confirmed") or (status == "cancelled" and rng.random() < 0.55)
        if paid:
            pid += 1
            paid_at = min(now - timedelta(minutes=5), requested + timedelta(hours=rng.randint(1, 72)))
            pay_rows.append(dict(id=pid, source=source, source_account="default", external_id=f"PAY-{pid:06d}",
                                 reservation_id=rid, customer_id=c["id"], amount=amount, paid_at=paid_at,
                                 method=rng.choice(["card", "card", "transfer", "naverpay" if source == "naver_booking"
                                                    else "card", "giftcard"]),
                                 status="paid", collected_at=paid_at))
            if status == "cancelled":
                ratio = rng.choice([Decimal("1"), Decimal("1"), Decimal("0.7"), Decimal("0.5")])
                ref_rows.append(dict(payment_id=pid, amount=(amount * ratio).quantize(Decimal("1")),
                                     refunded_at=cancelled_at or now,
                                     reason="고객 요청 취소" if ratio == 1 else "취소 수수료 공제 후 부분 환불",
                                     source=source, source_account="default", external_id=f"RF-{pid:06d}",
                                     collected_at=cancelled_at or now))
    for chunk in range(0, len(res_rows), 2000):
        db.execute(insert(Reservation), res_rows[chunk:chunk + 2000])
    db.execute(insert(ReservationStatusHistory), hist_rows)
    db.execute(insert(Payment), pay_rows)
    if ref_rows:
        db.execute(insert(Refund), ref_rows)

    # ---------------------------------------------------- 중복 고객 (다른 시스템에서 같은 사람이 별도 등록된 사례)
    dup_rows, dup_ext = [], []
    next_id = n_cust
    for c in rng.sample([c for c in customers if c["phone_normalized"]], k=max(5, int(30 * scale))):
        next_id += 1
        same_email = rng.random() < 0.4
        dup_rows.append(dict(c, id=next_id, crm_no=f"C{next_id:06d}",
                             name=c["name"] if rng.random() < 0.7 else c["name"][0] + " " + c["name"][1:],
                             email=c["email"] if same_email else None,
                             email_normalized=c["email_normalized"] if same_email else None,
                             source_system="naver_booking" if c["source_system"] == "homepage" else "homepage",
                             created_at=now - timedelta(days=rng.randint(1, 120)), types=c["types"],
                             first_channel="naver"))
        dup_ext.append(dict(customer_id=next_id, source="naver_booking", account="default",
                            external_id=f"NB-U{900000 + next_id}", verified=True, linked_at=now))
    db.execute(insert(Customer), dup_rows)
    db.execute(insert(CustomerExternalId), dup_ext)
    all_customer_ids = list(range(1, next_id + 1))

    # ---------------------------------------------------- 공연
    perf_rows = []
    hall_customers = list({r["customer_id"] for r in res_rows if fac_info[r["facility_id"]][2] == "hall"})
    perf_start = now - timedelta(days=700)
    perf_span = (now + timedelta(days=90) - perf_start).total_seconds()
    for i in range(1, n_perf + 1):
        t = perf_start + timedelta(seconds=perf_span * (i - 1) / n_perf + rng.randint(0, 86400 * 2))
        d = t.astimezone(KST)
        ptype = rng.choices(["대관공연", "자체기획", "마스터클래스", "콩쿠르"], [52, 30, 11, 7])[0]
        venue = rng.choices(["concert_hall", "chamber_hall"], [45, 55])[0]
        artists = [pools.person_name(rng) for _ in range(rng.choice([1, 1, 2, 3]))]
        genre = rng.choice(["피아노", "실내악", "오케스트라", "성악", "현악"])
        if ptype == "마스터클래스":
            title = f"{rng.choice(pools.INSTRUMENTS[:6])} 마스터클래스 with {artists[0]}"
        elif ptype == "콩쿠르":
            title = f"제{rng.randint(3, 12)}회 로데 {rng.choice(['피아노', '현악', '청소년'])} 콩쿠르 {rng.choice(['본선', '예선', '결선'])}"
        elif ptype == "자체기획":
            title = f"로데 {rng.choice(pools.PERF_ADJ)} {rng.choice(pools.PERF_NOUN)}"
        else:
            title = f"{artists[0]} {rng.choice(pools.PERF_NOUN)}" if rng.random() < 0.6 else \
                f"{rng.choice(pools.COMPOSERS)}의 {rng.choice(pools.PERF_ADJ)} — {rng.choice(pools.PERF_NOUN)}"
        seats = 400 if venue == "concert_hall" else 150
        perf_rows.append(dict(
            id=i, source="homepage", source_account="default", external_id=f"HPP-{i:05d}", title=title,
            starts_at=kst(d.year, d.month, d.day, rng.choice([14, 17, 19, 19, 20])), perf_type=ptype, genre=genre,
            facility_id=fac[venue], artists=artists,
            organizer="로데아트센터" if ptype in ("자체기획", "콩쿠르", "마스터클래스") else rng.choice(pools.GROUP_NAMES),
            rental_customer_id=rng.choice(hall_customers) if ptype == "대관공연" and hall_customers else None,
            detail_url="https://www.rodeartscenter.com/main/", ticket_url=None,
            poster_theme=rng.choice(["navy", "gold", "forest", "charcoal", "ivory"]),
            tickets_sold=(int(seats * rng.uniform(0.45, 0.98)) if ptype == "자체기획" and t < now else None),
            seats=seats, collected_at=now,
        ))
    db.execute(insert(Performance), perf_rows)

    # ---------------------------------------------------- 상담
    conv_rows, msg_rows = [], []
    ch_weights = [("homepage", 30), ("kakao", 22), ("instagram_dm", 15), ("instagram_comment", 5), ("email", 13),
                  ("phone", 12), ("visit", 3)]
    upcoming_perfs = [p for p in perf_rows if p["starts_at"] > now - timedelta(days=30)]
    for i in range(1, n_conv + 1):
        u = rng.random() ** 0.6
        created = start + timedelta(seconds=span * u)
        if i > n_conv - 70:  # 최근 미처리 상담 보장
            created = now - timedelta(hours=rng.randint(1, 24 * 10))
        channel = rng.choices([c for c, _ in ch_weights], [w for _, w in ch_weights])[0]
        cat, subj, body = rng.choice(pools.INQUIRY_TEMPLATES)
        perf = rng.choice(upcoming_perfs) if upcoming_perfs else perf_rows[0]
        fill = dict(facility=rng.choice(["콘서트홀", "체임버홀", "오케스트라실", "레슨실"]), day=rng.randint(1, 28),
                    n=rng.randint(30, 300), perf=perf["title"], inst=rng.choice(pools.INSTRUMENTS[:6]))
        linked = channel not in ("instagram_dm", "instagram_comment") or rng.random() < 0.15
        cust = rng.choice(all_customer_ids[:n_cust]) if linked and rng.random() < 0.85 else None
        age = (now - created).days
        if age > 21:
            status = rng.choices(["done", "follow_up"], [97, 3])[0]
        else:
            status = rng.choices(["new", "checking", "in_progress", "waiting_customer", "follow_up", "done"],
                                 [24, 12, 16, 12, 8, 28])[0]
        handle = "@" + rng.choice(pools.IG_HANDLES) + str(rng.randint(1, 999))
        conv_rows.append(dict(
            id=i, source={"homepage": "homepage", "kakao": "kakao", "instagram_dm": "instagram",
                          "instagram_comment": "instagram", "email": "email"}.get(channel, "crm"),
            source_account="default", external_id=f"CV-{channel[:3].upper()}-{i:06d}", channel=channel,
            status=status, priority=rng.choices(["low", "normal", "high", "urgent"], [15, 60, 20, 5])[0],
            category=cat, subject=subj.format(**fill), customer_id=cust,
            external_profile=handle if (cust is None and channel.startswith("instagram")) else (
                None if cust else pools.person_name(rng)),
            reservation_id=None, performance_id=perf["id"] if cat == "공연" else None,
            assignee_id=None if status == "new" else rng.choice(counselor_ids),
            due_at=(created + timedelta(hours=rng.choice([24, 48, 72]))) if status == "done" or age > 21 else max(
                created + timedelta(hours=4), now + timedelta(hours=rng.randint(-30, 72))),
            last_message_at=created, created_at=created,
            closed_at=created + timedelta(hours=rng.randint(2, 96)) if status == "done" else None,
            source_url={"instagram_dm": "https://www.instagram.com/direct/inbox/",
                        "kakao": "https://center-pf.kakao.com/"}.get(channel),
            collected_at=created,
        ))
        sender = handle if channel.startswith("instagram") and cust is None else (
            customers[cust - 1]["name"] if cust and cust <= n_cust else "고객")
        msg_rows.append(dict(conversation_id=i, direction="in", sender=sender, body=body.format(**fill), sent_at=created))
        last = created
        if status != "new":
            for k in range(rng.choice([1, 1, 2, 3])):
                last = last + timedelta(hours=rng.randint(1, 20))
                if last > now:
                    break
                if k % 2 == 0:
                    msg_rows.append(dict(conversation_id=i, direction="out", sender="로데아트센터",
                                         body=rng.choice(pools.REPLY_TEMPLATES), sent_at=last))
                else:
                    msg_rows.append(dict(conversation_id=i, direction="in", sender=sender,
                                         body=rng.choice(["네 감사합니다. 확인해보고 다시 연락드릴게요.",
                                                          "견적서 잘 받았습니다. 일정 조금 조정 가능할까요?",
                                                          "혹시 주말 오전도 가능한가요?"]), sent_at=last))
        if rng.random() < 0.12 and status != "new":
            msg_rows.append(dict(conversation_id=i, direction="note", sender="정상담",
                                 body="내부 메모: 대관 담당자 확인 후 회신 예정", sent_at=last))
        conv_rows[-1]["last_message_at"] = last
    db.execute(insert(Conversation), conv_rows)
    for chunk in range(0, len(msg_rows), 3000):
        db.execute(insert(Message), msg_rows[chunk:chunk + 3000])

    # ---------------------------------------------------- SNS
    accounts = [
        SocialAccount(id=1, platform="instagram", handle="@rode.artscenter.demo", display_name="로데아트센터 Instagram (데모)",
                      url="https://www.instagram.com/", integration_code="instagram"),
        SocialAccount(id=2, platform="naver_blog", handle="blog.naver.com/rode-demo", display_name="로데아트센터 블로그 (데모)",
                      url="https://blog.naver.com/", integration_code="naver_blog"),
        SocialAccount(id=3, platform="kakao_channel", handle="@로데아트센터", display_name="카카오톡 채널 (데모)",
                      url="https://pf.kakao.com/", integration_code="kakao_channel"),
        SocialAccount(id=4, platform="youtube", handle="(미연동)", display_name="YouTube (운영 여부 확인 필요)",
                      url=None, integration_code="youtube"),
    ]
    db.add_all(accounts)
    db.flush()
    post_rows = []
    split = {1: int(n_posts * 0.66), 2: int(n_posts * 0.26)}
    split[3] = n_posts - split[1] - split[2]
    pid2 = 0
    for acc_id, cnt in split.items():
        for k in range(cnt):
            pid2 += 1
            t = start + timedelta(seconds=span * (k + rng.random()) / cnt)
            d = t.astimezone(KST)
            hour = rng.choice([9, 12, 12, 18, 19, 20, 21])
            posted = kst(d.year, d.month, d.day, hour, rng.choice([0, 15, 30]))
            growth = 0.6 + 0.8 * (k / cnt)
            perf = min(perf_rows, key=lambda p: abs((p["starts_at"] - posted).total_seconds()))
            linked_perf = perf["id"] if rng.random() < 0.55 and abs((perf["starts_at"] - posted).days) < 21 else None
            if acc_id == 1:
                ptype = rng.choices(["reel", "post", "carousel"], [45, 35, 20])[0]
                mult = {"reel": 3.2, "post": 1.0, "carousel": 1.4}[ptype] * growth
                if d.weekday() >= 4:
                    mult *= 1.15
                reach = int(rng.lognormvariate(math.log(2600 * mult), 0.45))
                views = int(reach * rng.uniform(1.2, 1.9)) if ptype == "reel" else int(reach * rng.uniform(1.05, 1.3))
                likes = int(reach * rng.uniform(0.03, 0.09))
                title = (f"[{rng.choice(['공연 하이라이트', '리허설 비하인드', '공간 소개', '아티스트 인터뷰', '연습실 투어', '이달의 공연'])}] "
                         + (perf["title"] if linked_perf else rng.choice(["로데스테이에서의 하루", "콘서트홀 음향 이야기",
                                                                         "레슨실 11개 공개", "체임버홀의 밤", "녹음 스튜디오 소개"])))
                row = dict(post_type=ptype, views=views, reach=reach, likes=likes,
                           comments=int(likes * rng.uniform(0.03, 0.12)), saves=int(likes * rng.uniform(0.05, 0.3)),
                           shares=int(likes * rng.uniform(0.02, 0.2)))
                url = f"https://www.instagram.com/p/demo{pid2}/"
                src = "instagram"
            elif acc_id == 2:
                views = int(rng.lognormvariate(math.log(420 * growth), 0.6))
                title = rng.choice(["대관 안내", "공연 리뷰", "연습실 이용 꿀팁", "로데스테이 후기", "콩쿠르 공지"]) + " | " + perf["title"]
                row = dict(post_type="blog", views=views, reach=None, likes=int(views * rng.uniform(0.01, 0.04)),
                           comments=int(views * rng.uniform(0.0, 0.01)), saves=None, shares=None)
                url = f"https://blog.naver.com/rode-demo/{220000000 + pid2}"
                src = "naver_blog"
            else:
                views = int(rng.lognormvariate(math.log(1800 * growth), 0.3))
                title = "[카카오 메시지] " + rng.choice(["이달의 공연 안내", "연습실 할인 이벤트", "콩쿠르 접수 시작", "신년음악회 예매 오픈"])
                row = dict(post_type="message", views=views, reach=None, likes=None,
                           comments=None, saves=None, shares=None)
                url = None
                src = "kakao"
            post_rows.append(dict(id=pid2, source=src, source_account="default", external_id=f"SP-{pid2:05d}",
                                  account_id=acc_id, title=title, posted_at=posted,
                                  thumbnail_theme=rng.choice(["navy", "gold", "forest", "charcoal", "ivory"]),
                                  performance_id=linked_perf, campaign_id=None,
                                  content_tags=[rng.choice(["공연홍보", "시설소개", "아티스트", "이벤트", "비하인드"])],
                                  source_url=url, collected_at=now, **row))
    db.execute(insert(SocialPost), post_rows)
    metric_rows = []
    followers = {1: 7400, 2: 2100, 3: 3900}
    for k in range(731):
        dday = (start + timedelta(days=k)).astimezone(KST).date()
        for acc_id in (1, 2, 3):
            followers[acc_id] += max(0, int(rng.gauss({1: 7.2, 2: 1.4, 3: 3.1}[acc_id], 4)))
            metric_rows.append(dict(account_id=acc_id, date=dday, followers=followers[acc_id],
                                    reach=int(rng.gauss(2600, 600) * (0.6 + k / 731)) if acc_id == 1 else None,
                                    views=int(rng.gauss({1: 4200, 2: 380, 3: 0}[acc_id], 120) * (0.6 + k / 731)) if acc_id != 3 else None,
                                    profile_visits=int(rng.gauss(210, 40)) if acc_id == 1 else None,
                                    website_clicks=int(rng.gauss(32, 9)) if acc_id == 1 else None))
    db.execute(insert(SocialDailyMetric), metric_rows)

    # ---------------------------------------------------- 세그먼트
    for i, sseg in enumerate(SYSTEM_SEGMENTS, start=1):
        db.add(CustomerSegment(id=i, name=sseg["name"], description=sseg["description"], kind="system",
                               rules=sseg["rules"], created_by=1))
    db.flush()

    # ---------------------------------------------------- 캠페인
    camp_rows = []
    for i in range(1, n_camp + 1):
        t = now - timedelta(days=int(700 * (n_camp - i) / n_camp)) + timedelta(days=rng.randint(-5, 5))
        perf = min(perf_rows, key=lambda p: abs((p["starts_at"] - t - timedelta(days=14)).total_seconds()))
        channel = rng.choice(["email", "sms", "kakao", "instagram", "kakao", "email"])
        status = "done" if t < now - timedelta(days=3) else rng.choice(["scheduled", "pending_approval", "draft"])
        aud = rng.randint(300, 1600)
        sent = aud if status == "done" else 0
        clicks = int(sent * rng.uniform(0.03, 0.14))
        inq = int(clicks * rng.uniform(0.05, 0.2))
        resv = int(inq * rng.uniform(0.2, 0.6))
        camp_rows.append(dict(
            id=i, name=f"{perf['title']} 홍보" if rng.random() < 0.6 else rng.choice(
                ["연습실 재방문 쿠폰", "휴면 고객 웰컴백", "콩쿠르 참가자 모집", "로데스테이 패키지", "신규 회원 웰컴"]) + f" #{i}",
            objective=rng.choice(["공연 홍보", "재방문 유도", "신규 유입", "교차 판매"]), channel=channel,
            segment_id=rng.choice([1, 2, 3, 4, 12]), performance_id=perf["id"], status=status,
            message="로데아트센터 소식 안내 메시지 (데모)", scheduled_at=t if status != "draft" else None,
            audience_count=aud, sent_count=sent, click_count=clicks, inquiry_count=inq, reservation_count=resv,
            attributed_revenue=Decimal(resv * rng.choice([45000, 90000, 150000])), utm_campaign=f"rode_{i:03d}",
            created_at=t - timedelta(days=7), updated_at=t,
        ))
    db.execute(insert(Campaign), camp_rows)
    for c in camp_rows[-6:]:
        db.add(TrackingLink(campaign_id=c["id"], target_url="https://www.rodeartscenter.com/main/",
                            utm_source=c["channel"], utm_medium="crm", utm_campaign=c["utm_campaign"],
                            full_url=f"https://www.rodeartscenter.com/main/?utm_source={c['channel']}&utm_medium=crm"
                                     f"&utm_campaign={c['utm_campaign']}"))

    # ---------------------------------------------------- 업무 / 알림
    open_convs = [c for c in conv_rows if c["status"] != "done"]
    for i in range(40):
        conv = rng.choice(open_convs) if open_convs and rng.random() < 0.6 else None
        due = now + timedelta(days=rng.randint(-5, 14))
        st = rng.choices(["todo", "in_progress", "done"], [45, 30, 25])[0]
        db.add(Task(title=(f"[상담 후속] {conv['subject']}" if conv else rng.choice(
            ["다음 달 공연 포스터 SNS 업로드", "VIP 고객 리사이틀 대관 제안 연락", "연습실 장기 이용 견적서 발송",
             "콩쿠르 참가자 명단 정리", "네이버 예약 월간 자료 업로드", "로데스테이 리뷰 답변"])),
                    status=st, priority=rng.choice(["normal", "normal", "high", "urgent", "low"]), due_at=due,
                    assignee_id=rng.choice([3, 4, 5, 6, 7]), customer_id=conv["customer_id"] if conv else None,
                    conversation_id=conv["id"] if conv else None,
                    completed_at=now - timedelta(days=1) if st == "done" else None,
                    created_at=now - timedelta(days=rng.randint(1, 20))))
    overdue = sum(1 for c in open_convs if c["due_at"] < now)
    db.add_all([
        Notification(kind="overdue", title=f"응답 기한 초과 상담 {overdue}건", body="통합 상담관리에서 확인하세요.", link="/inbox?overdue=1"),
        Notification(kind="integration_auth", title="카카오톡 채널 인증 필요", body="관리자 권한 확인 후 재인증이 필요합니다.", link="/integrations"),
        Notification(kind="duplicate", title="중복 의심 고객이 발견되었습니다", body="전화번호가 같은 고객 프로필이 있습니다.", link="/customers/duplicates"),
        Notification(kind="campaign", title="승인 대기 캠페인이 있습니다", link="/campaigns"),
        Notification(kind="performance", title="이번 주 주요 공연 일정", link="/performances"),
    ])

    # ---------------------------------------------------- 연동 센터
    status_map = {"homepage": "Demo Mode", "naver_booking": "Manual Import", "instagram": "Demo Mode",
                  "naver_blog": "Manual Import", "kakao_channel": "Authentication Required", "youtube": "Not Connected",
                  "email": "Demo Mode", "ga4": "Not Connected", "file_import": "Manual Import"}
    auth_map = {"Demo Mode": "데모(가상 데이터)", "Manual Import": "파일 업로드", "Authentication Required": "인증 만료",
                "Not Connected": "미설정"}
    counts = {"homepage": sum(1 for r in res_rows if r["source"] == "homepage") + n_cust,
              "naver_booking": sum(1 for r in res_rows if r["source"] == "naver_booking"),
              "instagram": split[1], "naver_blog": split[2], "kakao_channel": split[3] + sum(1 for c in conv_rows if c["channel"] == "kakao"),
              "email": sum(1 for c in conv_rows if c["channel"] == "email")}
    for i, (code, cls) in enumerate(REAL.items(), start=1):
        info = cls.info
        st = status_map[code]
        db.add(Integration(
            id=i, code=code, name=info.name, category=info.category, method=info.method, status=st,
            auth_status=auth_map[st], capabilities=[f"{c.label}{'' if c.available else ' (준비 중)'}" for c in info.capabilities],
            sync_interval_minutes={"homepage": 30, "instagram": 360, "email": 15}.get(code, 1440),
            auto_sync=st == "Demo Mode", record_count=counts.get(code, 0), error_count=0,
            last_synced_at=(now - timedelta(minutes=rng.randint(5, 50))) if st in ("Demo Mode",) else (
                now - timedelta(days=rng.randint(1, 6)) if st in ("Manual Import", "Authentication Required") else None),
            last_success_at=(now - timedelta(minutes=rng.randint(5, 50))) if st == "Demo Mode" else (
                now - timedelta(days=9) if st == "Authentication Required" else None),
            readiness=info.readiness,
            notes="가상 데이터로 동작 중입니다. 실제 연동 시 인증정보를 등록하세요." if st == "Demo Mode" else None,
        ))
    db.flush()
    job_id = 0
    for integ_id, code in [(1, "homepage"), (3, "instagram"), (7, "email"), (5, "kakao_channel")]:
        for k in range(14):
            job_id += 1
            t0 = now - timedelta(hours=12 * k + rng.randint(1, 5))
            if code == "kakao_channel":
                status, msg = ("failed", "카카오 채널 인증정보가 없거나 만료되었습니다.") if k < 5 else (
                    "success", f"수집 {rng.randint(3, 20)} · 신규 {rng.randint(1, 8)}")
            elif k == 6 and code == "homepage":
                status, msg = "partial", "수집 42 · 신규 9 · 변경 3 · 중복 건너뜀 28 · 오류 2"
            elif k == 9 and code == "instagram":
                status, msg = "failed", "API 호출 제한 — 재시도 3회 초과"
            else:
                f = rng.randint(5, 60)
                status, msg = "success", f"수집 {f} · 신규 {rng.randint(0, f // 3)} · 변경 {rng.randint(0, 5)} · 중복 건너뜀 {f // 2}"
            db.add(SyncJob(id=job_id, integration_id=integ_id, trigger="schedule", status=status, started_at=t0,
                           finished_at=t0 + timedelta(seconds=rng.randint(3, 90)), message=msg,
                           errors=2 if status == "partial" else (1 if status == "failed" else 0)))
            db.flush()
            db.add(SyncLog(job_id=job_id, level="error" if status == "failed" else ("warn" if status == "partial" else "info"),
                           message=msg, created_at=t0))
            if status == "partial":
                db.add(SyncLog(job_id=job_id, level="error", message="[reservations] 검증 실패 격리: 등록되지 않은 시설: 야외무대", created_at=t0))
    db.flush()

    fix_sequences(db)
    recalc_customer_stats(db)
    db.commit()
    return {"customers": next_id, "reservations": len(res_rows), "payments": len(pay_rows), "refunds": len(ref_rows),
            "performances": len(perf_rows), "conversations": len(conv_rows), "messages": len(msg_rows),
            "social_posts": len(post_rows), "campaigns": len(camp_rows)}


def main() -> None:
    parser = argparse.ArgumentParser(description="RODE CRM Demo 데이터 생성")
    parser.add_argument("--reset", action="store_true", help="기존 데이터 삭제 후 재생성")
    parser.add_argument("--if-empty", action="store_true", help="데이터가 없을 때만 생성")
    parser.add_argument("--scale", type=float, default=1.0)
    args = parser.parse_args()
    s = get_settings()
    if not s.demo_mode:
        raise SystemExit("DEMO_MODE=false 인 환경(운영 DB)에서는 가상 데이터를 생성하지 않습니다.")
    with SessionLocal() as db:
        if args.if_empty and is_seeded(db):
            print("이미 데이터가 있어 생성을 건너뜁니다.")
            return
        if args.reset:
            reset_database(db)
        result = seed(db, scale=args.scale)
        print("Demo 데이터 생성 완료:", result)


if __name__ == "__main__":
    main()
