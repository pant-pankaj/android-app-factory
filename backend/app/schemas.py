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

    @field_validator("package_id")
    @classmethod
    def validate_package_id(cls, value: str) -> str:
        value = value.strip()
        if not PACKAGE_PATTERN.fullmatch(value):
            raise ValueError("Use a valid Android application ID, e.g. com.example.myapp")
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
    created_at: datetime
    updated_at: datetime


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
