"""Compares apps for copied specifications, copied source and identical dependency sets.

This is an originality check on the product. It says nothing about how Google Play sees an app.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import PurePosixPath

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AppProject
from app.repo_files import RepoFiles
from app.specs import SPEC_FILES

CODE_SUFFIXES = {
    ".kt", ".java", ".dart", ".cs", ".xaml", ".js", ".jsx", ".ts", ".tsx", ".mjs",
    ".html", ".css", ".scss", ".vue", ".svelte",
}
MIN_CODE_LENGTH = 300  # shorter files are usually entry points the framework dictates
MIN_SPEC_LINE = 40
MIN_DEPENDENCIES = 4
_GRADLE_DEPENDENCY = re.compile(
    r"""\b(?:implementation|api|ksp|kapt)\s*\(?\s*(?:platform\()?["']([\w.-]+:[\w.-]+)"""
)
_CATALOG_MODULE = re.compile(r"""\bmodule\s*=\s*["']([\w.-]+:[\w.-]+)["']""")
_NUGET = re.compile(r'<PackageReference\s+Include="([^"]+)"')


def _digest(text: str) -> str:
    return hashlib.sha256(" ".join(text.split()).lower().encode()).hexdigest()[:16]


def _dependencies(files: RepoFiles) -> set[str]:
    found: set[str] = set()
    for path, text in files.text.items():
        name = PurePosixPath(path).name
        try:
            if name == "package.json":
                data = json.loads(text)
                found |= set(data.get("dependencies") or {}) | set(data.get("devDependencies") or {})
            elif name == "pubspec.yaml":
                data = yaml.safe_load(text) or {}
                found |= set(data.get("dependencies") or {}) | set(data.get("dev_dependencies") or {})
            elif name.startswith("build.gradle"):
                found |= set(_GRADLE_DEPENDENCY.findall(text))
            elif name.endswith(".versions.toml"):
                found |= set(_CATALOG_MODULE.findall(text))
            elif name.endswith(".csproj"):
                found |= set(_NUGET.findall(text))
        except (ValueError, AttributeError, TypeError, yaml.YAMLError):
            continue  # an unreadable manifest is the build's problem, not this check's
    return found


def build_profile(files: RepoFiles) -> dict:
    """Fingerprints of one app that later comparisons need; holds no source text."""
    specs = {}
    for name in SPEC_FILES:
        lines = [line.strip() for line in files.text.get(name, "").splitlines()]
        specs[name] = sorted({_digest(line) for line in lines if len(line) >= MIN_SPEC_LINE and line[0] != "#"})
    code = {
        _digest(text)
        for path, text in files.text.items()
        if PurePosixPath(path).suffix.lower() in CODE_SUFFIXES and len(text) >= MIN_CODE_LENGTH
    }
    return {
        "has_specs": all(name in files.text for name in SPEC_FILES),
        "specs": specs,
        "code": sorted(code),
        "dependencies": sorted(_dependencies(files)),
    }


def _shared(mine: list[str], theirs: list[str]) -> float:
    """Share of the smaller set that also appears in the other one."""
    smaller = min(len(mine), len(theirs))
    return len(set(mine) & set(theirs)) / smaller if smaller else 0.0


def compare_profiles(mine: dict, theirs: dict, label: str) -> list[dict]:
    findings = []
    copied = [
        name for name in SPEC_FILES if _shared(mine["specs"].get(name, []), theirs["specs"].get(name, [])) >= 0.5
    ]
    if copied:
        findings.append({"level": "error", "message": f"Shares most of its text with {label}: {', '.join(copied)}."})
    if _shared(mine["code"], theirs["code"]) >= 0.2:
        count = len(set(mine["code"]) & set(theirs["code"]))
        findings.append({"level": "warning", "message": f"{count} source file(s) are identical to files in {label}."})
    dependencies = mine["dependencies"]
    if len(dependencies) >= MIN_DEPENDENCIES and dependencies == theirs["dependencies"]:
        findings.append({
            "level": "warning",
            "message": f"Has exactly the same {len(dependencies)} dependencies as {label}. "
                       "Check that each one is needed here.",
        })
    return findings


def compare_with_registered_apps(db: Session, project: AppProject) -> tuple[list[dict], int]:
    """Compare against every other app. Returns findings and how many apps had no profile yet."""
    mine = json.loads(project.source_profile)
    findings, unknown = [], 0
    for other in db.scalars(select(AppProject).where(AppProject.id != project.id)).unique():
        if other.source_profile:
            findings.extend(compare_profiles(mine, json.loads(other.source_profile), other.name))
        else:
            unknown += 1
    return findings, unknown
