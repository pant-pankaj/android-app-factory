# Android App Factory

A self-hosted web platform for creating, building, signing, and downloading Android applications.

## Deployment contract

- **GitHub is the source of truth.** All factory and generated-app source changes are developed and reviewed in GitHub.
- **InterServer Windows Server 2022 is runtime infrastructure only.** It will host the dashboard/API, database, Android build workers, encrypted signing-key storage, and authenticated artifact downloads.
- **Android builds and signing run on InterServer.** GitHub Actions, Vercel, and Supabase are not part of this architecture.
- Each generated app receives its own Android signing keystore. Keystores and passwords must never be committed to Git.

## Repository layout

- `backend/` — FastAPI API, SQLAlchemy persistence, app registry, and durable build-job records.
- `docs/` — architecture, deployment, operations and security decisions.
- `templates/` — generated Android project templates (planned).
- `frontend/` — browser dashboard (planned).

## Implemented foundation

- FastAPI service and liveness endpoint.
- SQLAlchemy database initialization and app-project records.
- Protected app registry endpoints using a fail-closed bearer token.
- Persistent APK/AAB build-job queue records and job status lookup.
- Android package-ID and GitHub repository URL validation.

**Not yet implemented:** dashboard UI, Android project generation, Windows Gradle worker, encrypted per-app keystore provisioning, release signing, artifact storage/download, user accounts/roles, and production deployment. A job marked `queued` is only a stored request; it is not a completed build.

## Development workflow

1. Make and review source changes in this GitHub repository.
2. Deploy a reviewed commit or release to the InterServer runtime.
3. Configure secrets and machine-specific paths outside the repository.
4. Run health checks and a test build before accepting production jobs.

See [Architecture](docs/ARCHITECTURE.md), [Security](docs/SECURITY.md), [InterServer deployment](docs/INTERSERVER-DEPLOYMENT.md), and [API guide](backend/README.md).
