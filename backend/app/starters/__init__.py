"""Starter projects and GitHub Actions release workflows, one module per technology."""

from types import ModuleType

from app.starters import capacitor, flutter, maui, native, react_native

TECHNOLOGIES: dict[str, ModuleType] = {
    "native": native,
    "flutter": flutter,
    "maui": maui,
    "react_native": react_native,
    "capacitor": capacitor,
}


def get(technology: str | None) -> ModuleType:
    """Return the starter module; apps created before technologies existed are native."""
    return TECHNOLOGIES.get(technology or "native", native)


def java_version(technology: str | None) -> str:
    """JDK the technology's release workflow installs."""
    return getattr(get(technology), "JAVA_VERSION", "17")
