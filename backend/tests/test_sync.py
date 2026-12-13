"""동기화 엔진: 인증 만료, 호출 제한, 체크포인트 재개, 격리."""
from sqlalchemy import select

from app.connectors.base import (AuthExpiredError, BaseConnector, Capability, ConnectorInfo, FetchResult,
                                 RateLimitedError)
from app.models import Integration, Notification, QuarantinedRecord, SyncCheckpoint
from app.services.sync import run_sync


class FakeConnector(BaseConnector):
    source = "fake"
    info = ConnectorInfo(code="fake", name="테스트 연동", category="test", method="rest_api",
                         capabilities=[Capability("customers", "고객")])

    def __init__(self, pages, fail_on=None, rate_limit_times=0):
        super().__init__()
        self.pages, self.fail_on, self.rate_limit_times, self.calls = pages, fail_on, rate_limit_times, []

    def validate_credentials(self):
        return True

    def fetch_data(self, resource, cursor):
        self.calls.append(cursor)
        if self.rate_limit_times > 0:
            self.rate_limit_times -= 1
            raise RateLimitedError(retry_after=0.01)
        idx = int(cursor or 0)
        if self.fail_on is not None and idx == self.fail_on:
            raise AuthExpiredError("토큰 만료")
        return FetchResult(records=self.pages[idx], next_cursor=str(idx + 1), has_more=idx + 1 < len(self.pages))


def _integration(db, code):
    i = Integration(code=code, name=f"테스트 {code}", category="test", method="rest_api", status="Not Connected")
    db.add(i)
    db.flush()
    return i


def _cust(n):
    return {"external_id": f"F-{n}", "name": f"가상{n}", "phone": f"010-8888-{n:04d}"}


def test_auth_expired_sets_status_and_notifies(db):
    i = _integration(db, "fake_auth")
    job = run_sync(db, i, FakeConnector([[_cust(1)]], fail_on=0), sleep=lambda s: None)
    assert job.status == "failed"
    assert i.status == "Authentication Required"
    assert db.scalar(select(Notification).where(Notification.kind == "integration_auth",
                                                Notification.title.contains(i.name)))


def test_rate_limit_is_retried(db):
    i = _integration(db, "fake_rl")
    waits = []
    conn = FakeConnector([[_cust(11)]], rate_limit_times=2)
    job = run_sync(db, i, conn, sleep=waits.append)
    assert job.status == "success" and job.created == 1
    assert len(waits) == 2 and waits[1] > waits[0]  # 지수 백오프


def test_checkpoint_resume_after_interruption(db):
    i = _integration(db, "fake_cp")
    pages = [[_cust(21)], [_cust(22)], [_cust(23)]]
    job1 = run_sync(db, i, FakeConnector(pages, fail_on=2), sleep=lambda s: None)
    assert job1.status == "failed" and job1.created == 2
    cp = db.get(SyncCheckpoint, (i.id, "customers"))
    assert cp.cursor == "2"
    conn = FakeConnector(pages)
    job2 = run_sync(db, i, conn, sleep=lambda s: None)
    assert conn.calls[0] == "2"  # 중단 지점부터 재개
    assert job2.status == "success" and job2.created == 1


def test_invalid_records_are_quarantined_without_stopping(db):
    i = _integration(db, "fake_q")
    pages = [[_cust(31), {"external_id": "F-bad", "name": "", "phone": "010-8888-0032"}, _cust(33)]]
    job = run_sync(db, i, FakeConnector(pages), sleep=lambda s: None)
    assert job.status == "partial" and job.created == 2 and job.errors == 1
    assert i.status == "Partial Sync"
    assert db.scalar(select(QuarantinedRecord).where(QuarantinedRecord.job_id == job.id))
