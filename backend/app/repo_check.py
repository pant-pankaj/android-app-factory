"""Checks that an existing app repository is ready to be registered in the factory.

Can be run on a local checkout before registering:

    python -m app.repo_check <folder> <technology> <application id>
"""

from __future__ import annotations

import re
import sys
from pathlib import Path, PurePosixPath

import yaml

from app.repo_files import RepoFiles
from app.specs import SPEC_FILES

WORKFLOW_PATH = ".github/workflows/android-build.yml"
MIN_TARGET_SDK = 36  # Google Play's minimum for new apps since 31 August 2026
SIGNING_SECRETS = (
    "AAF_SIGNING_KEYSTORE_BASE64", "AAF_SIGNING_STORE_PASSWORD",
    "AAF_SIGNING_KEY_PASSWORD", "AAF_SIGNING_KEY_ALIAS",
)
_PLACEHOLDER = re.compile(r"\b(?:TBD|FIXME)\b|\bTODO:|\[TODO\]|lorem ipsum", re.IGNORECASE)
_KEY_SUFFIXES = {".jks", ".keystore", ".p12", ".pfx"}
_ID_PATTERNS = (
    (re.compile(r"build\.gradle(\.kts)?$"), re.compile(r"""\bapplicationId\s*=?\s*["']([^"']+)["']""")),
    (re.compile(r"\.csproj$"), re.compile(r"<ApplicationId>\s*([^<\s]+)\s*</ApplicationId>")),
    (re.compile(r"(^|/)app\.json$"), re.compile(r'"package"\s*:\s*"([^"]+)"')),
    (re.compile(r"(^|/)app\.config\.[jt]s$"), re.compile(r"""\bpackage\s*:\s*["']([^"']+)["']""")),
    (re.compile(r"(^|/)capacitor\.config\.(json|ts|js)$"), re.compile(r"""\bappId["']?\s*:\s*["']([^"']+)["']""")),
)


def spec_problems(files: RepoFiles) -> list[str]:
    """Which of the eight specification files are missing, empty or unfinished."""
    problems = []
    for name in SPEC_FILES:
        text = files.text.get(name)
        if text is None:
            problems.append(f"{name} is missing from the repository root.")
            continue
        body = " ".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
        if len(body.strip()) < 40:
            problems.append(f"{name} has headings but almost no content.")
        elif placeholder := _PLACEHOLDER.search(text):
            problems.append(f"{name} still contains the placeholder '{placeholder.group(0)}'.")
    return problems


def workflow_problems(source: str) -> list[str]:
    """Differences between a repository's own release workflow and what the factory relies on."""
    where = WORKFLOW_PATH
    try:
        workflow = yaml.safe_load(source)
    except yaml.YAMLError:
        return [f"{where} is not valid YAML."]
    if not isinstance(workflow, dict) or not isinstance(workflow.get("jobs"), dict):
        return [f"{where} has no jobs."]
    problems = []
    triggers = workflow.get("on", workflow.get(True))  # YAML 1.1 reads the key `on` as true
    if not isinstance(triggers, dict) or set(triggers) != {"workflow_dispatch"}:
        problems.append(f"{where} must run on workflow_dispatch only, because it reads signing secrets.")
    dispatch = triggers.get("workflow_dispatch") if isinstance(triggers, dict) else None
    inputs = (dispatch or {}).get("inputs") or {}
    options = (inputs.get("build_type") or {}).get("options") or []
    if not {"apk", "aab"} <= set(options):
        problems.append(f"{where} needs a build_type input with the options aab and apk.")

    jobs = [job.get("steps") or [] for job in workflow["jobs"].values() if isinstance(job, dict)]
    build_steps = next(
        (steps for steps in jobs if {"Build APK", "Build AAB"} <= {step.get("name") for step in steps}), None
    )
    if build_steps is None:
        problems.append(f"{where} needs steps named exactly 'Build APK' and 'Build AAB' in the same job.")
    else:
        for step in build_steps:
            kind = {"Build APK": "apk", "Build AAB": "aab"}.get(step.get("name"))
            condition = str(step.get("if", "")).replace('"', "'").replace(" ", "")
            if kind and f"inputs.build_type=='{kind}'" not in condition:
                problems.append(f"The '{step['name']}' step needs: if: inputs.build_type == '{kind}'.")
    uploads = [
        re.sub(r"\s", "", str((step.get("with") or {}).get("name", "")))
        for steps in jobs for step in steps
        if str(step.get("uses", "")).startswith("actions/upload-artifact@")
    ]
    if not any(
        re.match(r"android-\$\{\{(github\.event\.)?inputs\.build_type\}\}-", name) for name in uploads
    ):
        problems.append(
            f"{where} must upload an artifact named "
            "android-${{ inputs.build_type }}-${{ github.run_number }}."
        )
    missing = [name for name in SIGNING_SECRETS if f"secrets.{name}" not in source]
    if missing:
        problems.append(f"{where} does not use the signing secret(s) {', '.join(missing)}.")
    return problems


