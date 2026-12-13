"""CSV/Excel 업로드.

흐름: 파일 선택 → 시트 선택 → 데이터 유형 → 필드 자동 인식 → 매핑 → 미리보기 → 유효성 검증 → 중복 확인 → 등록 승인 → 결과
"""
from __future__ import annotations

import csv
import hashlib
import io
from datetime import date, datetime, timezone

from openpyxl import load_workbook
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    Conversation,
    Customer,
    CustomerExternalId,
    ExternalRecordMapping,
    ImportError_,
    ImportJob,
    Message,
    Payment,
    Refund,
    Reservation,
    ReservationStatusHistory,
    SocialPost,
)
from app.services.ingest import HANDLERS, IngestContext, ValidationError, _facility, _mapping, parse_dt, resolve_customer
from app.services.normalize import normalize_email, normalize_phone
from app.services.stats import recalc_customer_stats

# CRM 표준 필드 정의: field -> (라벨, 필수 여부, 자동 인식용 동의어)
FIELDS: dict[str, dict[str, tuple[str, bool, list[str]]]] = {
    "customers": {
        "external_id": ("원본 회원번호", False, ["회원번호", "회원id", "아이디", "고객번호", "id", "member_id"]),
        "name": ("고객명", True, ["이름", "성명", "고객명", "name", "회원명", "단체명"]),
        "phone": ("연락처", False, ["전화번호", "휴대폰", "연락처", "핸드폰", "phone", "mobile"]),
        "email": ("이메일", False, ["이메일", "email", "e-mail", "메일"]),
        "kind": ("개인/단체", False, ["구분", "회원구분", "개인단체"]),
        "types": ("고객 유형", False, ["고객유형", "유형", "type"]),
        "organization_name": ("소속기관", False, ["소속", "소속기관", "학교", "단체"]),
        "instrument": ("악기", False, ["악기", "전공악기", "instrument"]),
        "major": ("전공", False, ["전공", "major"]),
        "region": ("지역", False, ["지역", "주소", "region"]),
        "marketing_consent": ("마케팅 수신 동의", False, ["수신동의", "마케팅동의", "마케팅수신동의", "광고수신"]),
        "created_at": ("가입일", False, ["가입일", "등록일", "created_at", "가입일시"]),
    },
    "reservations": {
        "external_id": ("예약번호", True, ["예약번호", "주문번호", "예약id", "booking_id", "신청번호"]),
        "customer_name": ("예약자명", False, ["예약자", "예약자명", "신청자", "이름", "성명"]),
        "customer_phone": ("예약자 연락처", False, ["연락처", "전화번호", "휴대폰", "예약자연락처"]),
        "customer_email": ("예약자 이메일", False, ["이메일", "email"]),
        "facility": ("이용 시설", True, ["시설", "이용시설", "상품명", "공간", "facility", "룸"]),
        "start_at": ("이용 시작일시", True, ["이용일시", "이용시작", "시작일시", "이용일", "start", "예약일시"]),
        "end_at": ("이용 종료일시", False, ["이용종료", "종료일시", "end"]),
        "status": ("예약 상태", False, ["상태", "예약상태", "status"]),
        "amount": ("예약금액", False, ["예약금액", "금액", "이용금액", "amount"]),
        "paid_amount": ("결제금액", False, ["결제금액", "실결제금액", "결제액", "paid"]),
        "refund_amount": ("환불금액", False, ["환불금액", "환불액", "refund"]),
        "requested_at": ("신청일시", False, ["신청일", "신청일시", "예약신청일", "주문일시"]),
        "channel": ("유입 채널", False, ["채널", "유입경로", "예약경로"]),
        "note": ("요청사항", False, ["요청사항", "메모", "비고"]),
    },
    "conversations": {
        "external_id": ("상담 ID", True, ["상담번호", "문의번호", "id", "티켓번호"]),
        "channel": ("상담 채널", False, ["채널", "상담채널", "channel"]),
        "category": ("상담 분류", False, ["분류", "유형", "카테고리", "category"]),
        "subject": ("제목", True, ["제목", "문의제목", "subject"]),
        "body": ("내용", False, ["내용", "문의내용", "본문", "body"]),
        "sender": ("문의자", False, ["문의자", "작성자", "이름", "고객명"]),
        "customer_phone": ("문의자 연락처", False, ["연락처", "전화번호", "휴대폰"]),
        "customer_email": ("문의자 이메일", False, ["이메일", "email"]),
        "created_at": ("접수일시", False, ["접수일", "작성일", "문의일시", "등록일"]),
        "status": ("상태", False, ["상태", "처리상태"]),
    },
    "social_posts": {
        "external_id": ("게시물 ID", False, ["게시물id", "post_id", "id"]),
        "platform": ("플랫폼", False, ["플랫폼", "채널", "platform"]),
        "post_type": ("콘텐츠 유형", False, ["유형", "콘텐츠유형", "type"]),
        "title": ("제목", True, ["제목", "게시글", "캡션", "title"]),
        "url": ("URL", False, ["url", "링크", "게시글url", "주소"]),
        "posted_at": ("게시일", True, ["게시일", "작성일", "날짜", "date", "posted_at"]),
        "views": ("조회수", False, ["조회수", "views", "재생수"]),
        "reach": ("도달", False, ["도달", "reach"]),
        "likes": ("좋아요·공감", False, ["좋아요", "공감", "likes"]),
        "comments": ("댓글", False, ["댓글", "comments"]),
        "saves": ("저장", False, ["저장", "saves"]),
        "shares": ("공유", False, ["공유", "shares"]),
    },
}

