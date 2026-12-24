import json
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
    # "native", "flutter" or "maui"; NULL on apps created before technologies existed (= native).
    technology: Mapped[str | None] = mapped_column(String(24), nullable=True, default="native")
    # Approved specification the app was generated from (NULL for apps created before specs).
    spec_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    # JSON fingerprints of the app's specs, code and dependencies (see app.distinctness).
    source_profile: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Client account that owns this app; NULL = visible to administrators only.
    owner_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    jobs: Mapped[list["BuildJob"]] = relationship(back_populates="app", cascade="all, delete-orphan")
    owner: Mapped["User | None"] = relationship(foreign_keys=[owner_user_id], lazy="joined")

    @property
    def has_specs(self) -> bool:
        return bool(self.source_profile and json.loads(self.source_profile)["has_specs"])

    @property
    def owner_username(self) -> str | None:
        return self.owner.username if self.owner else None

    @property
    def owner_display_name(self) -> str | None:
        return (self.owner.display_name or self.owner.username) if self.owner else None


class AppSpec(Base):
    """One app's specification: the client brief, the derived spec, and its approval."""

    __tablename__ = "app_specs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    app_name: Mapped[str] = mapped_column(String(120), nullable=False)
    client_name: Mapped[str] = mapped_column(String(120), nullable=False)
    owner_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    technology: Mapped[str] = mapped_column(String(24), nullable=False)
    brief_json: Mapped[str] = mapped_column(Text, nullable=False)
    spec_json: Mapped[str] = mapped_column(Text, nullable=False)
    technology_override: Mapped[str | None] = mapped_column(String(24), nullable=True)
    override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # draft -> approved -> used (an app was generated from it)
    status: Mapped[str] = mapped_column(String(16), default="draft", nullable=False)
    acknowledgements_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    app_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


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
    """Dashboard login account. Role "admin" manages everything; "client" sees only their own apps."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(24), default="admin", nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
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
