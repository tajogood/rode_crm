"""데이터 동기화 엔진.

- 리소스별 페이지 단위 수집 + 체크포인트 저장 (중단 후 재시작 시 이어서 수집)
- Rate limit 은 지수 백오프로 재시도
- 인증 만료 시 Integration 상태를 'Authentication Required' 로 바꾸고 알림 생성
- 유효성 검증 실패 레코드는 quarantined_records 에 격리
- 외부 장애가 나도 예외를 밖으로 던지지 않는다 (CRM 전체 사용에 영향 없음)
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.connectors.base import AuthExpiredError, BaseConnector, ConnectorError, NotConfiguredError, RateLimitedError
from app.models import Integration, Notification, QuarantinedRecord, SyncCheckpoint, SyncJob, SyncLog
from app.services.ingest import HANDLERS, IngestContext, ValidationError
from app.services.stats import recalc_customer_stats

MAX_RETRIES = 3
MAX_PAGES = 20


def _log(db: Session, job: SyncJob, level: str, msg: str) -> None:
    db.add(SyncLog(job_id=job.id, level=level, message=msg))


def _fetch_with_retry(conn: BaseConnector, resource: str, cursor: str | None, job: SyncJob, db: Session,
                      sleep=time.sleep):
    attempt = 0
    while True:
        try:
            return conn.fetch_data(resource, cursor)
        except RateLimitedError as e:
            attempt += 1
            if attempt > MAX_RETRIES:
                raise
            wait = min(e.retry_after * (2 ** (attempt - 1)), 30)
            _log(db, job, "warn", f"[{resource}] API 호출 제한 — {wait:.1f}초 후 재시도 ({attempt}/{MAX_RETRIES})")
            sleep(wait)


def run_sync(db: Session, integration: Integration, conn: BaseConnector, trigger: str = "manual",
             sleep=time.sleep) -> SyncJob:
    now = datetime.now(timezone.utc)
    job = SyncJob(integration_id=integration.id, trigger=trigger, status="running", started_at=now)
    db.add(job)
    prev_status = integration.status
    integration.status = "Synchronizing"
    db.flush()
    ctx = IngestContext(source=conn.source, account="default")
    stopped_reason = None
    try:
        for resource in conn.resources:
            handler = HANDLERS.get(resource)
            if not handler:
                continue
            cp = db.get(SyncCheckpoint, (integration.id, resource))
            cursor = cp.cursor if cp else None
            for _ in range(MAX_PAGES):
                result = _fetch_with_retry(conn, resource, cursor, job, db, sleep=sleep)
                for raw in result.records:
                    job.fetched += 1
                    try:
                        with db.begin_nested():
                            rec = conn.normalize_data(resource, raw)
                            _, action = handler(db, ctx, rec)
                        if action == "created":
                            job.created += 1
                        elif action in ("updated", "linked"):
                            job.updated += 1
                        else:
                            job.skipped += 1
                    except (ValidationError, ValueError) as e:
                        job.errors += 1
                        db.add(QuarantinedRecord(integration_id=integration.id, job_id=job.id, resource=resource,
                                                 payload=raw, error=str(e)))
                        _log(db, job, "error", f"[{resource}] 검증 실패 격리: {e}")
                cursor = result.next_cursor
                # 페이지마다 체크포인트 저장 → 중단되어도 이 지점부터 재개
                if cp is None:
                    cp = SyncCheckpoint(integration_id=integration.id, resource=resource)
                    db.add(cp)
                cp.cursor, cp.updated_at = cursor, datetime.now(timezone.utc)
                db.flush()
                if not result.has_more:
                    break
            _log(db, job, "info", f"[{resource}] 수집 완료")
        job.status = "partial" if job.errors else "success"
        is_demo = conn.__class__.__name__.endswith("DemoConnector")
        integration.status = "Partial Sync" if job.errors else ("Demo Mode" if is_demo else "Connected")
        integration.last_success_at = datetime.now(timezone.utc)
        integration.auth_status = "데모(가상 데이터)" if is_demo else "정상"
    except AuthExpiredError as e:
        stopped_reason = str(e)
        job.status = "failed"
        integration.status = "Authentication Required"
        integration.auth_status = "인증 만료"
        db.add(Notification(kind="integration_auth", title=f"{integration.name} 인증 필요", body=str(e),
                            link="/integrations"))
    except NotConfiguredError as e:
        stopped_reason = str(e)
        job.status = "failed"
        integration.status = prev_status if prev_status != "Synchronizing" else "Not Connected"
    except (RateLimitedError, ConnectorError) as e:
        stopped_reason = str(e)
        job.status = "failed"
        integration.status = "Error"
        db.add(Notification(kind="integration_error", title=f"{integration.name} 동기화 실패", body=str(e),
                            link="/integrations"))
    except Exception as e:  # noqa: BLE001 — 외부 장애가 CRM 전체를 멈추지 않게
        stopped_reason = f"예상하지 못한 오류: {e.__class__.__name__}"
        job.status = "failed"
        integration.status = "Error"
    if stopped_reason:
        _log(db, job, "error", stopped_reason)
        job.message = stopped_reason
    else:
        job.message = f"수집 {job.fetched} · 신규 {job.created} · 변경 {job.updated} · 중복 건너뜀 {job.skipped} · 오류 {job.errors}"
    job.finished_at = datetime.now(timezone.utc)
    integration.last_synced_at = job.finished_at
    integration.next_sync_at = job.finished_at + timedelta(minutes=integration.sync_interval_minutes)
    integration.error_count += job.errors + (1 if job.status == "failed" else 0)
    integration.record_count += job.created
    if ctx.touched_customers:
        recalc_customer_stats(db, ctx.touched_customers)
    db.flush()
    return job
