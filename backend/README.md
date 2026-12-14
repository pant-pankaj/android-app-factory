# API service

## Local API development

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
$env:ADMIN_API_TOKEN = "local-development-token"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8080
```

Health check: `GET /api/health`.

All app and job endpoints require `Authorization: Bearer <ADMIN_API_TOKEN>`. If the token is not configured, protected endpoints fail closed with HTTP 503.

## API outline

- `GET /api/health` — unauthenticated liveness.
- `GET /api/apps` — list registered apps.
- `POST /api/apps` — register an app.
- `GET /api/apps/{app_id}` — app details.
- `POST /api/apps/{app_id}/jobs` — save an APK or AAB build request.
- `GET /api/apps/{app_id}/jobs` — list an app's build jobs.
- `GET /api/jobs/{job_id}` — inspect a build job.

## Build execution

Android compilation and signing are intended to run in GitHub Actions hosted runners. The InterServer Windows worker is deprecated and must remain disabled (`BUILD_WORKER_ENABLED=false`). The API currently records build requests only; GitHub repository provisioning, Actions secret provisioning, workflow dispatch, run synchronization, and artifact proxying are still pending.

See [GitHub Actions Android build](../docs/GITHUB-ACTIONS-BUILD.md).
