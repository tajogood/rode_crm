"""데이터 연동센터 · 데이터 업로드 · Webhook."""
import csv
import io
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.providers import REAL, get_connector
from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import audit, require
from app.core.security import decrypt_secret, encrypt_secret
from app.models import (
    FieldMapping,
    ImportError_,
    ImportJob,
    Integration,
    IntegrationCredential,
    QuarantinedRecord,
    SyncJob,
    SyncLog,
    User,
)
from app.services import importer
from app.services.ingest import ValidationError

router = APIRouter(prefix="/api", tags=["integrations"])

STATUSES = ["Connected", "Not Connected", "Synchronizing", "Partial Sync", "Authentication Required", "Error",
            "Manual Import", "Demo Mode"]


def integ_out(i: Integration) -> dict:
    return {"id": i.id, "code": i.code, "name": i.name, "category": i.category, "method": i.method, "status": i.status,
            "auth_status": i.auth_status, "capabilities": i.capabilities, "sync_interval_minutes": i.sync_interval_minutes,
            "auto_sync": i.auto_sync, "last_synced_at": i.last_synced_at, "last_success_at": i.last_success_at,
            "next_sync_at": i.next_sync_at if i.auto_sync else None, "record_count": i.record_count,
            "error_count": i.error_count, "notes": i.notes, "readiness": i.readiness,
            "can_sync": i.status in ("Demo Mode", "Connected", "Partial Sync", "Error", "Authentication Required")
            and i.method != "file"}


@router.get("/integrations")
def list_integrations(user: User = Depends(require("integrations.view")), db: Session = Depends(get_db)):
    out = []
    for i in db.scalars(select(Integration).order_by(Integration.id)):
        last = db.scalar(select(SyncJob).where(SyncJob.integration_id == i.id).order_by(SyncJob.started_at.desc()).limit(1))
        out.append({**integ_out(i), "last_job": {"status": last.status, "message": last.message, "created": last.created,
                                                 "updated": last.updated, "errors": last.errors,
                                                 "started_at": last.started_at} if last else None})
    return {"items": out, "statuses": STATUSES}


@router.get("/integrations/{code}")
def integration_detail(code: str, user: User = Depends(require("integrations.view")), db: Session = Depends(get_db)):
    i = db.scalar(select(Integration).where(Integration.code == code))
    if not i:
        raise HTTPException(404)
    jobs = db.scalars(select(SyncJob).where(SyncJob.integration_id == i.id).order_by(SyncJob.started_at.desc()).limit(30)).all()
    logs = db.scalars(select(SyncLog).join(SyncJob).where(SyncJob.integration_id == i.id)
                      .order_by(SyncLog.created_at.desc()).limit(60)).all()
    quarantined = db.scalars(select(QuarantinedRecord).where(QuarantinedRecord.integration_id == i.id)
                             .order_by(QuarantinedRecord.created_at.desc()).limit(20)).all()
    cls = REAL[code]
    cred = db.scalar(select(IntegrationCredential).where(IntegrationCredential.integration_id == i.id))
    mapping_fields = {}
    for cap in cls.info.capabilities:
        if cap.resource in importer.FIELDS:
            mapping_fields[cap.resource] = [{"field": f, "label": v[0], "required": v[1]}
                                            for f, v in importer.FIELDS[cap.resource].items()]
    return {
        **integ_out(i),
        "capabilities_detail": [{"resource": c.resource, "label": c.label, "available": c.available, "note": c.note}
                                for c in cls.info.capabilities],
        "credential": {"configured": cred is not None, "updated_at": cred.updated_at if cred else None,
                       "expires_at": cred.expires_at if cred else None},  # 인증정보 원문은 절대 반환하지 않음
        "jobs": [{"id": j.id, "trigger": j.trigger, "status": j.status, "started_at": j.started_at,
                  "finished_at": j.finished_at, "fetched": j.fetched, "created": j.created, "updated": j.updated,
                  "skipped": j.skipped, "errors": j.errors, "message": j.message} for j in jobs],
        "logs": [{"level": l.level, "message": l.message, "created_at": l.created_at} for l in logs],
        "quarantined": [{"resource": q.resource, "error": q.error, "created_at": q.created_at} for q in quarantined],
        "mapping_fields": mapping_fields,
    }


@router.post("/integrations/{code}/sync")
def manual_sync(code: str, request: Request, user: User = Depends(require("integrations.view")),
                db: Session = Depends(get_db)):
    if "integrations.manage" not in user.role.permissions and "imports.manage" not in user.role.permissions:
        raise HTTPException(403, "수동 동기화 권한이 없습니다.")
    i = db.scalar(select(Integration).where(Integration.code == code))
    if not i:
        raise HTTPException(404)
    s = get_settings()
    creds = None
    cred = db.scalar(select(IntegrationCredential).where(IntegrationCredential.integration_id == i.id))
    if cred:
        creds = decrypt_secret(cred.encrypted_payload)
    conn = get_connector(code, s.demo_mode, s, creds)
    job = conn.synchronize(db, i, trigger="manual")
    audit(db, user, "sync", "integration", code, {"job": job.id, "status": job.status}, request)
    db.commit()
    return {"job_id": job.id, "status": job.status, "message": job.message, "integration": integ_out(i)}


