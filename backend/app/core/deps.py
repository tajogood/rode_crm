from collections.abc import Callable

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import decode_access_token, MANAGEMENT_PERMISSIONS, ALL_PERMISSIONS
from app.models import AuditLog, User

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "로그인이 필요합니다.")
    try:
        payload = decode_access_token(creds.credentials)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "세션이 만료되었습니다. 다시 로그인하세요.")
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "유효하지 않은 인증 토큰입니다.")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "비활성화된 사용자입니다.")
    return user


def effective_permissions(user: User) -> list[str]:
    if user.role_code == "admin": return list(ALL_PERMISSIONS)
    return [p for p in (user.role.permissions or []) if p not in MANAGEMENT_PERMISSIONS and p not in ("admin.users","admin.audit")]


def has_perm(user: User, perm: str) -> bool:
    return perm in effective_permissions(user)


def require(perm: str) -> Callable[..., User]:
    def checker(user: User = Depends(get_current_user)) -> User:
        if not has_perm(user, perm):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"권한이 없습니다 ({perm}).")
        return user

    return checker


def audit(db: Session, user: User | None, action: str, entity: str, entity_id: str | int | None = None,
          detail: dict | None = None, request: Request | None = None) -> None:
    db.add(
        AuditLog(
            user_id=user.id if user else None,
            action=action,
            entity=entity,
            entity_id=str(entity_id) if entity_id is not None else None,
            detail=detail,
            ip=request.client.host if request and request.client else None,
        )
    )