def _has(files: RepoFiles, name: str, marker: str = "") -> bool:
    return any(
        re.search(name, path) and marker in text for path, text in files.text.items()
    )


def _uses_technology(files: RepoFiles, technology: str) -> bool:
    return {
        "native": lambda: _has(files, r"build\.gradle(\.kts)?$") and not _has(files, r"(^|/)pubspec\.yaml$"),
        "flutter": lambda: _has(files, r"^pubspec\.yaml$"),
        "maui": lambda: _has(files, r"\.csproj$", "<UseMaui>true"),
        "react_native": lambda: _has(files, r"^package\.json$", '"react-native"'),
        "capacitor": lambda: _has(files, r"^package\.json$", '"@capacitor/core"'),
    }[technology]()


def check_repository(files: RepoFiles, technology: str, package_id: str) -> dict[str, list[str]]:
    """Return `problems` that block registration and `warnings` that do not."""
    problems = spec_problems(files)
    warnings = []
    if not _uses_technology(files, technology):
        problems.append(f"The repository does not look like a {technology} project.")
    keys = [
        path for path in files.paths
        if PurePosixPath(path).suffix.lower() in _KEY_SUFFIXES and PurePosixPath(path).name != "debug.keystore"
    ]
    if keys:
        problems.append(f"Remove committed signing keys: {', '.join(keys[:5])}.")
    declared = {
        found
        for path, text in files.text.items()
        for name, pattern in _ID_PATTERNS if name.search(path)
        for found in pattern.findall(text)
    }
    if declared and package_id not in declared:
        problems.append(
            f"The project's application ID is {', '.join(sorted(declared))}, not {package_id}."
        )
    targets = [
        int(value)
        for path, text in files.text.items() if re.search(r"build\.gradle(\.kts)?$", path)
        for value in re.findall(r"\btargetSdk(?:Version)?\s*=?\s*(\d+)", text)
    ]
    if targets and max(targets) < MIN_TARGET_SDK:
        warnings.append(
            f"Targets API {max(targets)}; Google Play requires {MIN_TARGET_SDK} or higher for new apps."
        )
    if WORKFLOW_PATH in files.text:
        problems.extend(workflow_problems(files.text[WORKFLOW_PATH]))
    else:
        warnings.append(f"No {WORKFLOW_PATH}; the factory will add its standard one for {technology}.")
    return {"problems": problems, "warnings": warnings}


def main(argv: list[str]) -> int:
    folder, technology, package_id = argv
    result = check_repository(RepoFiles.from_folder(Path(folder)), technology, package_id)
    for level, items in result.items():
        for item in items:
            print(f"{level[:-1]}: {item}")
    print("Not ready to register." if result["problems"] else "Ready to register.")
    return 1 if result["problems"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
