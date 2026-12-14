from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AppProject
from app.schemas import AppCreate, AppRead
from app.security import require_api_token

router = APIRouter(prefix="/api/apps", tags=["apps"], dependencies=[Depends(require_api_token)])


@router.get("", response_model=list[AppRead])
def list_apps(db: Session = Depends(get_db)) -> list[AppProject]:
    return list(db.scalars(select(AppProject).order_by(AppProject.created_at.desc())).all())


@router.post("", response_model=AppRead, status_code=status.HTTP_201_CREATED)
def create_app(payload: AppCreate, db: Session = Depends(get_db)) -> AppProject:
    project = AppProject(**payload.model_dump())
    db.add(project)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An app with this package ID already exists")
    db.refresh(project)
    return project


@router.get("/{app_id}", response_model=AppRead)
def get_app(app_id: str, db: Session = Depends(get_db)) -> AppProject:
    project = db.get(AppProject, app_id)
    if project is None:
        raise HTTPException(status_code=404, detail="App not found")
    return project
