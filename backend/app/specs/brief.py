"""The client brief: what the Factory needs to know before it designs an app."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Capability = Literal[
    "camera", "photo_library", "location", "maps", "push_notifications",
    "local_notifications", "biometric", "barcode_scan", "bluetooth", "background_sync",
    "file_export", "audio_recording", "contacts", "payments",
]
SensitiveData = Literal[
    "health", "financial", "precise_location", "children", "contacts", "photos",
    "government_id", "messages",
]
TeamSkill = Literal[
    "kotlin_java", "dart_flutter", "csharp_dotnet", "javascript_react", "web_html_css",
]
Personality = Literal["calm", "playful", "premium", "bold", "utilitarian", "friendly"]

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


class Feature(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    description: str = Field(min_length=5, max_length=600)
    priority: Literal["must", "should", "could"] = "must"
    capabilities: list[Capability] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list, description="Names of data entities it uses")
    roles: list[str] = Field(default_factory=list, description="Roles that use it; empty = everyone")


class Journey(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    role: str | None = Field(default=None, max_length=60)
    steps: list[str] = Field(min_length=1, max_length=12)
    features: list[str] = Field(default_factory=list, description="Feature names it walks through")


class Entity(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    fields: list[str] = Field(min_length=1, max_length=40)
    sensitive: bool = False
    description: str | None = Field(default=None, max_length=300)


class Brand(BaseModel):
    primary_color: str
    secondary_color: str | None = None
    personality: Personality = "friendly"
    font_preference: str | None = Field(default=None, max_length=60)
    dark_mode: Literal["system", "light_only", "dark_only"] = "system"
    tone_of_voice: str | None = Field(default=None, max_length=200)
    visual_references: list[str] = Field(default_factory=list, max_length=10)
    logo_provided: bool = False

    @field_validator("primary_color", "secondary_color")
    @classmethod
    def validate_hex(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not HEX.fullmatch(value):
            raise ValueError("Use a hex colour like #1E6B52")
        return value.upper()


class ClientBrief(BaseModel):
    client_name: str = Field(min_length=2, max_length=120)
    app_name: str = Field(min_length=1, max_length=60)
    purpose: str = Field(min_length=10, max_length=800)
    problem: str = Field(min_length=10, max_length=800)
    audience: str = Field(min_length=5, max_length=400)
    out_of_scope: list[str] = Field(default_factory=list, max_length=20)

    features: list[Feature] = Field(min_length=1, max_length=30)
    user_roles: list[str] = Field(default_factory=lambda: ["User"], min_length=1, max_length=8)
    journeys: list[Journey] = Field(default_factory=list, max_length=20)
    screens: list[str] = Field(default_factory=list, max_length=12,
                               description="Optional top-level screens; derived from features if empty")
    entities: list[Entity] = Field(default_factory=list, max_length=30)

    brand: Brand

    target_devices: Literal["low_end", "mainstream", "high_end", "mixed"] = "mixed"
    connectivity: Literal["always_online", "mostly_online", "often_offline", "offline_first"] = "mostly_online"
    backend: Literal["none", "existing_api", "new_backend", "third_party_service"] = "none"
    integrations: list[str] = Field(default_factory=list, max_length=15)
    authentication: Literal["none", "email_password", "phone_otp", "social", "sso"] = "none"
    sensitive_data: list[SensitiveData] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=lambda: ["en"], min_length=1, max_length=12)
    accessibility_needs: list[str] = Field(default_factory=list, max_length=10)

    team_skills: list[TeamSkill] = Field(default_factory=list,
                                         description="Who maintains the app after handover")
    existing_web_app: bool = False
    future_platforms: list[Literal["ios", "web", "desktop"]] = Field(default_factory=list)
    expected_users: Literal["tens", "hundreds", "thousands", "large"] = "hundreds"

    analytics: Literal["none", "privacy_friendly", "full"] = "none"
    crash_reporting: bool = False
    monetization: Literal["none", "paid", "in_app_purchase", "subscription", "ads"] = "none"
    min_android_api: int | None = Field(default=None, ge=24, le=35)
    store_category: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("languages")
    @classmethod
    def validate_languages(cls, value: list[str]) -> list[str]:
        cleaned = []
        for item in value:
            code = item.strip().lower()
            if not re.fullmatch(r"[a-z]{2,3}(-[a-z0-9]{2,8})?", code):
                raise ValueError(f"Language '{item}' should be a code like en, hi or pt-br")
            if code not in cleaned:
                cleaned.append(code)
        return cleaned

    @model_validator(mode="after")
    def check_references(self) -> ClientBrief:
        feature_names = {f.name.lower() for f in self.features}
        if len(feature_names) != len(self.features):
            raise ValueError("Each feature needs its own name")
        entity_names = {e.name.lower() for e in self.entities}
        roles = {r.lower() for r in self.user_roles}
        for feature in self.features:
            for name in feature.entities:
                if name.lower() not in entity_names:
                    raise ValueError(f"Feature '{feature.name}' uses entity '{name}', which is not in the entity list")
            for role in feature.roles:
                if role.lower() not in roles:
                    raise ValueError(f"Feature '{feature.name}' names role '{role}', which is not in user_roles")
        for journey in self.journeys:
            for name in journey.features:
                if name.lower() not in feature_names:
                    raise ValueError(f"Journey '{journey.name}' names feature '{name}', which is not in the feature list")
            if journey.role and journey.role.lower() not in roles:
                raise ValueError(f"Journey '{journey.name}' names role '{journey.role}', which is not in user_roles")
        return self

    @property
    def capabilities(self) -> list[str]:
        seen: list[str] = []
        for feature in self.features:
            for cap in feature.capabilities:
                if cap not in seen:
                    seen.append(cap)
        return seen
