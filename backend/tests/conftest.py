"""테스트 공통 설정.

- 운영/데모 DB 와 분리된 테스트 DB(TEST_DATABASE_URL)를 사용한다.
- 세션 시작 시 스키마를 새로 만들고 소량의 가상 데이터를 시드한다.
"""
import os

os.environ.setdefault("TEST_DATABASE_URL", "postgresql+psycopg://rode:rode@localhost:5432/rode_crm_test")
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ["DEMO_MODE"] = "true"
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["ENVIRONMENT"] = "test"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()

from app.core.db import Base, SessionLocal, engine  # noqa: E402
from app.demo.seed import seed  # noqa: E402
from app.main import app  # noqa: E402

PASSWORD = "rode1234!"


@pytest.fixture(scope="session", autouse=True)
def _schema_and_seed():
    assert "test" in str(engine.url), "테스트는 반드시 테스트 DB 에서만 실행합니다."
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db, scale=0.03)
    yield


@pytest.fixture()
def db():
    s = SessionLocal()
    try:
        yield s
    finally:
        s.rollback()
        s.close()


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def _login(client, email):
    r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin(client):
    return _login(client, "admin@rode.demo")


@pytest.fixture(scope="session")
def marketer(client):
    return _login(client, "marketing@rode.demo")


@pytest.fixture(scope="session")
def counselor(client):
    return _login(client, "cs1@rode.demo")
