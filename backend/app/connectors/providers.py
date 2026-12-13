"""외부 시스템별 Connector.

각 시스템마다
- `XxxConnector`  : 실제 연동용. 인증정보·API 명세가 확보되기 전에는 NotConfiguredError.
- `XxxDemoConnector`: Demo Mode 전용 가상 데이터 공급 어댑터.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from app.connectors.base import (
    AuthExpiredError,
    BaseConnector,
    Capability,
    ConnectorInfo,
    FetchResult,
    NotConfiguredError,
)
from app.demo import pools

FACILITY_CODES = ["concert_hall", "chamber_hall", "orchestra_room"] + [f"lesson_{i:02d}" for i in range(1, 12)] + \
    ["multipurpose", "rode_stay", "studio"]


# ---------------------------------------------------------------- 기존 홈페이지 / 대관 시스템
class HomepageConnector(BaseConnector):
    source = "homepage"
    info = ConnectorInfo(
        code="homepage", name="기존 홈페이지·대관 시스템", category="예약/회원", method="rest_api",
        capabilities=[
            Capability("customers", "회원 기본정보·수신 동의"),
            Capability("reservations", "대관 신청·변경·취소·확정"),
            Capability("conversations", "1:1 고객 문의"),
            Capability("performances", "공연정보", available=False, note="필드 매핑 확정 후"),
        ],
        readiness=["기존 개발사 API 명세 또는 읽기 전용 DB 계정", "DB ERD·테이블 명세", "비식별 샘플 데이터",
                   "개인정보 처리 위탁 계약 확인"],
    )

    def validate_credentials(self) -> bool:
        s = self.settings
        return bool(s and s.homepage_api_base_url and s.homepage_api_token)

    def fetch_data(self, resource, cursor):
        self.connect()
        # API 명세가 확인되기 전까지 엔드포인트를 임의로 확정하지 않는다.
        raise NotConfiguredError("기존 홈페이지 API 명세 확인 후 구현 예정 (docs/integrations.md 참고)")


class HomepageDemoConnector(HomepageConnector):
    """가상 신규 회원·대관 신청·문의를 매 동기화마다 몇 건씩 공급한다.

    - 이전 페이지의 마지막 레코드를 다시 보내 중복 방지(skipped)를 시연한다.
    - 일부 레코드는 기존 고객의 전화번호를 사용해 '고객 식별 통합'을 시연한다.
    """

    def validate_credentials(self) -> bool:
        return True

    def fetch_data(self, resource, cursor):
        n = int(cursor or 0)
        rng = random.Random(f"homepage-{resource}-{n}")
        now = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)  # 결정적 데모 데이터
        recs = []
        start = max(0, n - 1)  # 직전 레코드 1건 재전송
        count = rng.randint(3, 6)
        for i in range(start, n + count):
            r2 = random.Random(f"hp-{resource}-{i}")
            if resource == "customers":
                recs.append({"external_id": f"HPM-{90000 + i}", "name": pools.person_name(r2),
                             "phone": pools.phone(r2), "email": pools.email(r2, 90000 + i),
                             "types": [r2.choice(pools.CUSTOMER_TYPES[:3])], "marketing_consent": r2.random() < 0.6,
                             "first_channel": "homepage", "created_at": (now - timedelta(hours=i % 24)).isoformat()})
            elif resource == "reservations":
                day = now + timedelta(days=r2.randint(3, 40))
                st = day.replace(hour=r2.choice([10, 13, 15, 19]), minute=0, second=0, microsecond=0)
                fac = r2.choice(FACILITY_CODES[:3] + ["multipurpose"])
                recs.append({"external_id": f"HPR-{70000 + i}", "facility_code": fac, "status": "requested",
                             "channel": "homepage", "start_at": st.isoformat(),
                             "end_at": (st + timedelta(hours=3)).isoformat(),
                             "amount": r2.choice([450000, 900000, 1800000]),
                             "customer_external_id": f"HPM-{90000 + i}", "customer_name": pools.person_name(r2),
                             "customer_phone": pools.phone(r2), "requested_at": now.isoformat()})
            elif resource == "conversations":
                cat, subj, body = r2.choice(pools.INQUIRY_TEMPLATES)
                recs.append({"external_id": f"HPQ-{50000 + i}", "channel": "homepage", "category": cat,
                             "subject": subj.format(facility="체임버홀", perf="가을 리사이틀"),
                             "body": body.format(facility="체임버홀", day=r2.randint(1, 28), n=r2.randint(30, 200),
                                                 perf="가을 리사이틀", inst="피아노"),
                             "sender": pools.person_name(r2), "customer_phone": pools.phone(r2),
                             "created_at": (now - timedelta(minutes=10 * i % 600)).isoformat()})
        return FetchResult(records=recs, next_cursor=str(n + count), has_more=False)

    def normalize_data(self, resource, raw):
        return raw


# ---------------------------------------------------------------- 네이버 예약 / 스마트플레이스
class NaverBookingConnector(BaseConnector):
    source = "naver_booking"
    info = ConnectorInfo(
        code="naver_booking", name="네이버 예약·스마트플레이스", category="예약", method="file",
        capabilities=[
            Capability("reservations", "예약·결제·취소 내역 (관리자 다운로드 파일)"),
            Capability("customers", "예약자 정보 (파일 내 포함 범위)"),
            Capability("place_stats", "방문·예약 통계", available=False, note="공식 제공 범위 확인 필요"),
        ],
        readiness=["네이버 예약 관리자 다운로드 자료 형식 확인", "공식 API 제공 여부 확인 (비공식 API 사용 금지)"],
    )

    def validate_credentials(self) -> bool:
        return False

    def fetch_data(self, resource, cursor):
        raise NotConfiguredError("네이버 예약은 공식 API 확인 전까지 '데이터 업로드' 메뉴의 Excel/CSV 파일로 수집합니다.")


# ---------------------------------------------------------------- 인스타그램
class InstagramConnector(BaseConnector):
    source = "instagram"
    info = ConnectorInfo(
        code="instagram", name="Instagram (Meta 공식 API)", category="SNS", method="rest_api",
        capabilities=[
            Capability("social_posts", "게시물·릴스 및 공식 인사이트 지표"),
            Capability("social_metrics", "팔로워·도달 일별 지표"),
            Capability("conversations", "DM·댓글 상담 (메시지 권한 승인 시)"),
        ],
        readiness=["프로페셔널(비즈니스) 계정 전환", "Meta Business 관리자 권한", "Meta 앱 검수 및 권한 승인",
                   "장기 액세스 토큰 발급"],
    )

    def validate_credentials(self) -> bool:
        s = self.settings
        return bool(s and s.instagram_access_token and s.instagram_business_account_id)

    def fetch_data(self, resource, cursor):
        self.connect()
        raise NotConfiguredError("Instagram Graph API 실제 호출은 앱 권한 승인 후 Phase 2 에서 활성화됩니다.")


class InstagramDemoConnector(InstagramConnector):
    def validate_credentials(self) -> bool:
        return True

    def fetch_data(self, resource, cursor):
        n = int(cursor or 0)
        now = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)  # 결정적 데모 데이터
        recs = []
        count = 2
        for i in range(max(0, n - 1), n + count):
            r2 = random.Random(f"ig-{resource}-{i}")
            if resource == "social_posts":
                recs.append({"external_id": f"IG-DEMO-{i}", "platform": "instagram",
                             "post_type": r2.choice(["reel", "post", "carousel"]),
                             "title": f"[데모] {r2.choice(pools.PERF_ADJ)} {r2.choice(pools.PERF_NOUN)} 하이라이트",
                             "posted_at": (now - timedelta(hours=6 * (n + count - i))).isoformat(),
                             "url": f"https://www.instagram.com/p/demo{i}/",
                             "views": r2.randint(800, 9000) + i * 10, "reach": r2.randint(600, 7000),
                             "likes": r2.randint(40, 600), "comments": r2.randint(0, 40), "saves": r2.randint(0, 80),
                             "shares": r2.randint(0, 50)})
            elif resource == "conversations":
                handle = r2.choice(pools.IG_HANDLES) + str(r2.randint(1, 99))
                cat, subj, body = r2.choice(pools.INQUIRY_TEMPLATES)
                recs.append({"external_id": f"IGDM-{i}", "channel": "instagram_dm", "category": cat,
                             "subject": subj.format(facility="콘서트홀", perf="겨울 갈라 콘서트"),
                             "body": body.format(facility="콘서트홀", day=12, n=80, perf="겨울 갈라 콘서트",
                                                 inst="첼로"),
                             "sender": "@" + handle, "external_profile": "@" + handle,
                             "source_url": "https://www.instagram.com/direct/inbox/",
                             "created_at": (now - timedelta(minutes=30 * i % 900)).isoformat()})
        return FetchResult(records=recs, next_cursor=str(n + count))


# ---------------------------------------------------------------- 네이버 블로그
class NaverBlogConnector(BaseConnector):
    source = "naver_blog"
    info = ConnectorInfo(
        code="naver_blog", name="네이버 블로그", category="SNS", method="file",
        capabilities=[Capability("social_posts", "게시글 목록·조회수 (관리자 통계 파일)"),
                      Capability("search_keywords", "검색 유입 키워드", available=False, note="통계 파일 업로드")],
        readiness=["블로그 관리자 통계 다운로드 권한", "게시글-공연 연결 기준 협의"],
    )

    def validate_credentials(self) -> bool:
        return False

    def fetch_data(self, resource, cursor):
        raise NotConfiguredError("네이버 블로그 통계는 실시간 API 가 없어 파일 업로드/수동 입력으로 관리합니다.")


# ---------------------------------------------------------------- 카카오톡 채널
class KakaoChannelConnector(BaseConnector):
    source = "kakao"
    info = ConnectorInfo(
        code="kakao_channel", name="카카오톡 채널", category="상담/메시지", method="rest_api",
        capabilities=[Capability("conversations", "상담 이력 (승인된 비즈니스 파트너 경유)"),
                      Capability("campaign_stats", "친구 수·메시지 발송 결과", available=False)],
        readiness=["카카오 비즈니스 채널 관리자 권한", "상담 도구(상담톡 등) 사용 현황 및 공식 연동 범위",
                   "알림톡/친구톡 발송 대행사 계약"],
    )

    def validate_credentials(self) -> bool:
        return bool(self.settings and self.settings.kakao_channel_api_key)

    def fetch_data(self, resource, cursor):
        raise AuthExpiredError("카카오 채널 인증정보가 없거나 만료되었습니다. 관리자 권한 확인이 필요합니다.")


class KakaoDemoConnector(KakaoChannelConnector):
    """데모: '인증 만료' 상태를 시연한다."""

    def validate_credentials(self) -> bool:
        return False


# ---------------------------------------------------------------- 유튜브
class YouTubeConnector(BaseConnector):
    source = "youtube"
    info = ConnectorInfo(
        code="youtube", name="YouTube", category="SNS", method="rest_api",
        capabilities=[Capability("social_posts", "영상·쇼츠 및 조회 지표"),
                      Capability("social_metrics", "구독자·시청시간 (Analytics API)")],
        readiness=["공식 채널 운영 여부 확인", "Google Cloud 프로젝트 및 OAuth 동의"],
    )

    def validate_credentials(self) -> bool:
        return bool(self.settings and self.settings.youtube_api_key)

    def fetch_data(self, resource, cursor):
        self.connect()
        raise NotConfiguredError("YouTube 채널 운영 여부 확인 후 활성화합니다.")


# ---------------------------------------------------------------- 이메일
class EmailConnector(BaseConnector):
    source = "email"
    info = ConnectorInfo(
        code="email", name="업무용 이메일", category="상담", method="rest_api",
        capabilities=[Capability("conversations", "고객 문의 메일 (스레드 단위 상담)")],
        readiness=["사용 중인 메일 환경 확인 (Gmail/Microsoft 365/IMAP)", "수집 대상 메일함 범위 합의"],
    )

    def validate_credentials(self) -> bool:
        return bool(self.settings and self.settings.email_imap_host)

    def fetch_data(self, resource, cursor):
        self.connect()
        raise NotConfiguredError("메일 환경 확인 후 구현 예정")


class EmailDemoConnector(EmailConnector):
    def validate_credentials(self) -> bool:
        return True

    def fetch_data(self, resource, cursor):
        n = int(cursor or 0)
        now = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)  # 결정적 데모 데이터
        recs = []
        for i in range(n, n + 2):
            r2 = random.Random(f"mail-{i}")
            cat, subj, body = r2.choice(pools.INQUIRY_TEMPLATES)
            recs.append({"external_id": f"MAIL-THREAD-{i}", "channel": "email", "category": cat,
                         "subject": subj.format(facility="오케스트라실", perf="신년음악회"),
                         "body": body.format(facility="오케스트라실", day=5, n=60, perf="신년음악회", inst="바이올린"),
                         "sender": pools.person_name(r2), "customer_email": pools.email(r2, 80000 + i),
                         "created_at": (now - timedelta(minutes=45 * i % 1200)).isoformat()})
        return FetchResult(records=recs, next_cursor=str(n + 2))


# ---------------------------------------------------------------- 홈페이지 방문통계
class GA4Connector(BaseConnector):
    source = "ga4"
    info = ConnectorInfo(
        code="ga4", name="홈페이지 방문통계 (GA4)", category="웹 분석", method="rest_api",
        capabilities=[Capability("web_analytics", "방문자·유입·인기 페이지·예약 버튼 클릭")],
        readiness=["GA4 설치 여부 확인", "고객사·기존 개발사 승인 후 최소 추적 설정", "서비스 계정 권한"],
    )

    def validate_credentials(self) -> bool:
        return bool(self.settings and self.settings.ga4_property_id)

    def fetch_data(self, resource, cursor):
        self.connect()
        raise NotConfiguredError("GA4 설치 여부 확인 전")


# ---------------------------------------------------------------- CSV/Excel
class FileImportConnector(BaseConnector):
    source = "csv_import"
    info = ConnectorInfo(
        code="file_import", name="Excel·CSV 업로드", category="파일", method="manual",
        capabilities=[Capability("customers", "고객 명단"), Capability("reservations", "예약·대관·결제 내역"),
                      Capability("conversations", "상담 이력"), Capability("social_posts", "SNS·블로그 성과")],
        readiness=[],
    )

    def validate_credentials(self) -> bool:
        return True

    def fetch_data(self, resource, cursor):
        raise NotConfiguredError("파일 업로드는 '데이터 업로드' 화면에서 진행합니다.")


REAL = {c.info.code: c for c in [HomepageConnector, NaverBookingConnector, InstagramConnector, NaverBlogConnector,
                                 KakaoChannelConnector, YouTubeConnector, EmailConnector, GA4Connector,
                                 FileImportConnector]}
DEMO = {"homepage": HomepageDemoConnector, "instagram": InstagramDemoConnector, "email": EmailDemoConnector,
        "kakao_channel": KakaoDemoConnector}


def get_connector(code: str, demo_mode: bool, settings=None, credentials: dict | None = None) -> BaseConnector:
    cls = REAL[code]
    real = cls(credentials, settings)
    if demo_mode and code in DEMO and not real.validate_credentials():
        return DEMO[code](credentials, settings)
    return real
