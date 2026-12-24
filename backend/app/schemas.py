import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PACKAGE_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$")


class AppCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    package_id: str = Field(min_length=3, max_length=255)
    description: str | None = Field(default=None, max_length=4000)
    source_repository: str | None = Field(default=None, max_length=500)
    certificate_common_name: str = Field(min_length=1, max_length=128)
    certificate_organization: str = Field(min_length=1, max_length=128)
    certificate_organizational_unit: str = Field(min_length=1, max_length=128)
    certificate_city: str = Field(min_length=1, max_length=128)
    certificate_state: str = Field(min_length=1, max_length=128)
    certificate_country: str = Field(min_length=2, max_length=2)
    # Taken from the approved specification for new apps; only needed for an existing repository.
    technology: Literal["native", "flutter", "maui", "react_native", "capacitor"] | None = None
    owner_user_id: str | None = Field(default=None, max_length=36)
    # Approved specification this app is generated from (required when no repository is given).
    spec_id: str | None = Field(default=None, max_length=36)

    @field_validator("package_id")
    @classmethod
    def validate_package_id(cls, value: str) -> str:
        value = value.strip()
        if not PACKAGE_PATTERN.fullmatch(value):
            raise ValueError("Use a valid Android application ID, e.g. com.example.myapp")
        return value

    @field_validator("certificate_country")
    @classmethod
    def validate_country_code(cls, value: str) -> str:
        value = value.strip().upper()
        if not re.fullmatch(r"[A-Z]{2}", value):
            raise ValueError("Country must be a two-letter ISO country code, e.g. US or IN")
        return value

    @field_validator("certificate_common_name", "certificate_organization",
                     "certificate_organizational_unit", "certificate_city", "certificate_state")
    @classmethod
    def normalize_certificate_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Certificate details cannot be blank")
        return value

    @field_validator("source_repository")
    @classmethod
    def validate_repository(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.strip()
            if not value.startswith(("https://github.com/", "https://www.github.com/")):
                raise ValueError("Source repository must be an HTTPS GitHub repository URL")
        return value


class AppRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    package_id: str
    description: str | None
    source_repository: str | None
    github_default_branch: str | None = None
    signing_key_alias: str | None = None
    certificate_common_name: str | None = None
    certificate_organization: str | None = None
    certificate_organizational_unit: str | None = None
    certificate_city: str | None = None
    certificate_state: str | None = None
    certificate_country: str | None = None
    certificate_fingerprint_sha256: str | None = None
    certificate_serial_number: str | None = None
    certificate_validity_days: int | None = None
    technology: str | None = "native"
    spec_id: str | None = None
    owner_user_id: str | None = None
    owner_username: str | None = None
    owner_display_name: str | None = None
    created_at: datetime
    updated_at: datetime

    @field_validator("technology", mode="before")
    @classmethod
    def default_technology(cls, value: str | None) -> str:
        return value or "native"


class BuildJobCreate(BaseModel):
    build_type: Literal["apk", "aab"] = "aab"
    requested_task: Literal["assembleRelease", "bundleRelease"] | None = None


class BuildJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    app_id: str
    status: str
    build_type: str
    requested_task: str
    error_message: str | None
    source_revision: str | None = None
    github_run_id: int | None = None
    github_run_url: str | None = None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class OwnerAssign(BaseModel):
    owner_user_id: str | None = Field(default=None, max_length=36)


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    password: str = Field(min_length=12, max_length=256)
    display_name: str | None = Field(default=None, max_length=120)
    role: Literal["client", "admin"] = "client"


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=12, max_length=256)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    username: str
    display_name: str | None = None
    role: str
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None = None
