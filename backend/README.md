# API service

## Local API development

    py -3.11 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -e ".[dev]"
    $env:ADMIN_API_TOKEN = "local-development-token"
    uvicorn app.main:app --reload --host 127.0.0.1 --port 8080

Health check: GET /api/health.

All app and job endpoints require Authorization: Bearer <token>, where the token is either ADMIN_API_TOKEN or a session token from POST /api/auth/login (username/password). Create accounts with `python -m app.manage create-user <name>` run from this folder. Without a valid token, protected endpoints return 401.

## Build lifecycle

- POST /api/apps — creates a private GitHub repository and starter Android project when source_repository is omitted; an existing private repo can be supplied instead.
- App provisioning creates one JKS upload key, stores its encrypted bundle in the InterServer vault, installs .github/workflows/android-build.yml, and uploads the four signing values as encrypted repository Actions secrets.
- POST /api/apps/{app_id}/jobs — dispatches the APK/AAB GitHub Actions workflow and stores the source revision.
- GET /api/apps/{app_id}/jobs and GET /api/jobs/{job_id} — synchronize workflow state and fetch the completed artifact into the protected server artifact directory.
- GET /api/jobs/{job_id}/artifact — authenticated APK/AAB download.

## Runtime requirements

Configure ADMIN_API_TOKEN, KEYSTORE_MASTER_KEY_B64, GITHUB_TOKEN, and persistent database/vault/artifact paths in the protected InterServer environment. The GitHub token must be able to create private repositories, write contents, manage Actions secrets, and dispatch workflows. Never store it in Git or the browser.

All Android compilation and signing happen on GitHub-hosted Actions runners; InterServer never runs Gradle or the Android SDK. Old BUILD_* worker variables left in an existing .env are ignored. See docs/GITHUB-ACTIONS-BUILD.md.