class IntegPatch(BaseModel):
    sync_interval_minutes: int | None = None
    auto_sync: bool | None = None


@router.patch("/integrations/{code}")
def update_integration(code: str, body: IntegPatch, user: User = Depends(require("integrations.manage")),
                       db: Session = Depends(get_db)):
    i = db.scalar(select(Integration).where(Integration.code == code))
    if not i:
        raise HTTPException(404)
    if body.sync_interval_minutes is not None:
        if body.sync_interval_minutes < 5:
            raise HTTPException(400, "외부 API 정책 보호를 위해 최소 수집 주기는 5분입니다.")
        i.sync_interval_minutes = body.sync_interval_minutes
    if body.auto_sync is not None:
        i.auto_sync = body.auto_sync
    i.next_sync_at = datetime.now(timezone.utc) + timedelta(minutes=i.sync_interval_minutes)
    db.commit()
    return integ_out(i)


class CredentialIn(BaseModel):
    values: dict[str, str]
    expires_at: datetime | None = None


@router.put("/integrations/{code}/credentials")
def set_credentials(code: str, body: CredentialIn, request: Request, user: User = Depends(require("integrations.manage")),
                    db: Session = Depends(get_db)):
    i = db.scalar(select(Integration).where(Integration.code == code))
    if not i:
        raise HTTPException(404)
    cred = db.scalar(select(IntegrationCredential).where(IntegrationCredential.integration_id == i.id))
    payload = encrypt_secret(body.values)
    if cred:
        cred.encrypted_payload, cred.expires_at, cred.updated_at = payload, body.expires_at, datetime.now(timezone.utc)
    else:
        db.add(IntegrationCredential(integration_id=i.id, encrypted_payload=payload, expires_at=body.expires_at))
    s = get_settings()
    conn = get_connector(code, False, s, body.values)
    i.auth_status = "등록됨 (검증 대기)"
    audit(db, user, "credentials_update", "integration", code, {"keys": sorted(body.values)}, request)  # 값은 기록 안 함
    db.commit()
    return {"ok": True, "health": conn.health_check()}


@router.post("/integrations/{code}/disconnect")
def disconnect(code: str, request: Request, user: User = Depends(require("integrations.manage")),
               db: Session = Depends(get_db)):
    i = db.scalar(select(Integration).where(Integration.code == code))
    if not i:
        raise HTTPException(404)
    db.query(IntegrationCredential).filter_by(integration_id=i.id).delete()
    i.status, i.auth_status, i.auto_sync = "Not Connected", "미설정", False
    audit(db, user, "disconnect", "integration", code, None, request)
    db.commit()
    return integ_out(i)


@router.post("/webhooks/{code}")
async def webhook(code: str, request: Request, db: Session = Depends(get_db)):
    """Webhook Receiver (Phase 2). 서명 검증 방식이 확정되기 전까지 이벤트를 수신만 하고 적재하지 않는다."""
    i = db.scalar(select(Integration).where(Integration.code == code))
    if not i:
        raise HTTPException(404)
    if i.status in ("Not Connected", "Manual Import"):
        raise HTTPException(409, "연동되지 않은 시스템의 Webhook 은 받지 않습니다.")
    return {"accepted": False, "notice": "Webhook 서명 검증 방식 확정 후 활성화됩니다."}


# ---------------------------------------------------------------- 데이터 업로드
def job_out(j: ImportJob) -> dict:
    return {"id": j.id, "filename": j.filename, "data_type": j.data_type, "sheet": j.sheet, "status": j.status,
            "total_rows": j.total_rows, "success_rows": j.success_rows, "error_rows": j.error_rows,
            "duplicate_rows": j.duplicate_rows, "created_at": j.created_at, "committed_at": j.committed_at,
            "rolled_back_at": j.rolled_back_at}


@router.get("/imports/fields")
def import_fields(user: User = Depends(require("imports.manage"))):
    return {k: [{"field": f, "label": v[0], "required": v[1]} for f, v in fields.items()]
            for k, fields in importer.FIELDS.items()}


@router.get("/imports")
def list_imports(user: User = Depends(require("imports.manage")), db: Session = Depends(get_db)):
    return [job_out(j) for j in db.scalars(select(ImportJob).order_by(ImportJob.created_at.desc()).limit(50))]


