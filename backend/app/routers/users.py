"""Administrator-only management of dashboard accounts (clients and other admins)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AppProject, User, UserSession
from app.passwords import hash_password
from app.schemas import UserCreate, UserRead, UserUpdate
from app.security import Principal, require_admin

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("", response_model=list[UserRead])
def list_users(db: Session = Depends(get_db), _: Principal = Depends(require_admin)) -> list[User]:
    return list(db.scalars(select(User).order_by(User.role, User.username)).all())


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate, db: Session = Depends(get_db), _: Principal = Depends(require_admin)
) -> User:
    exists = db.scalar(select(User).where(func.lower(User.username) == payload.username.lower()))
    if exists is not None:
        raise HTTPException(status_code=409, detail="That username is already taken")
    user = User(
        username=payload.username,
        display_name=(payload.display_name or "").strip() or None,
        role=payload.role,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.patch("/{user_id}", response_model=UserRead)
def update_user(
    user_id: str, payload: UserUpdate, db: Session = Depends(get_db),
    principal: Principal = Depends(require_admin),
) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if payload.is_active is False and user.id == principal.user_id:
        raise HTTPException(status_code=409, detail="You cannot disable your own account")
    if payload.display_name is not None:
        user.display_name = payload.display_name.strip() or None
    sign_out = False
    if payload.is_active is not None:
        user.is_active = payload.is_active
        sign_out = not payload.is_active
    if payload.password:
        user.password_hash = hash_password(payload.password)
        sign_out = True
    if sign_out:
        db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    db.commit()
    db.refresh(user)
    return user


@router.get("/{user_id}/apps")
def user_app_count(
    user_id: str, db: Session = Depends(get_db), _: Principal = Depends(require_admin)
) -> dict[str, int]:
    count = db.scalar(select(func.count()).select_from(AppProject).where(AppProject.owner_user_id == user_id))
    return {"apps": count or 0}
