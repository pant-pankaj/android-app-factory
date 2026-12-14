# Android App Factory

A self-hosted web platform for creating, building, signing, and downloading Android applications.

## Deployment contract

- **GitHub is the source of truth.** All factory and generated-app source changes are developed and reviewed in GitHub.
- **InterServer Windows Server 2022 is runtime infrastructure only.** It hosts the dashboard/API, database, app registry, orchestration, and encrypted signing-key vault. Do not develop or edit source code on the server.
- **GitHub Actions hosted runners compile and sign Android APK/AAB releases.** Android SDK, Gradle, signature verification, and build artifact creation run in GitHub Actions—not on InterServer.
- **InterServer retains each app's signing identity** in its encrypted vault and provisions the corresponding credentials as encrypted repository Actions secrets. The keystore and passwords are never committed to Git.
- Google Play publishing is a manual step: download the AAB and upload it to Play Console.

## Repository layout

- `backend/` — FastAPI API, SQLAlchemy persistence, app registry, and build-job records.
- `frontend/` — static browser dashboard.
- `docs/` — architecture, deployment, operations and security decisions.
- `templates/github-actions-android/` — reusable GitHub Actions release workflow template.

## Implemented foundation

- FastAPI service, liveness endpoint, SQLAlchemy persistence, and protected app registry.
- AES-256-GCM encrypted per-app JKS signing-key vault and signing helpers.
- Legacy Windows build-worker scaffold retained for reference but disabled; it is not the Android build executor.
- GitHub Actions workflow template for manually dispatched APK/AAB builds, signing, signature verification, and 30-day artifact upload.
- Authenticated app/job APIs and dashboard build-request queue.

**Integration still pending:** generated Android project template, automated per-app private repository provisioning, automated GitHub Actions secret provisioning, API workflow dispatch/status synchronization, and authenticated artifact retrieval from GitHub. Until those integrations are implemented, the dashboard can record a build request but cannot start a GitHub build by itself. The workflow template can be copied into a generated app repository and run manually from its Actions tab.

## Development workflow

1. Make and review all source changes in this GitHub repository.
2. Deploy a reviewed commit to the InterServer runtime; do not develop on the server.
3. Configure the API token, database, vault master key, and GitHub integration credentials outside Git.
4. Use GitHub Actions hosted runners for Android compilation and release signing.
5. Download the verified AAB and upload it to Google Play Console manually.

See [Architecture](docs/ARCHITECTURE.md), [Security](docs/SECURITY.md), [GitHub Actions Android build](docs/GITHUB-ACTIONS-BUILD.md), [InterServer deployment](docs/INTERSERVER-DEPLOYMENT.md), and [API guide](backend/README.md).
