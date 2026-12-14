# API service

## Local development

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
$env:ADMIN_API_TOKEN = "local-development-token"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8080
```

Health check: `GET /api/health`.

All app and job endpoints require `Authorization: Bearer <ADMIN_API_TOKEN>`. If the token is not configured, protected endpoints fail closed with HTTP 503. Set `DATABASE_URL` to a persistent database location on the runtime host.

## API outline

- `GET /api/health` — unauthenticated liveness.
- `GET /api/apps` — list registered apps.
- `POST /api/apps` — register an app.
- `GET /api/apps/{app_id}` — app details.
- `POST /api/apps/{app_id}/jobs` — enqueue an APK or AAB build request.
- `GET /api/apps/{app_id}/jobs` — list an app's build jobs.
- `GET /api/jobs/{job_id}` — inspect a build job.

Example app request:

```json
{
  "name": "Example App",
  "package_id": "com.example.myapp",
  "description": "First test application",
  "source_repository": "https://github.com/example/myapp"
}
```

A build request is currently persisted as `queued`. The Android project generator, isolated Windows Gradle worker, encrypted keystore service, signing, and authenticated artifact delivery are subsequent implementation milestones; a queued job is not yet a completed build.
