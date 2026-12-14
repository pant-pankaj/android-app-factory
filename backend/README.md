# API service

## Local development

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8080
```

Health check: `GET /api/health`.

This is an initial API foundation only. Authentication, persistence, build orchestration, signing and artifact endpoints are not implemented yet.
