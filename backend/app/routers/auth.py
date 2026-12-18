import secrets
import threading
import time
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, UserSession
from app.passwords import DUMMY_HASH, verify_password
from app.security import Principal, _bearer, current_principal, hash_session_token
from app.settings import settings

router = APIRouter(prefix="/api/auth", tags=["auth"])

MAX_FAILURES = 5
LOCKOUT_SECONDS = 15 * 60
_failures: dict[str, list[float]] = {}
_failures_lock = threading.Lock()


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class LoginResponse(BaseModel):
    token: str
    username: str
    role: str
    expires_at: datetime


def _recent_failures(key: str, now: float) -> list[float]:
    attempts = [t for t in _failures.get(key, []) if now - t < LOCKOUT_SECONDS]
    _failures[key] = attempts
    return attempts


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    key = payload.username.strip().lower()
    now = time.monotonic()
    with _failures_lock:
        if len(_recent_failures(key, now)) >= MAX_FAILURES:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed sign-in attempts. Try again in 15 minutes.",
            )

    user = db.scalar(select(User).where(func.lower(User.username) == key))
    valid = verify_password(payload.password, user.password_hash if user else DUMMY_HASH)
    if user is None or not valid or not user.is_active:
        with _failures_lock:
            if len(_failures) > 10_000:
                _failures.clear()
            _failures.setdefault(key, []).append(now)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Wrong username or password")

    with _failures_lock:
        _failures.pop(key, None)
    current = datetime.now(UTC)
    db.execute(delete(UserSession).where(UserSession.expires_at < current))
    token = secrets.token_urlsafe(32)
    expires_at = current + timedelta(hours=settings.session_hours)
    db.add(UserSession(token_hash=hash_session_token(token), user_id=user.id, expires_at=expires_at))
    user.last_login_at = current
    db.commit()
    return LoginResponse(token=token, username=user.username, role=user.role, expires_at=expires_at)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> Response:
    if credentials:
        record = db.get(UserSession, hash_session_token(credentials.credentials))
        if record is not None:
            db.delete(record)
            db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me")
def me(principal: Principal = Depends(current_principal)) -> dict[str, str]:
    return {"username": principal.username, "role": principal.role}
