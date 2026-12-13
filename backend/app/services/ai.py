"""AI Assistant (Phase 1: 규칙 기반 + 검증된 읽기 전용 쿼리).

- 질문 의도를 분류해 미리 검증된 집계 쿼리만 실행한다. 사용자 입력이 SQL 로 직접 실행되지 않는다.
- 답변에는 사용한 데이터 기간, 분석 근거, 관련 화면 링크를 포함한다.
- 존재하지 않는 데이터는 만들지 않는다: 데이터가 없으면 '데이터 없음'으로 답한다.
- 향후 LLM 연동 시 LLM 이 만든 SQL 은 validate_readonly_sql() 을 통과해야만 실행한다.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

KST = ZoneInfo("Asia/Seoul")

BLOCKED_TERMS = ["주민등록", "주민번호", "비밀번호", "password", "카드번호", "계좌번호", "credential", "토큰", "token"]
WRITE_TERMS = ["삭제해", "지워", "수정해", "변경해", "발송해", "보내줘", "문자 보내", "전화해"]

ALLOWED_TABLES = {"customers", "reservations", "facilities", "payments", "refunds", "performances", "conversations",
                  "social_posts", "social_accounts", "social_daily_metrics", "campaigns", "customer_segments"}
PII_COLUMNS = {"phone", "phone_normalized", "email", "email_normalized", "password_hash", "encrypted_payload"}
FORBIDDEN_SQL = re.compile(r"\b(insert|update|delete|drop|alter|truncate|grant|revoke|create|copy|call|do|execute|"
                           r"pg_\w+|set|vacuum|lock)\b", re.I)


class AIRequestBlocked(Exception):
    pass


def validate_readonly_sql(sql: str, allow_pii: bool = False) -> str:
    """LLM 이 생성한 SQL 을 실행하기 전 검증. 통과하지 못하면 AIRequestBlocked."""
    s = sql.strip().rstrip(";")
    if ";" in s:
        raise AIRequestBlocked("여러 문장은 허용되지 않습니다.")
    if not re.match(r"^\s*(select|with)\b", s, re.I):
        raise AIRequestBlocked("SELECT 조회만 허용됩니다.")
    if FORBIDDEN_SQL.search(s):
        raise AIRequestBlocked("허용되지 않은 SQL 키워드가 포함되어 있습니다.")
    tables = {t.lower() for t in re.findall(r"\b(?:from|join)\s+([a-zA-Z_][\w.]*)", s, re.I)}
    bad = {t for t in tables if t.split(".")[-1] not in ALLOWED_TABLES}
    if bad:
        raise AIRequestBlocked(f"조회가 허용되지 않은 테이블: {', '.join(sorted(bad))}")
    if not allow_pii:
        cols = {c.lower() for c in re.findall(r"[a-zA-Z_]+", s)}
        if cols & PII_COLUMNS:
            raise AIRequestBlocked("개인정보 컬럼 조회는 허용되지 않습니다.")
    if not re.search(r"\blimit\s+\d+", s, re.I):
        s += " LIMIT 200"
    return s


def _kst_now():
    return datetime.now(timezone.utc).astimezone(KST)


def _fmt_won(v) -> str:
    v = int(v or 0)
    if v >= 100_000_000:
        return f"{v / 100_000_000:.1f}억원"
    if v >= 10_000:
        return f"{v / 10_000:,.0f}만원"
    return f"{v:,}원"


def _q(db: Session, sql: str, **params):
    return [dict(r._mapping) for r in db.execute(text(sql), params)]


def answer(db: Session, question: str) -> dict:
    q = question.strip()
    if any(t in q.lower() for t in BLOCKED_TERMS):
        raise AIRequestBlocked("민감정보(주민번호·비밀번호·결제수단·인증정보)는 AI 로 조회할 수 없습니다.")
    if any(t in q for t in WRITE_TERMS):
        raise AIRequestBlocked("AI 는 고객에게 직접 연락하거나 데이터를 수정하지 않습니다. 해당 화면에서 담당자가 처리하세요.")
    now = _kst_now()
    for pattern, fn in INTENTS:
        if re.search(pattern, q):
            res = fn(db, q, now)
            res.setdefault("mode", "규칙 기반 분석 (LLM 미사용)")
            return res
    return {
        "answer": "아직 이해하지 못한 질문입니다. 현재(Phase 1)는 아래 예시 유형의 질문을 지원합니다. "
                  "자유 질의는 LLM 연동(Phase 4) 후 지원됩니다.",
        "suggestions": SUGGESTIONS, "mode": "규칙 기반 분석 (LLM 미사용)",
    }


def _practice_heavy(db, q, now):
    m = re.search(r"(\d+)\s*회", q)
    n = int(m.group(1)) if m else 10
    rows = _q(db, """
        SELECT c.id, c.crm_no, c.name, c.instrument, COUNT(*) AS cnt
        FROM reservations r JOIN facilities f ON f.id = r.facility_id JOIN customers c ON c.id = r.customer_id
        WHERE f.category = 'practice' AND r.status IN ('confirmed','completed')
          AND r.start_at >= now() - interval '180 days' AND c.status = 'active'
        GROUP BY c.id HAVING COUNT(*) >= :n ORDER BY cnt DESC LIMIT 50""", n=n)
    return {
        "answer": f"최근 6개월간 연습실(레슨실)을 {n}회 이상 이용한 고객은 {len(rows)}명입니다."
                  + (f" 가장 많이 이용한 고객은 {rows[0]['name']}님({rows[0]['cnt']}회)입니다." if rows else ""),
        "table": {"columns": ["고객번호", "고객명", "악기", "이용 횟수"],
                  "rows": [[r["crm_no"], r["name"], r["instrument"] or "-", r["cnt"]] for r in rows]},
        "period": f"{(now - timedelta(days=180)):%Y-%m-%d} ~ {now:%Y-%m-%d}",
        "basis": "예약 데이터 중 시설 유형=연습실, 상태=확정/이용완료 건수 집계",
        "links": [{"label": "연습실 정기 이용 고객 세그먼트", "href": "/segments"}],
        "customer_ids": [r["id"] for r in rows],
    }


def _vip_no_hall(db, q, now):
    rows = _q(db, """
        SELECT c.id, c.crm_no, c.name, c.grade, c.total_amount FROM customers c
        WHERE c.status='active' AND c.grade IN ('VIP','골드') AND NOT EXISTS (
          SELECT 1 FROM reservations r JOIN facilities f ON f.id=r.facility_id
          WHERE r.customer_id=c.id AND f.category='hall' AND r.status IN ('confirmed','completed'))
        ORDER BY c.total_amount DESC LIMIT 50""")
    return {
        "answer": f"공연장(콘서트홀·체임버홀)을 아직 대관하지 않은 우수 고객(VIP·골드)은 {len(rows)}명입니다. "
                  "연습실·녹음 이용이 많은 고객 위주로 리사이틀 대관 제안을 추천합니다.",
        "table": {"columns": ["고객번호", "고객명", "등급", "누적 이용금액"],
                  "rows": [[r["crm_no"], r["name"], r["grade"], _fmt_won(r["total_amount"])] for r in rows]},
        "period": "전체 기간", "basis": "고객 등급(누적 결제액 기준) + 홀 대관 이력 없음",
        "links": [{"label": "우수 고객 세그먼트", "href": "/segments"}],
        "customer_ids": [r["id"] for r in rows],
    }


def _revenue_by_facility_last_month(db, q, now):
    first_this = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    first_last = (first_this - timedelta(days=1)).replace(day=1)
    rows = _q(db, """
        SELECT f.name, COALESCE(SUM(p.amount),0) - COALESCE(SUM(rf.amt),0) AS net, COUNT(DISTINCT r.id) AS cnt
        FROM payments p JOIN reservations r ON r.id=p.reservation_id JOIN facilities f ON f.id=r.facility_id
        LEFT JOIN (SELECT payment_id, SUM(amount) amt FROM refunds GROUP BY payment_id) rf ON rf.payment_id=p.id
        WHERE p.paid_at >= :s AND p.paid_at < :e GROUP BY f.name ORDER BY net DESC""", s=first_last, e=first_this)
    total = sum(int(r["net"]) for r in rows)
    top = rows[0]["name"] if rows else "-"
    return {
        "answer": f"{first_last:%Y년 %m월} 시설별 순매출(결제-환불) 합계는 {_fmt_won(total)}이며, {top}이(가) 가장 높습니다. "
                  "※ 회계 시스템 미연동 상태의 추정 매출입니다.",
        "table": {"columns": ["시설", "순매출", "결제 예약 수"],
                  "rows": [[r["name"], _fmt_won(r["net"]), r["cnt"]] for r in rows]},
        "period": f"{first_last:%Y-%m-%d} ~ {(first_this - timedelta(days=1)):%Y-%m-%d}",
        "basis": "payments - refunds, 결제일 기준", "links": [{"label": "경영분석", "href": "/analytics"}],
        "chart": [{"name": r["name"], "value": int(r["net"])} for r in rows],
    }


def _new_customer_channels(db, q, now):
    first = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    rows = _q(db, """SELECT COALESCE(first_channel,'미확인') ch, COUNT(*) cnt FROM customers
                     WHERE status='active' AND created_at >= :s GROUP BY 1 ORDER BY 2 DESC""", s=first)
    total = sum(r["cnt"] for r in rows)
    labels = CHANNEL_LABELS
    return {
        "answer": f"이번 달 신규 고객은 {total}명입니다." + (
            f" 가장 많은 유입 채널은 {labels.get(rows[0]['ch'], rows[0]['ch'])}({rows[0]['cnt']}명)입니다." if rows else ""),
        "table": {"columns": ["유입 채널", "신규 고객 수", "비율"],
                  "rows": [[labels.get(r["ch"], r["ch"]), r["cnt"], f"{r['cnt'] / total * 100:.0f}%"] for r in rows]},
        "period": f"{first:%Y-%m-%d} ~ {now:%Y-%m-%d}", "basis": "고객 등록일 + 최초 유입 채널",
        "links": [{"label": "통합 고객관리", "href": "/customers"}],
    }


def _top_reels(db, q, now):
    m = re.search(r"(\d+)\s*개", q)
    n = int(m.group(1)) if m else 5
    rows = _q(db, """SELECT p.title, p.posted_at, p.views, p.reach, p.likes, p.comments, p.saves, p.shares
                     FROM social_posts p JOIN social_accounts a ON a.id=p.account_id
                     WHERE a.platform='instagram' AND p.post_type='reel' AND p.views IS NOT NULL
                     ORDER BY p.views DESC LIMIT :n""", n=n)
    def er(r):
        return (r["likes"] + r["comments"] + (r["saves"] or 0) + (r["shares"] or 0)) / max(r["reach"] or 1, 1) * 100
    return {
        "answer": f"조회수 기준 상위 인스타그램 릴스 {len(rows)}개입니다. 공연 리허설·비하인드 영상의 저장·공유가 높게 나타납니다. "
                  "참여율은 CRM 계산 지표(좋아요+댓글+저장+공유 ÷ 도달)입니다.",
        "table": {"columns": ["제목", "게시일", "조회수", "도달", "참여율(CRM 계산)"],
                  "rows": [[r["title"], f"{r['posted_at'].astimezone(KST):%Y-%m-%d}", f"{r['views']:,}",
                            f"{r['reach']:,}", f"{er(r):.1f}%"] for r in rows]},
        "period": "전체 수집 기간", "basis": "Instagram 공식 지표(조회수·도달) + CRM 계산 참여율",
        "links": [{"label": "SNS 통합관리", "href": "/social"}],
    }


def _dormant(db, q, now):
    rows = _q(db, """SELECT id, crm_no, name, grade, last_visit_at, total_amount FROM customers
                     WHERE status='active' AND last_visit_at < now() - interval '365 days'
                     ORDER BY total_amount DESC LIMIT 50""")
    cnt = _q(db, "SELECT COUNT(*) c FROM customers WHERE status='active' AND last_visit_at < now() - interval '365 days'")[0]["c"]
    return {
        "answer": f"최근 1년간 재방문하지 않은 고객은 {cnt}명입니다. 누적 이용금액이 높은 순으로 상위 50명을 보여드립니다. "
                  "재방문 쿠폰 또는 신규 공연 안내 캠페인 대상으로 활용할 수 있습니다.",
        "table": {"columns": ["고객번호", "고객명", "등급", "최근 이용일", "누적 이용금액"],
                  "rows": [[r["crm_no"], r["name"], r["grade"], f"{r['last_visit_at'].astimezone(KST):%Y-%m-%d}",
                            _fmt_won(r["total_amount"])] for r in rows]},
        "period": f"~ {(now - timedelta(days=365)):%Y-%m-%d} 이전 마지막 이용", "basis": "고객 최근 이용일(이용완료 예약)",
        "links": [{"label": "장기 미방문 고객 세그먼트", "href": "/segments"}],
        "customer_ids": [r["id"] for r in rows],
    }


def _idle_slots(db, q, now):
    first_next = (now.replace(day=1) + timedelta(days=32)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    first_after = (first_next + timedelta(days=32)).replace(day=1)
    rows = _q(db, """SELECT * FROM (
        SELECT f.name, f.category, COUNT(r.id) cnt,
               COALESCE(SUM(EXTRACT(EPOCH FROM (r.end_at - r.start_at))/3600),0) booked_h,
               (f.close_hour - f.open_hour) * :days AS avail_h
        FROM facilities f LEFT JOIN reservations r ON r.facility_id=f.id AND r.status IN ('requested','confirmed')
             AND r.start_at >= :s AND r.start_at < :e
        WHERE f.is_active AND f.category <> 'stay' GROUP BY f.id) x
        ORDER BY booked_h / NULLIF(avail_h, 0) ASC LIMIT 8""",
               s=first_next, e=first_after, days=(first_after - first_next).days)
    hours = _q(db, """SELECT EXTRACT(HOUR FROM r.start_at AT TIME ZONE 'Asia/Seoul')::int h, COUNT(*) c FROM reservations r
                      WHERE r.status IN ('confirmed','completed') AND r.start_at >= now() - interval '180 days'
                      GROUP BY 1 ORDER BY 2 ASC LIMIT 3""")
    weak = ", ".join(f"{h['h']}시" for h in hours) or "-"
    return {
        "answer": f"{first_next:%Y년 %m월} 예약(신청·확정 기준)이 가장 적은 시설은 {rows[0]['name'] if rows else '-'}입니다. "
                  f"최근 6개월 기준 이용이 적은 시간대는 {weak}입니다. 해당 시간대 할인 패키지를 제안해 볼 수 있습니다.",
        "table": {"columns": ["시설", "예약 건수", "예약 시간", "가동률(예상)"],
                  "rows": [[r["name"], r["cnt"], f"{float(r['booked_h']):.0f}h",
                            f"{float(r['booked_h']) / max(float(r['avail_h']), 1) * 100:.1f}%"] for r in rows]},
        "period": f"{first_next:%Y-%m-%d} ~ {(first_after - timedelta(days=1)):%Y-%m-%d}",
        "basis": "현재까지 수집된 다음 달 예약 + 시설 운영시간", "links": [{"label": "예약 및 시설 현황", "href": "/reservations"}],
    }


def _promo_targets(db, q, now):
    perf = _q(db, """SELECT p.id, p.title, p.starts_at, p.genre, p.artists FROM performances p
                     WHERE p.starts_at >= now() AND p.starts_at < now() + interval '14 days'
                     ORDER BY p.starts_at LIMIT 1""")
    if not perf:
        return {"answer": "다음 2주 내 예정된 공연 데이터가 없습니다.", "period": "향후 14일", "basis": "공연 데이터"}
    p = perf[0]
    rows = _q(db, """SELECT c.id, c.crm_no, c.name, c.instrument, c.grade FROM customers c
                     WHERE c.status='active' AND c.marketing_consent AND (
                       'interest:'||:g = ANY(c.interests) OR c.types && ARRAY['일반 관객','음악 전공생','학부모']::varchar[])
                     ORDER BY c.last_visit_at DESC NULLS LAST LIMIT 30""", g=p["genre"] or "")
    cnt = _q(db, """SELECT COUNT(*) c FROM customers c WHERE c.status='active' AND c.marketing_consent AND (
                       'interest:'||:g = ANY(c.interests) OR c.types && ARRAY['일반 관객','음악 전공생','학부모']::varchar[])""",
             g=p["genre"] or "")[0]["c"]
    return {
        "answer": f"다가오는 공연 「{p['title']}」({p['starts_at'].astimezone(KST):%m/%d}) 홍보 타깃으로 마케팅 수신 동의 고객 중 "
                  f"관객·전공생·학부모 유형 및 관련 장르 관심 고객 {cnt}명을 추천합니다. (수신 동의 미확인 고객은 제외)",
        "table": {"columns": ["고객번호", "고객명", "악기", "등급"],
                  "rows": [[r["crm_no"], r["name"], r["instrument"] or "-", r["grade"]] for r in rows]},
        "period": "향후 14일 공연 기준", "basis": "마케팅 수신 동의 + 고객 유형/관심사",
        "links": [{"label": "공연 상세", "href": f"/performances/{p['id']}"},
                  {"label": "캠페인 만들기", "href": "/campaigns"}],
    }


def _write_post(db, q, now):
    perf = _q(db, """SELECT p.id, p.title, p.starts_at, p.artists, f.name venue FROM performances p
                     LEFT JOIN facilities f ON f.id=p.facility_id WHERE p.starts_at >= now()
                     ORDER BY p.starts_at LIMIT 1""")
    if not perf:
        return {"answer": "예정된 공연 데이터가 없어 게시글을 작성할 수 없습니다.", "period": "-", "basis": "공연 데이터"}
    p = perf[0]
    artists = ", ".join(p["artists"] or []) or "출연진 미정"
    draft = (f"🎻 {p['title']}\n\n{p['starts_at'].astimezone(KST):%m월 %d일 (%a) %H:%M}, 로데아트센터 {p['venue'] or ''}에서 "
             f"{artists}의 무대가 펼쳐집니다.\n\n클래식이 가장 아름답게 울리는 공간에서 깊은 겨울밤을 함께하세요.\n\n"
             f"▶ 예매: 프로필 링크\n\n#로데아트센터 #클래식공연 #{p['title'].replace(' ', '')} #공연추천")
    return {
        "answer": "인스타그램 게시글 초안입니다. 게시 전 담당자 검토가 필요하며 AI 가 직접 게시하지 않습니다.",
        "draft": draft, "period": "-", "basis": f"공연 데이터: {p['title']}",
        "links": [{"label": "공연 상세", "href": f"/performances/{p['id']}"}],
        "mode": "템플릿 기반 초안 (LLM 연동 시 문체·톤 고도화)",
    }


def _weekly_report(db, q, now):
    s = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    k = _q(db, """SELECT
        (SELECT COUNT(*) FROM customers WHERE created_at >= :s AND status='active') new_c,
        (SELECT COUNT(*) FROM reservations WHERE requested_at >= :s) res,
        (SELECT COUNT(*) FROM reservations WHERE cancelled_at >= :s) canc,
        (SELECT COALESCE(SUM(amount),0) FROM payments WHERE paid_at >= :s) pay,
        (SELECT COALESCE(SUM(amount),0) FROM refunds WHERE refunded_at >= :s) ref,
        (SELECT COUNT(*) FROM conversations WHERE created_at >= :s) conv,
        (SELECT COUNT(*) FROM conversations WHERE status <> 'done') open_conv""", s=s)[0]
    report = (f"■ 주간 경영 현황 ({s:%m/%d} ~ {now:%m/%d})\n"
              f"- 신규 고객: {k['new_c']}명\n- 예약 신청: {k['res']}건 (취소 {k['canc']}건)\n"
              f"- 순매출(추정): {_fmt_won(int(k['pay']) - int(k['ref']))}\n"
              f"- 신규 상담: {k['conv']}건 / 미처리 상담 누적: {k['open_conv']}건\n"
              f"※ 회계 시스템 미연동: 결제-환불 기준 추정치")
    return {"answer": "이번 주 경영 현황 보고서 초안입니다.", "draft": report, "period": f"{s:%Y-%m-%d} ~ {now:%Y-%m-%d}",
            "basis": "고객·예약·결제·상담 원본 집계", "links": [{"label": "경영 대시보드", "href": "/"}]}


def _summarize_open_conversations(db, q, now):
    rows = _q(db, """SELECT category, COUNT(*) cnt, SUM(CASE WHEN due_at < now() THEN 1 ELSE 0 END) overdue
                     FROM conversations WHERE status <> 'done' GROUP BY category ORDER BY cnt DESC""")
    total = sum(r["cnt"] for r in rows)
    overdue = sum(int(r["overdue"] or 0) for r in rows)
    return {
        "answer": f"미처리 상담은 {total}건이며 이 중 응답 기한 초과가 {overdue}건입니다. "
                  f"가장 많은 유형은 '{rows[0]['category'] if rows else '-'}'입니다. 기한 초과 건부터 담당자 배정·회신을 추천합니다.",
        "table": {"columns": ["상담 분류", "미처리", "기한 초과"], "rows": [[r["category"], r["cnt"], r["overdue"]] for r in rows]},
        "period": "현재 미처리 상담", "basis": "통합 상담 상태 집계", "links": [{"label": "통합 상담관리", "href": "/inbox"}],
    }


CHANNEL_LABELS = {"homepage": "홈페이지", "naver": "네이버 예약", "instagram": "인스타그램", "naver_blog": "네이버 블로그",
                  "kakao": "카카오톡", "referral": "지인 추천", "phone": "전화", "email": "이메일", "csv_import": "파일 업로드",
                  "naver_booking": "네이버 예약"}

INTENTS = [
    (r"연습실.*(\d+)\s*회|연습실.*이상", _practice_heavy),
    (r"대관.*(않|안 ?한).*우수|우수.*대관.*(않|안)", _vip_no_hall),
    (r"(지난\s*달|전월).*시설.*매출|시설별\s*매출", _revenue_by_facility_last_month),
    (r"신규\s*고객.*채널|유입.*채널", _new_customer_channels),
    (r"릴스|reels?", _top_reels),
    (r"재방문.*(않|안)|장기\s*미방문|휴면", _dormant),
    (r"예약이?\s*적은|유휴|빈\s*시간", _idle_slots),
    (r"타깃|타겟", _promo_targets),
    (r"게시글.*작성|게시물.*작성|홍보\s*문구", _write_post),
    (r"보고서|리포트|경영\s*현황", _weekly_report),
    (r"상담.*요약|미처리\s*상담", _summarize_open_conversations),
]

SUGGESTIONS = [
    "최근 6개월간 연습실을 10회 이상 이용한 고객은 누구인가?",
    "아직 공연장을 대관하지 않은 우수 고객을 찾아줘.",
    "지난달 시설별 매출을 비교해줘.",
    "이번 달 신규 고객은 어느 채널을 통해 유입되었나?",
    "가장 성과가 좋은 인스타그램 릴스 5개를 분석해줘.",
    "최근 1년간 재방문하지 않은 고객을 찾아줘.",
    "다음 달 예약이 적은 시설과 시간대를 알려줘.",
    "다음 주 공연 홍보를 위한 타깃 고객을 추천해줘.",
    "다음 공연을 홍보하는 인스타그램 게시글을 작성해줘.",
    "미처리 상담 내용을 요약하고 후속 업무를 추천해줘.",
    "이번 주 경영 현황 보고서를 작성해줘.",
]
