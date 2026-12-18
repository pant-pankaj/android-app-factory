from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class AppProject(Base):
    __tablename__ = "app_projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    package_id: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_repository: Mapped[str | None] = mapped_column(String(500), nullable=True)
    signing_key_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    signing_key_alias: Mapped[str | None] = mapped_column(String(120), nullable=True)
    certificate_common_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    certificate_organization: Mapped[str | None] = mapped_column(String(128), nullable=True)
    certificate_organizational_unit: Mapped[str | None] = mapped_column(String(128), nullable=True)
    certificate_city: Mapped[str | None] = mapped_column(String(128), nullable=True)
    certificate_state: Mapped[str | None] = mapped_column(String(128), nullable=True)
    certificate_country: Mapped[str | None] = mapped_column(String(2), nullable=True)
    certificate_fingerprint_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    certificate_serial_number: Mapped[str | None] = mapped_column(String(128), nullable=True)
    certificate_validity_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    github_default_branch: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    jobs: Mapped[list["BuildJob"]] = relationship(back_populates="app", cascade="all, delete-orphan")


class BuildJob(Base):
    __tablename__ = "build_jobs"
    __table_args__ = (Index("ix_build_jobs_status_created", "status", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    app_id: Mapped[str] = mapped_column(ForeignKey("app_projects.id", ondelete="CASCADE"), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="queued", nullable=False)
    build_type: Mapped[str] = mapped_column(String(12), default="aab", nullable=False)
    requested_task: Mapped[str] = mapped_column(String(80), default="bundleRelease", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    artifact_path: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    source_revision: Mapped[str | None] = mapped_column(String(64), nullable=True)
    github_run_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    github_run_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    github_artifact_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    app: Mapped[AppProject] = relationship(back_populates="jobs")


class User(Base):
    """Dashboard login account. Roles: "admin" today; client roles can be added later."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(24), default="admin", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class UserSession(Base):
    """Server-side login session. Only a SHA-256 hash of the browser's token is stored."""

    __tablename__ = "user_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