@router.post("/imports/upload")
async def upload(file: UploadFile = File(...), data_type: str = Form(...), sheet: str | None = Form(None),
                 user: User = Depends(require("imports.manage")), db: Session = Depends(get_db)):
    if data_type not in importer.FIELDS:
        raise HTTPException(400, "지원하지 않는 데이터 유형")
    content = await file.read()
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(400, "파일은 20MB 이하만 업로드할 수 있습니다.")
    try:
        sheets, headers, rows = importer.parse_file(file.filename or "upload.csv", content, sheet)
    except ValidationError as e:
        raise HTTPException(400, str(e))
    except Exception:
        raise HTTPException(400, "파일을 읽을 수 없습니다. 형식을 확인하세요.")
    h = importer.file_hash(content)
    prev = db.scalar(select(ImportJob).where(ImportJob.file_hash == h, ImportJob.status == "committed"))
    saved = db.scalars(select(FieldMapping).where(FieldMapping.data_type == data_type)
                       .order_by(FieldMapping.updated_at.desc())).all()
    mapping = importer.auto_map(data_type, headers)
    for m in saved:  # 저장된 매핑 규칙 재사용 (헤더가 일치하는 항목)
        if set(m.mapping) <= set(headers):
            mapping = dict(m.mapping)
            break
    job = ImportJob(filename=file.filename or "upload", file_hash=h, data_type=data_type,
                    sheet=sheet or sheets[0], status="uploaded", total_rows=len(rows), rows=rows, headers=headers,
                    mapping=mapping, created_by=user.id)
    db.add(job)
    db.commit()
    return {**job_out(job), "sheets": sheets, "headers": headers, "mapping": mapping, "sample": rows[:5],
            "saved_mappings": [{"id": m.id, "name": m.name, "mapping": m.mapping} for m in saved],
            "same_file_warning": f"동일한 파일이 {prev.committed_at:%Y-%m-%d %H:%M} 에 이미 등록되었습니다. "
                                 "다시 등록해도 중복 데이터는 생성되지 않습니다." if prev and prev.committed_at else None}


class ValidateIn(BaseModel):
    mapping: dict[str, str]
    save_mapping_name: str | None = None


@router.post("/imports/{jid}/validate")
def validate(jid: int, body: ValidateIn, user: User = Depends(require("imports.manage")), db: Session = Depends(get_db)):
    job = db.get(ImportJob, jid)
    if not job or job.status not in ("uploaded", "validated"):
        raise HTTPException(400, "검증할 수 없는 업로드입니다.")
    mapping = {k: v for k, v in body.mapping.items() if v}
    job.mapping = mapping
    res = importer.validate_rows(db, job, mapping)
    job.status = "validated"
    job.error_rows, job.duplicate_rows = res["error_rows"], res["duplicate_rows"]
    if body.save_mapping_name:
        db.add(FieldMapping(name=body.save_mapping_name, data_type=job.data_type, mapping=mapping))
    db.commit()
    return res


@router.post("/imports/{jid}/commit")
def commit(jid: int, request: Request, user: User = Depends(require("imports.manage")), db: Session = Depends(get_db)):
    job = db.get(ImportJob, jid)
    if not job:
        raise HTTPException(404)
    if job.status != "validated":
        raise HTTPException(400, "유효성 검증 후 등록할 수 있습니다.")
    try:
        importer.commit_job(db, job)
    except ValidationError as e:
        raise HTTPException(400, str(e))
    audit(db, user, "import_commit", "import_job", jid, {"success": job.success_rows, "errors": job.error_rows}, request)
    db.commit()
    return job_out(job)


@router.post("/imports/{jid}/rollback")
def rollback(jid: int, request: Request, user: User = Depends(require("imports.manage")), db: Session = Depends(get_db)):
    job = db.get(ImportJob, jid)
    if not job:
        raise HTTPException(404)
    try:
        importer.rollback_job(db, job)
    except ValidationError as e:
        raise HTTPException(400, str(e))
    audit(db, user, "import_rollback", "import_job", jid, None, request)
    db.commit()
    return job_out(job)


@router.post("/imports/{jid}/cancel")
def cancel(jid: int, user: User = Depends(require("imports.manage")), db: Session = Depends(get_db)):
    job = db.get(ImportJob, jid)
    if not job or job.status == "committed":
        raise HTTPException(400, "취소할 수 없습니다.")
    job.status, job.rows = "cancelled", None
    db.commit()
    return job_out(job)


@router.get("/imports/{jid}/errors.csv")
def error_rows(jid: int, user: User = Depends(require("imports.manage")), db: Session = Depends(get_db)):
    errs = db.scalars(select(ImportError_).where(ImportError_.job_id == jid).order_by(ImportError_.row_no)).all()
    buf = io.StringIO()
    keys = sorted({k for e in errs for k in e.raw})
    w = csv.writer(buf)
    w.writerow(["행 번호", "오류"] + keys)
    for e in errs:
        w.writerow([e.row_no, e.error] + [e.raw.get(k, "") for k in keys])
    data = io.BytesIO(("﻿" + buf.getvalue()).encode("utf-8"))
    return StreamingResponse(data, media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="import_{jid}_errors.csv"'})


@router.get("/imports/{jid}/errors")
def error_list(jid: int, user: User = Depends(require("imports.manage")), db: Session = Depends(get_db)):
    errs = db.scalars(select(ImportError_).where(ImportError_.job_id == jid).order_by(ImportError_.row_no).limit(200)).all()
    return [{"row_no": e.row_no, "error": e.error, "raw": e.raw} for e in errs]
