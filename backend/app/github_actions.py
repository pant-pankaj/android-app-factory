"""GitHub REST integration for private Android app repositories and Actions builds."""
from __future__ import annotations

import base64
import re
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from nacl.public import PublicKey, SealedBox

from app import starters
from app.settings import settings
from app.specs.consistency import check_project

API = "https://api.github.com"
API_VERSION = "2022-11-28"


class GitHubIntegrationError(RuntimeError):
    pass


def repository_name(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in {"github.com", "www.github.com"} or parsed.query or parsed.fragment:
        raise GitHubIntegrationError("Source repository must be an HTTPS GitHub URL")
    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if len(parts) != 2:
        raise GitHubIntegrationError("Source repository URL must identify owner/repository")
    owner, name = parts
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", owner) or not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
        raise GitHubIntegrationError("Invalid GitHub repository name")
    return f"{owner}/{name.removesuffix('.git')}"


class GitHubActions:
    def __init__(self, token: str | None = None) -> None:
        self.token = (token if token is not None else settings.github_token).strip()
        if not self.token:
            raise GitHubIntegrationError("GitHub integration is not configured on the factory server")
        self.client = httpx.Client(
            base_url=settings.github_api_base_url.rstrip("/"),
            timeout=httpx.Timeout(180.0, connect=15.0),
            follow_redirects=True,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": API_VERSION,
                "User-Agent": "Android-App-Factory",
            },
        )

    def close(self) -> None:
        self.client.close()

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            response = self.client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise GitHubIntegrationError(f"GitHub API request failed: {type(exc).__name__}") from exc
        if response.status_code >= 400:
            try:
                detail = response.json().get("message", response.text)
            except ValueError:
                detail = response.text
            raise GitHubIntegrationError(
                f"GitHub API returned {response.status_code}: {str(detail)[:400]}"
            )
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    def create_private_repository(self, name: str, description: str) -> dict[str, Any]:
        return self._request(
            "POST",
            "/user/repos",
            json={"name": name, "description": description, "private": True, "auto_init": True},
        )

    def put_file(self, full_name: str, branch: str, path: str, content: str, message: str) -> None:
        import base64

        endpoint = f"/repos/{full_name}/contents/{path}"
        self._request(
            "PUT",
            endpoint,
            json={
                "message": message,
                "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
                "branch": branch,
            },
        )

    def get_repository(self, full_name: str) -> dict[str, Any]:
        return self._request("GET", f"/repos/{full_name}")

    def head_sha(self, full_name: str, branch: str) -> str:
        result = self._request("GET", f"/repos/{full_name}/git/ref/heads/{branch}")
        return result["object"]["sha"]

    def put_secret(self, full_name: str, name: str, value: str) -> None:
        public = self._request("GET", f"/repos/{full_name}/actions/secrets/public-key")
        sealed = SealedBox(PublicKey(base64.b64decode(public["key"]))).encrypt(value.encode("utf-8"))
        self._request(
            "PUT",
            f"/repos/{full_name}/actions/secrets/{name}",
            json={
                "encrypted_value": base64.b64encode(sealed).decode("ascii"),
                "key_id": public["key_id"],
            },
        )

    def provision_secrets(self, full_name: str, signing: dict[str, str]) -> None:
        mapping = {
            "AAF_SIGNING_KEYSTORE_BASE64": signing["keystore_b64"],
            "AAF_SIGNING_STORE_PASSWORD": signing["store_password"],
            "AAF_SIGNING_KEY_PASSWORD": signing["key_password"],
            "AAF_SIGNING_KEY_ALIAS": signing["key_alias"],
        }
        for name, value in mapping.items():
            self.put_secret(full_name, name, value)

    def put_variable(self, full_name: str, name: str, value: str) -> None:
        """Create or update a plain (non-secret) GitHub Actions repository variable."""
        try:
            response = self.client.post(
                f"/repos/{full_name}/actions/variables", json={"name": name, "value": value}
            )
            if response.status_code == 409:
                response = self.client.patch(
                    f"/repos/{full_name}/actions/variables/{name}", json={"name": name, "value": value}
                )
        except httpx.HTTPError as exc:
            raise GitHubIntegrationError(f"Could not set repository variable: {type(exc).__name__}") from exc
        if response.status_code >= 400:
            raise GitHubIntegrationError(f"Could not set repository variable {name} (HTTP {response.status_code})")

    def provision_app_variables(self, full_name: str, package_id: str, app_name: str) -> None:
        self.put_variable(full_name, "AAF_APPLICATION_ID", package_id)
        self.put_variable(full_name, "AAF_APP_LABEL", app_name)

    def install_workflow(self, full_name: str, branch: str, technology: str = "native") -> None:
        path = ".github/workflows/android-build.yml"
        workflow = starters.get(technology).workflow()
        try:
            existing = self.client.get(f"/repos/{full_name}/contents/{path}", params={"ref": branch})
        except httpx.HTTPError as exc:
            raise GitHubIntegrationError(f"Could not inspect workflow file: {type(exc).__name__}") from exc
        if existing.status_code == 404:
            self._request(
                "PUT",
                f"/repos/{full_name}/contents/{path}",
                json={"message": "Add Android App Factory release workflow", "content": base64.b64encode(workflow.encode()).decode(), "branch": branch},
            )
        elif existing.status_code < 400:
            current = existing.json()
            decoded = base64.b64decode(current["content"]).decode("utf-8")
            if decoded != workflow:
                self._request(
                    "PUT",
                    f"/repos/{full_name}/contents/{path}",
                    json={"message": "Update Android App Factory release workflow", "content": base64.b64encode(workflow.encode()).decode(), "sha": current["sha"], "branch": branch},
                )
        else:
            raise GitHubIntegrationError(f"Could not inspect workflow file (HTTP {existing.status_code})")

    def generate_android_repository(
        self, name: str, package_id: str, description: str,
        technology: str = "native", app_name: str | None = None,
        spec: dict | None = None, documents: dict[str, str] | None = None,
    ) -> tuple[str, str]:
        starter = starters.get(technology)
        files = starter.files(package_id, app_name or description, spec=spec)
        if spec is not None:
            problems = check_project(spec, files)
            if problems:  # checked before the repository exists, so nothing is left half-made
                raise GitHubIntegrationError("Generated project does not match its specification: " + "; ".join(problems))
            files = {**files, **(documents or {})}
        repo = self.create_private_repository(name, description[:350])
        full_name = repo["full_name"]
        branch = repo.get("default_branch") or "main"
        message = "Create app from its approved specification" if spec is not None else "Create starter project"
        for path, content in files.items():
            if path == "README.md":
                self.put_or_replace_file(full_name, branch, path, content, message)
            else:
                self.put_file(full_name, branch, path, content, message)
        return full_name, branch

    def put_or_replace_file(self, full_name: str, branch: str, path: str, content: str, message: str) -> None:
        """Write a file, replacing one GitHub created (auto_init adds a README.md)."""
        try:
            existing = self.client.get(f"/repos/{full_name}/contents/{path}", params={"ref": branch})
        except httpx.HTTPError as exc:
            raise GitHubIntegrationError(f"Could not inspect {path}: {type(exc).__name__}") from exc
        body = {"message": message, "content": base64.b64encode(content.encode("utf-8")).decode("ascii"), "branch": branch}
        if existing.status_code < 400:
            body["sha"] = existing.json()["sha"]
        elif existing.status_code != 404:
            raise GitHubIntegrationError(f"Could not inspect {path} (HTTP {existing.status_code})")
        self._request("PUT", f"/repos/{full_name}/contents/{path}", json=body)

    def add_spec_documents(self, full_name: str, branch: str, documents: dict[str, str]) -> None:
        """Add the specification files to an existing repository, never overwriting its own."""
        for name, content in documents.items():
            path = f"spec/{name}"
            try:
                existing = self.client.get(f"/repos/{full_name}/contents/{path}", params={"ref": branch})
            except httpx.HTTPError as exc:
                raise GitHubIntegrationError(f"Could not inspect {path}: {type(exc).__name__}") from exc
            if existing.status_code == 404:
                self.put_file(full_name, branch, path, content, "Add the app's approved specification")
            elif existing.status_code >= 400:
                raise GitHubIntegrationError(f"Could not inspect {path} (HTTP {existing.status_code})")

    def prepare_repository(self, full_name: str, signing: dict[str, str]) -> tuple[str, str]:
        repo = self.get_repository(full_name)
        if repo.get("visibility") != "private":
            raise GitHubIntegrationError("Android app source repositories must be private before signing secrets are installed")
        branch = repo.get("default_branch") or "main"
        self.install_workflow(full_name, branch)
        self.provision_secrets(full_name, signing)
        return branch, self.head_sha(full_name, branch)

    def download_source_archive(self, full_name: str, branch: str) -> bytes:
        """Download a repository snapshot through the authenticated GitHub API."""
        try:
            response = self.client.get(f"/repos/{full_name}/zipball/{branch}")
        except httpx.HTTPError as exc:
            raise GitHubIntegrationError(f"GitHub source download failed: {type(exc).__name__}") from exc
        if response.status_code >= 400:
            raise GitHubIntegrationError(f"GitHub source download failed (HTTP {response.status_code})")
        if not response.content or len(response.content) > 250 * 1024 * 1024:
            raise GitHubIntegrationError("GitHub source archive is empty or exceeds the 250 MB export limit")
        if not response.content.startswith(b"PK"):
            raise GitHubIntegrationError("GitHub did not return a valid source ZIP archive")
        return response.content

    def dispatch(self, full_name: str, branch: str, build_type: str) -> tuple[str, str]:
        workflow = "android-build.yml"
        self._request(
            "POST",
            f"/repos/{full_name}/actions/workflows/{workflow}/dispatches",
            json={"ref": branch, "inputs": {"build_type": build_type}},
        )
        sha = self.head_sha(full_name, branch)
        return sha, f"https://github.com/{full_name}/actions/workflows/{workflow}"

    def latest_run(self, full_name: str, branch: str, sha: str, build_type: str) -> dict[str, Any] | None:
        """Find the run for this commit whose executed build step matches the requested artifact."""
        result = self._request(
            "GET",
            f"/repos/{full_name}/actions/workflows/android-build.yml/runs",
            params={"branch": branch, "event": "workflow_dispatch", "per_page": 20},
        )
        expected_step = "Build APK" if build_type == "apk" else "Build AAB"
        skipped_step = "Build AAB" if build_type == "apk" else "Build APK"
        matches = [
            run for run in result.get("workflow_runs", [])
            if run.get("head_sha") == sha
        ]
        for run in matches:
            jobs_result = self._request(
                "GET",
                f"/repos/{full_name}/actions/runs/{run['id']}/jobs",
                params={"per_page": 100},
            )
            for job in jobs_result.get("jobs", []):
                steps = {step.get("name"): step.get("conclusion") for step in job.get("steps", [])}
                if expected_step in steps and steps[expected_step] != "skipped" and steps.get(skipped_step) == "skipped":
                    return run
        return None

    def run(self, full_name: str, run_id: int) -> dict[str, Any]:
        return self._request("GET", f"/repos/{full_name}/actions/runs/{run_id}")

    def artifacts(self, full_name: str, run_id: int) -> list[dict[str, Any]]:
        result = self._request("GET", f"/repos/{full_name}/actions/runs/{run_id}/artifacts")
        return result.get("artifacts", [])

    def download_artifact(self, full_name: str, artifact_id: int, destination: Path) -> Path:
        try:
            response = self.client.get(f"/repos/{full_name}/actions/artifacts/{artifact_id}/zip")
        except httpx.HTTPError as exc:
            raise GitHubIntegrationError(f"GitHub artifact download failed: {type(exc).__name__}") from exc
        if response.status_code >= 400:
            raise GitHubIntegrationError(f"GitHub artifact download failed (HTTP {response.status_code})")
        destination.mkdir(parents=True, exist_ok=True)
        root = destination.resolve()
        try:
            archive_file = zipfile.ZipFile(BytesIO(response.content))
        except zipfile.BadZipFile as exc:
            raise GitHubIntegrationError("GitHub returned an invalid artifact archive") from exc
        with archive_file as archive:
            candidates = []
            for item in archive.infolist():
                target = (root / item.filename).resolve()
                if not target.is_relative_to(root):
                    raise GitHubIntegrationError("Artifact archive contains an unsafe path")
                if not item.is_dir() and Path(item.filename).suffix.lower() in {".apk", ".aab"}:
                    candidates.append(item)
            if len(candidates) != 1:
                raise GitHubIntegrationError("Build artifact archive must contain exactly one APK or AAB")
            item = candidates[0]
            output = root / Path(item.filename).name
            with archive.open(item) as source, output.open("wb") as target:
                target.write(source.read())
        return output


# Kept for compatibility with existing imports and tests.
_starter_project = starters.native.files
_workflow_source = starters.native.workflow