STATUS_MAP_CONV = {"신규": "new", "접수": "new", "확인중": "checking", "진행": "in_progress", "진행중": "in_progress",
                   "대기": "waiting_customer", "완료": "done", "답변완료": "done"}
CHANNEL_MAP_CONV = {"홈페이지": "homepage", "인스타그램": "instagram_dm", "카카오": "kakao", "카카오톡": "kakao",
                    "이메일": "email", "전화": "phone", "방문": "visit"}
PLATFORM_MAP = {"인스타그램": "instagram", "블로그": "naver_blog", "네이버블로그": "naver_blog", "유튜브": "youtube"}


def _key(s: str) -> str:
    return str(s).replace(" ", "").replace("_", "").lower()


def parse_file(filename: str, content: bytes, sheet: str | None = None) -> tuple[list[str], list[str], list[dict]]:
    """→ (sheets, headers, rows)"""
    name = filename.lower()
    if name.endswith((".xlsx", ".xlsm")):
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        sheets = wb.sheetnames
        ws = wb[sheet] if sheet and sheet in sheets else wb[sheets[0]]
        it = ws.iter_rows(values_only=True)
        header_row = next(it, None) or []
        headers = [str(h).strip() if h is not None else f"col{i + 1}" for i, h in enumerate(header_row)]
        rows = []
        for r in it:
            if r is None or all(v in (None, "") for v in r):
                continue
            rows.append({headers[i]: _cell(v) for i, v in enumerate(r) if i < len(headers)})
        return sheets, headers, rows
    if name.endswith(".csv") or name.endswith(".txt"):
        text = None
        for enc in ("utf-8-sig", "cp949", "euc-kr"):
            try:
                text = content.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise ValidationError("파일 인코딩을 인식할 수 없습니다 (UTF-8 또는 CP949).")
        reader = csv.DictReader(io.StringIO(text))
        headers = [h.strip() for h in (reader.fieldnames or [])]
        rows = [{(k or "").strip(): (v.strip() if isinstance(v, str) else v) for k, v in r.items()}
                for r in reader if any((v or "").strip() for v in r.values() if isinstance(v, str))]
        return ["CSV"], headers, rows
    raise ValidationError("지원하지 않는 파일 형식입니다. (.csv, .xlsx)")


