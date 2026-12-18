"""Starter projects and GitHub Actions release workflows, one module per technology."""

from types import ModuleType

from app.starters import flutter, maui, native

TECHNOLOGIES: dict[str, ModuleType] = {"native": native, "flutter": flutter, "maui": maui}


def get(technology: str | None) -> ModuleType:
    """Return the starter module; apps created before technologies existed are native."""
    return TECHNOLOGIES.get(technology or "native", native)
