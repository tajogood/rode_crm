import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text

from app.api import admin, auth, customers, dashboard, inbox, integrations, intelligence, insights, marketing, reports, reservations, segments
from app.core.config import get_settings
from app.core.db import SessionLocal

log = logging.getLogger("rode")
settings = get_settings()


async def scheduler_loop() -> None:
    """간단한 주기 수집 스케줄러 (운영 규모 증가 시 Celery/Redis 로 교체)."""
    from app.connectors.providers import get_connector
    from app.models import Integration

    while True:
        await asyncio.sleep(settings.scheduler_tick_seconds)
        try:
            with SessionLocal() as db:
                now = datetime.now(timezone.utc)
                due = db.scalars(select(Integration).where(Integration.auto_sync, Integration.next_sync_at <= now)).all()
                for integ in due:
                    conn = get_connector(integ.code, settings.demo_mode, settings)
                    conn.synchronize(db, integ, trigger="schedule")
                    db.commit()
        except Exception as e:  # noqa: BLE001 — 스케줄러 오류가 API 를 멈추지 않도록
            log.warning("scheduler error: %s", e)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(scheduler_loop()) if settings.scheduler_enabled else None
    yield
    if task:
        task.cancel()


app = FastAPI(title="RODE CRM API", version="0.1.0", lifespan=lifespan, docs_url="/api/docs",
              redoc_url=None, openapi_url="/api/openapi.json",
              description="로데아트센터 통합 고객관리 플랫폼 API. 기존 예약·홈페이지 시스템의 데이터를 연동해 조회·분석합니다.")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(","), allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])

for r in (auth, dashboard, customers, segments, inbox, reservations, marketing, intelligence, integrations, admin, insights, reports):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok", "demo_mode": settings.demo_mode, "environment": settings.environment}
