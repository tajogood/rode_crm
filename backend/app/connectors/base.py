"""공통 Connector Interface.

모든 외부 연동 모듈은 BaseConnector 를 구현한다. 실제 인증정보가 없는 모듈은
`NotConfiguredError` 를 던지고, Demo Mode 에서는 *Demo* 어댑터가 가상 데이터를 공급한다.
실제 API 주소·응답 형식을 임의로 만들어 '연동 성공'처럼 보이게 하지 않는다.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class ConnectorError(Exception):
    pass


class NotConfiguredError(ConnectorError):
    """인증정보·연동 승인이 아직 확보되지 않음."""


class AuthExpiredError(ConnectorError):
    """외부 API 인증 만료 → 상태: Authentication Required"""


class RateLimitedError(ConnectorError):
    def __init__(self, retry_after: float = 1.0, msg: str = "API 호출 제한") -> None:
        super().__init__(msg)
        self.retry_after = retry_after


@dataclass
class FetchResult:
    records: list[dict[str, Any]]
    next_cursor: str | None = None
    has_more: bool = False


@dataclass
class Capability:
    resource: str  # customers, reservations, conversations, social_posts, social_metrics, web_analytics
    label: str
    available: bool = True
    note: str = ""


@dataclass
class ConnectorInfo:
    code: str
    name: str
    category: str
    method: str  # rest_api | webhook | readonly_db | file | manual
    capabilities: list[Capability] = field(default_factory=list)
    readiness: list[str] = field(default_factory=list)  # 실제 연동 전 확보해야 할 항목


class BaseConnector(ABC):
    info: ConnectorInfo
    source: str  # ingest 시 source 값

    def __init__(self, credentials: dict | None = None, settings: Any = None) -> None:
        self.credentials = credentials or {}
        self.settings = settings

    # --- 필수 인터페이스 ------------------------------------------------
    def connect(self) -> None:
        if not self.validate_credentials():
            raise NotConfiguredError(f"{self.info.name}: 인증정보가 설정되지 않았습니다.")

    @abstractmethod
    def validate_credentials(self) -> bool: ...

    def get_capabilities(self) -> list[Capability]:
        return self.info.capabilities

    @abstractmethod
    def fetch_data(self, resource: str, cursor: str | None) -> FetchResult: ...

    def normalize_data(self, resource: str, raw: dict) -> dict:
        """원본 레코드를 CRM 표준 필드로 변환. 기본은 그대로 통과."""
        return raw

    def synchronize(self, db, integration, trigger: str = "manual"):
        from app.services.sync import run_sync

        return run_sync(db, integration, self, trigger=trigger)

    def health_check(self) -> dict:
        ok = self.validate_credentials()
        return {"ok": ok, "message": "정상" if ok else "인증정보 없음"}

    def disconnect(self) -> None:
        self.credentials = {}

    @property
    def resources(self) -> list[str]:
        return [c.resource for c in self.info.capabilities if c.available and c.resource in
                ("customers", "reservations", "conversations", "social_posts")]
