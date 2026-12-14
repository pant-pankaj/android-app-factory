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

from app.settings import settings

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

    def install_workflow(self, full_name: str, branch: str) -> None:
        path = ".github/workflows/android-build.yml"
        workflow = _workflow_source()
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

    def generate_android_repository(self, name: str, package_id: str, description: str) -> tuple[str, str]:
        repo = self.create_private_repository(name, description)
        full_name = repo["full_name"]
        branch = repo.get("default_branch") or "main"
        for path, content in _starter_project(package_id).items():
            self.put_file(full_name, branch, path, content, "Create Android starter project")
        return full_name, branch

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


def _starter_project(package_id: str) -> dict[str, str]:
    return {
        "settings.gradle.kts": """pluginManagement {
    repositories { google(); mavenCentral(); gradlePluginPortal() }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories { google(); mavenCentral() }
}
rootProject.name = "AndroidApp"
include(":app")
""",
        "build.gradle.kts": """plugins {
    id("com.android.application") version "8.7.3" apply false
}
""",
        "gradle.properties": """org.gradle.jvmargs=-Xmx2g -Dfile.encoding=UTF-8
android.useAndroidX=true
""",
        "app/build.gradle.kts": f"""plugins {{ id("com.android.application") }}

android {{
    namespace = "{package_id}"
    compileSdk = 35

    defaultConfig {{
        applicationId = "{package_id}"
        minSdk = 23
        targetSdk = 35
        versionCode = 1
        versionName = "1.0"
    }}

    signingConfigs {{
        create("factoryRelease") {{
            val storePath = System.getenv("AAF_SIGNING_STORE_FILE")
            if (!storePath.isNullOrBlank()) {{
                storeFile = file(storePath)
                storePassword = System.getenv("AAF_SIGNING_STORE_PASSWORD")
                keyAlias = System.getenv("AAF_SIGNING_KEY_ALIAS")
                keyPassword = System.getenv("AAF_SIGNING_KEY_PASSWORD")
                storeType = System.getenv("AAF_SIGNING_STORE_TYPE") ?: "JKS"
            }}
        }}
    }}

    buildTypes {{
        getByName("release") {{
            signingConfig = signingConfigs.getByName("factoryRelease")
            isMinifyEnabled = false
        }}
    }}
}}
""",
        "app/src/main/AndroidManifest.xml": """<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <application android:theme="@android:style/Theme.Material.Light.NoActionBar"
        android:label="Android App" android:allowBackup="false" android:supportsRtl="true">
        <activity android:name=".MainActivity" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
""",
        "app/src/main/java/" + package_id.replace(".", "/") + "/MainActivity.java": f"""package {package_id};

import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;
import android.view.Gravity;

public class MainActivity extends Activity {{
    @Override
    protected void onCreate(Bundle savedInstanceState) {{
        super.onCreate(savedInstanceState);
        TextView label = new TextView(this);
        label.setText("Your Android app is ready to customize.");
        label.setTextSize(20);
        label.setGravity(Gravity.CENTER);
        setContentView(label);
    }}
}}
""",
        ".gitignore": """.gradle/
local.properties
.idea/
*.iml
/build/
**/build/
*.jks
*.keystore
""",
    }


