# API and worker services

## Local API development

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
$env:ADMIN_API_TOKEN = "local-development-token"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8080
```

Health check: `GET /api/health`.

All app and job endpoints require `Authorization: Bearer <ADMIN_API_TOKEN>`. If the token is not configured, protected endpoints fail closed with HTTP 503. Set `DATABASE_URL` to a persistent database location shared by the API and worker.

## API outline

- `GET /api/health` — unauthenticated liveness.
- `GET /api/apps` — list registered apps.
- `POST /api/apps` — register an app.
- `GET /api/apps/{app_id}` — app details.
- `POST /api/apps/{app_id}/jobs` — enqueue an APK or AAB build request.
- `GET /api/apps/{app_id}/jobs` — list an app's build jobs.
- `GET /api/jobs/{job_id}` — inspect a build job.

## Worker

The Windows build worker is opt-in and disabled by default. It only executes exact repositories listed in `BUILD_ALLOWED_REPOSITORIES`; this is not a sandbox. Gradle scripts can execute arbitrary code and access signing credentials, so only reviewed source repositories may be run, under a restricted isolated Windows account with outbound network controls.

See [Windows build worker requirements](../docs/BUILD-WORKER.md) before enabling it.
