import base64
import hashlib
import json
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from cryptography.fernet import Fernet

from app.core.config import get_settings

ALL_PERMISSIONS = [
    "dashboard.view",
    "customers.view",
    "customers.edit",
    "customers.merge",
    "customers.export",
    "customers.delete",
    "pii.view",
    "inbox.view",
    "inbox.edit",
    "reservations.view",
    "performances.view",
    "social.view",
    "campaigns.view",
    "campaigns.edit",
    "campaigns.approve",
    "analytics.view",
    "ai.use",
    "tasks.view",
    "integrations.view",
    "integrations.manage",
    "imports.manage",
    "admin.users",
    "admin.audit",
]

ROLE_DEFINITIONS: dict[str, tuple[str, list[str]]] = {
    "admin": ("시스템 관리자", ALL_PERMISSIONS),
    "executive": (
        "경영진",
        [
            "dashboard.view", "customers.view", "inbox.view", "reservations.view", "performances.view",
            "social.view", "campaigns.view", "campaigns.approve", "analytics.view", "ai.use", "tasks.view",
            "integrations.view",
        ],
    ),
    "ops_manager": (
        "운영 관리자",
        [
            "dashboard.view", "customers.view", "customers.edit", "customers.merge", "customers.export",
            "pii.view", "inbox.view", "inbox.edit", "reservations.view", "performances.view", "social.view",
            "campaigns.view", "analytics.view", "ai.use", "tasks.view", "integrations.view", "imports.manage",
        ],
    ),
    "marketing": (
        "마케팅 담당자",
        [
            "dashboard.view", "customers.view", "performances.view", "social.view", "campaigns.view",
            "campaigns.edit", "analytics.view", "ai.use", "tasks.view", "integrations.view",
        ],
    ),
    "counselor": (
        "상담 담당자",
        [
            "dashboard.view", "customers.view", "customers.edit", "pii.view", "inbox.view", "inbox.edit",
            "reservations.view", "performances.view", "tasks.view",
        ],
    ),
}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=10)).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def create_access_token(user_id: int, role: str) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "role": role, "iat": now, "exp": now + timedelta(minutes=s.access_token_minutes)}
    return jwt.encode(payload, s.secret_key, algorithm="HS256")


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])


def _fernet() -> Fernet:
    s = get_settings()
    key = s.credentials_encryption_key
    if not key:
        key = base64.urlsafe_b64encode(hashlib.sha256(s.secret_key.encode()).digest()).decode()
    return Fernet(key)


def encrypt_secret(data: dict) -> str:
    return _fernet().encrypt(json.dumps(data).encode()).decode()


def decrypt_secret(token: str) -> dict:
    return json.loads(_fernet().decrypt(token.encode()))


# ---------------------------------------------------------------- 개인정보 마스킹
def mask_phone(phone: str | None) -> str | None:
    if not phone:
        return phone
    digits = [c for c in phone]
    # 가운데 4자리 마스킹: 010-1234-5678 -> 010-****-5678
    parts = phone.split("-")
    if len(parts) == 3:
        return f"{parts[0]}-****-{parts[2]}"
    return "".join(digits[:3]) + "****" + "".join(digits[-4:])


def mask_email(email: str | None) -> str | None:
    if not email or "@" not in email:
        return email
    local, domain = email.split("@", 1)
    return (local[:2] + "***@" + domain) if len(local) > 2 else ("*@" + domain)


def mask_name(name: str | None) -> str | None:
    if not name or len(name) < 2:
        return name
    if len(name) == 2:
        return name[0] + "*"
    return name[0] + "*" * (len(name) - 2) + name[-1]