def _workflow_source() -> str:
    return """name: Android release build

on:
  workflow_dispatch:
    inputs:
      build_type:
        description: Artifact to build
        required: true
        type: choice
        options: [aab, apk]
        default: aab

permissions:
  contents: read
  actions: read

concurrency:
  group: android-release-${{ github.ref }}
  cancel-in-progress: false

jobs:
  release:
    runs-on: ubuntu-latest
    timeout-minutes: 45
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-java@v4
        with:
          distribution: temurin
          java-version: '17'
      - uses: android-actions/setup-android@v3
        with:
          packages: platform-tools
      - name: Install Android SDK packages
        run: |
          yes | sdkmanager --licenses
          sdkmanager "platforms;android-35" "build-tools;35.0.0"
      - uses: gradle/actions/setup-gradle@v4
        with:
          gradle-version: '8.9'
      - name: Validate signing secrets
        env:
          KEYSTORE_B64: ${{ secrets.AAF_SIGNING_KEYSTORE_BASE64 }}
          STORE_PASSWORD: ${{ secrets.AAF_SIGNING_STORE_PASSWORD }}
          KEY_PASSWORD: ${{ secrets.AAF_SIGNING_KEY_PASSWORD }}
          KEY_ALIAS: ${{ secrets.AAF_SIGNING_KEY_ALIAS }}
        shell: bash
        run: |
          set -euo pipefail
          for name in KEYSTORE_B64 STORE_PASSWORD KEY_PASSWORD KEY_ALIAS; do
            if [[ -z "${!name}" ]]; then echo "::error::Missing secret: $name"; exit 1; fi
          done
      - name: Prepare keystore
        env:
          KEYSTORE_B64: ${{ secrets.AAF_SIGNING_KEYSTORE_BASE64 }}
        shell: bash
        run: |
          set -euo pipefail
          KEYSTORE_PATH="$RUNNER_TEMP/android-upload-key.jks"
          printf '%s' "$KEYSTORE_B64" | base64 --decode > "$KEYSTORE_PATH"
          chmod 600 "$KEYSTORE_PATH"
          echo "AAF_SIGNING_STORE_FILE=$KEYSTORE_PATH" >> "$GITHUB_ENV"
          echo "AAF_SIGNING_STORE_TYPE=JKS" >> "$GITHUB_ENV"
      - name: Build APK
        if: inputs.build_type == 'apk'
        env:
          AAF_SIGNING_STORE_PASSWORD: ${{ secrets.AAF_SIGNING_STORE_PASSWORD }}
          AAF_SIGNING_KEY_ALIAS: ${{ secrets.AAF_SIGNING_KEY_ALIAS }}
          AAF_SIGNING_KEY_PASSWORD: ${{ secrets.AAF_SIGNING_KEY_PASSWORD }}
        run: |
          gradle --no-daemon :app:assembleRelease
      - name: Build AAB
        if: inputs.build_type == 'aab'
        env:
          AAF_SIGNING_STORE_PASSWORD: ${{ secrets.AAF_SIGNING_STORE_PASSWORD }}
          AAF_SIGNING_KEY_ALIAS: ${{ secrets.AAF_SIGNING_KEY_ALIAS }}
          AAF_SIGNING_KEY_PASSWORD: ${{ secrets.AAF_SIGNING_KEY_PASSWORD }}
        run: |
          gradle --no-daemon :app:bundleRelease
      - name: Verify APK
        if: inputs.build_type == 'apk'
        env:
          AAF_SIGNING_STORE_PASSWORD: ${{ secrets.AAF_SIGNING_STORE_PASSWORD }}
          AAF_SIGNING_KEY_ALIAS: ${{ secrets.AAF_SIGNING_KEY_ALIAS }}
        run: |
          set -euo pipefail
          APK="app/build/outputs/apk/release/app-release.apk"
          test -s "$APK"
          APKSIGNER="$(find "$ANDROID_HOME/build-tools" -type f -name apksigner | sort -V | tail -n 1)"
          "$APKSIGNER" verify --verbose --print-certs "$APK" > "$RUNNER_TEMP/apk-cert.txt"
          EXPECTED="$(keytool -exportcert -keystore "$AAF_SIGNING_STORE_FILE" -storepass:env AAF_SIGNING_STORE_PASSWORD -alias "$AAF_SIGNING_KEY_ALIAS" 2>/dev/null | sha256sum | awk '{print $1}')"
          ACTUAL="$(sed -n 's/.*certificate SHA-256 digest: *//p' "$RUNNER_TEMP/apk-cert.txt" | head -n 1 | tr -d ': ' | tr '[:upper:]' '[:lower:]')"
          test -n "$EXPECTED" && test "$EXPECTED" = "$ACTUAL"
      - name: Verify AAB
        if: inputs.build_type == 'aab'
        env:
          AAF_SIGNING_STORE_PASSWORD: ${{ secrets.AAF_SIGNING_STORE_PASSWORD }}
          AAF_SIGNING_KEY_ALIAS: ${{ secrets.AAF_SIGNING_KEY_ALIAS }}
        run: |
          set -euo pipefail
          AAB="app/build/outputs/bundle/release/app-release.aab"
          test -s "$AAB"
          jarsigner -verify -verbose -certs "$AAB"
          EXPECTED="$(keytool -exportcert -keystore "$AAF_SIGNING_STORE_FILE" -storepass:env AAF_SIGNING_STORE_PASSWORD -alias "$AAF_SIGNING_KEY_ALIAS" 2>/dev/null | sha256sum | awk '{print $1}')"
          ACTUAL="$(keytool -printcert -jarfile "$AAB" | awk -F': ' '/SHA256:/{print $2; exit}' | tr -d ':' | tr '[:upper:]' '[:lower:]')"
          test -n "$EXPECTED" && test "$EXPECTED" = "$ACTUAL"
      - uses: actions/upload-artifact@v4
        with:
          name: android-${{ inputs.build_type }}-${{ github.run_number }}
          path: ${{ inputs.build_type == 'apk' && 'app/build/outputs/apk/release/*.apk' || 'app/build/outputs/bundle/release/*.aab' }}
          if-no-files-found: error
          retention-days: 30
      - name: Clean signing material
        if: always()
        run: rm -f "$RUNNER_TEMP/android-upload-key.jks"
"""
