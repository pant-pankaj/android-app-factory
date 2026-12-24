"""The eight specification files written from a hand-written product brief (no derived decisions).

Nothing here supplies product decisions: a section exists only when the brief answers it, so two
apps share headings at most, never content.
"""

from __future__ import annotations

from app.schemas import ProductBrief

SPEC_FILES = (
    "APP_SPEC.md", "DESIGN_SYSTEM.md", "ARCHITECTURE.md", "TECH_STACK.md",
    "DATA_AND_API.md", "SECURITY_PRIVACY.md", "TEST_PLAN.md", "RELEASE.md",
)


def _document(title: str, sections: list[tuple[str, str | None]]) -> str:
    lines = [f"# {title}", ""]
    for heading, body in sections:
        if body:
            lines += [f"## {heading}", "", body, ""]
    return "\n".join(lines)


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {item}" for item in items)


def spec_files(name: str, package_id: str, technology_label: str, brief: ProductBrief) -> dict[str, str]:
    """Return the specification pack for one app, keyed by file name."""
    colours = [
        f"{label}: `{value}`"
        for label, value in (("Primary", brief.primary_color), ("Background", brief.background_color))
        if value
    ]
    return {
        "APP_SPEC.md": _document(f"{name}: product specification", [
            ("Purpose", brief.purpose),
            ("Who it is for", brief.audience),
            ("Features", _bullets(brief.features)),
            ("Screens and journeys", _bullets(brief.screens)),
        ]),
        "DESIGN_SYSTEM.md": _document(f"{name}: design system", [
            ("Look and feel", brief.design),
            ("Brand colours", _bullets(colours)),
        ]),
        "ARCHITECTURE.md": _document(f"{name}: architecture", [
            ("Structure and main decisions", brief.architecture),
        ]),
        "TECH_STACK.md": _document(f"{name}: technology", [
            ("Technology", technology_label),
            ("Why it suits this app", brief.technology_reason),
            ("Dependencies and what each is for",
             _bullets(brief.dependencies) or "None beyond the platform itself."),
        ]),
        "DATA_AND_API.md": _document(f"{name}: data and APIs", [
            ("Data, storage and integrations", brief.data_and_api),
        ]),
        "SECURITY_PRIVACY.md": _document(f"{name}: security and privacy", [
            ("Handling of personal data", brief.privacy),
            ("Android permissions and why each is needed",
             _bullets(brief.permissions) or "None requested."),
        ]),
        "TEST_PLAN.md": _document(f"{name}: test plan", [
            ("What must work before release", _bullets(brief.acceptance)),
        ]),
        "RELEASE.md": _document(f"{name}: release", [
            ("Application ID", f"`{package_id}` (permanent once published)"),
            ("Release plan", brief.release),
        ]),
    }
