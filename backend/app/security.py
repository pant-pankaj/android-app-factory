import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, UserSession
from app.settings import settings

_bearer = HTTPBearer(auto_error=False)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def as_utc(value: datetime) -> datetime:
    # SQLite returns naive datetimes even for timezone-aware columns.
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def session_user(db: Session, token: str) -> User | None:
    if not token:
        return None
    record = db.get(UserSession, hash_session_token(token))
    if record is None:
        return None
    if as_utc(record.expires_at) <= datetime.now(UTC):
        db.delete(record)
        db.commit()
        return None
    user = db.get(User, record.user_id)
    return user if user is not None and user.is_active else None


@dataclass(frozen=True)
class Principal:
    username: str
    role: str
    user_id: str | None = None

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def current_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> Principal:
    """Accept either the server's ADMIN_API_TOKEN (scripts) or a dashboard login session."""
    supplied = credentials.credentials if credentials else ""
    configured = settings.admin_api_token
    if configured and supplied and secrets.compare_digest(supplied, configured):
        return Principal(username="admin", role="admin")
    user = session_user(db, supplied)
    if user is not None:
        return Principal(username=user.username, role=user.role, user_id=user.id)
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Please sign in again",
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_api_token(principal: Principal = Depends(current_principal)) -> str:
    return principal.username


def require_admin(principal: Principal = Depends(current_principal)) -> Principal:
    if not principal.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only administrators can do this")
    return principal