def _cell(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


def auto_map(data_type: str, headers: list[str]) -> dict[str, str]:
    fields = FIELDS[data_type]
    mapping: dict[str, str] = {}
    used: set[str] = set()
    for h in headers:
        hk = _key(h)
        for f, (label, _, syns) in fields.items():
            if f in used:
                continue
            if hk == _key(f) or hk == _key(label) or hk in [_key(s) for s in syns]:
                mapping[h] = f
                used.add(f)
                break
    return mapping


def file_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def build_record(data_type: str, row: dict, mapping: dict[str, str], row_no: int) -> dict:
    rec: dict = {}
    for src, dst in mapping.items():
        if dst and src in row and row[src] not in (None, ""):
            rec[dst] = row[src]
    if data_type == "conversations":
        if rec.get("status"):
            rec["status"] = STATUS_MAP_CONV.get(str(rec["status"]).replace(" ", ""), rec["status"])
        if rec.get("channel"):
            rec["channel"] = CHANNEL_MAP_CONV.get(str(rec["channel"]).replace(" ", ""), rec["channel"])
    if data_type == "social_posts" and rec.get("platform"):
        rec["platform"] = PLATFORM_MAP.get(str(rec["platform"]).replace(" ", ""), rec["platform"])
    if data_type == "customers" and rec.get("kind"):
        rec["kind"] = "group" if str(rec["kind"]).strip() in ("단체", "법인", "group") else "individual"
    return rec


def validate_rows(db: Session, job: ImportJob, mapping: dict[str, str], limit_preview: int = 50) -> dict:
    fields = FIELDS[job.data_type]
    missing = [fields[f][0] for f, (_, req, _) in fields.items() if req and f not in mapping.values()]
    preview, errors, duplicates = [], 0, 0
    seen: set[str] = set()
    for i, row in enumerate(job.rows or [], start=2):
        rec = build_record(job.data_type, row, mapping, i)
        problems = []
        for f, (label, req, _) in fields.items():
            if req and not rec.get(f):
                problems.append(f"{label} 누락")
        if rec.get("phone") and not normalize_phone(rec["phone"]):
            problems.append("전화번호 형식 오류")
        for k in ("email", "customer_email"):
            if rec.get(k) and not normalize_email(rec[k]):
                problems.append("이메일 형식 오류")
        if rec.get("customer_phone") and not normalize_phone(rec["customer_phone"]):
            problems.append("전화번호 형식 오류")
        if job.data_type == "reservations":
            if rec.get("facility"):
                try:
                    _facility(db, rec)
                except ValidationError as e:
                    problems.append(str(e))
            if rec.get("start_at") and not parse_dt(rec["start_at"]):
                problems.append("이용일시 형식 오류")
        dup = None
        key = str(rec.get("external_id") or rec.get("phone") or rec.get("email") or rec.get("url") or "")
        if key and key in seen:
            dup = "파일 내 중복"
        seen.add(key)
        if not dup and rec.get("external_id") and _mapping(db, IngestContext(source="csv_import", account=job.data_type),
                                                         job.data_type, str(rec["external_id"])):
            dup = "이미 등록됨 (재업로드 시 변경분만 반영)"
        if not dup and job.data_type == "customers":
            c, how = resolve_customer(db, IngestContext(source="csv_import", account="customers"), None,
                                      rec.get("phone"), rec.get("email"))
            if c:
                dup = f"기존 고객과 {'전화번호' if how == 'phone' else '이메일'} 일치 → {c.crm_no} 에 연결"
        if problems:
            errors += 1
        if dup:
            duplicates += 1
        if len(preview) < limit_preview:
            preview.append({"row_no": i, "record": rec, "errors": problems, "duplicate": dup})
    return {"missing_required": missing, "preview": preview, "error_rows": errors, "duplicate_rows": duplicates,
            "total_rows": len(job.rows or [])}


def commit_job(db: Session, job: ImportJob) -> ImportJob:
    if job.status == "committed":
        raise ValidationError("이미 등록 완료된 업로드입니다.")
    handler = HANDLERS[job.data_type]
    ctx = IngestContext(source="csv_import", account=job.data_type, import_job_id=job.id)
    db.execute(delete(ImportError_).where(ImportError_.job_id == job.id))
    ok = err = dup = 0
    for i, row in enumerate(job.rows or [], start=2):
        rec = build_record(job.data_type, row, job.mapping or {}, i)
        try:
            with db.begin_nested():
                _, action = handler(db, ctx, rec)
            if action == "skipped":
                dup += 1
            else:
                ok += 1
        except (ValidationError, ValueError) as e:
            err += 1
            db.add(ImportError_(job_id=job.id, row_no=i, raw=row, error=str(e)))
    job.success_rows, job.error_rows, job.duplicate_rows = ok, err, dup
    job.total_rows = len(job.rows or [])
    job.status = "committed"
    job.committed_at = datetime.now(timezone.utc)
    job.rows = None  # 원본 행은 처리 후 보관하지 않는다 (개인정보 최소화)
    recalc_customer_stats(db, ctx.touched_customers)
    db.flush()
    return job


def rollback_job(db: Session, job: ImportJob) -> ImportJob:
    """업로드 취소: 이 업로드로 '새로 생성된' 레코드를 삭제한다. (기존 고객에 연결만 된 경우 연결정보만 제거)"""
    if job.status != "committed":
        raise ValidationError("등록 완료된 업로드만 취소할 수 있습니다.")
    jid = job.id
    touched = set(db.scalars(select(Reservation.customer_id).where(Reservation.import_job_id == jid)).all())
    res_ids = db.scalars(select(Reservation.id).where(Reservation.import_job_id == jid)).all()
    conv_ids = db.scalars(select(Conversation.id).where(Conversation.import_job_id == jid)).all()
    pay_ids = db.scalars(select(Payment.id).where(Payment.import_job_id == jid)).all()
    db.execute(delete(Refund).where(Refund.import_job_id == jid))
    db.execute(delete(Payment).where(Payment.id.in_(pay_ids)))
    db.execute(delete(ReservationStatusHistory).where(ReservationStatusHistory.reservation_id.in_(res_ids)))
    db.execute(delete(Reservation).where(Reservation.id.in_(res_ids)))
    db.execute(delete(Message).where(Message.conversation_id.in_(conv_ids)))
    db.execute(delete(Conversation).where(Conversation.id.in_(conv_ids)))
    db.execute(delete(SocialPost).where(SocialPost.import_job_id == jid))
    cust_ids = db.scalars(select(Customer.id).where(Customer.import_job_id == jid)).all()
    removable = [cid for cid in cust_ids
                 if not db.scalar(select(Reservation.id).where(Reservation.customer_id == cid).limit(1))
                 and not db.scalar(select(Conversation.id).where(Conversation.customer_id == cid).limit(1))]
    ext_ids = db.scalars(select(ExternalRecordMapping.external_id).where(
        ExternalRecordMapping.import_job_id == jid, ExternalRecordMapping.resource == "customers")).all()
    if ext_ids:
        db.execute(delete(CustomerExternalId).where(CustomerExternalId.source == "csv_import",
                                                    CustomerExternalId.account == job.data_type,
                                                    CustomerExternalId.external_id.in_(ext_ids)))
    if removable:
        db.execute(delete(Customer).where(Customer.id.in_(removable)))
    db.execute(delete(ExternalRecordMapping).where(ExternalRecordMapping.import_job_id == jid))
    job.status = "rolled_back"
    job.rolled_back_at = datetime.now(timezone.utc)
    db.flush()
    recalc_customer_stats(db, [t for t in touched if t and t not in removable])
    return job
