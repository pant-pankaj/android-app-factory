# Android App Factory

A self-hosted web platform for creating, building, signing, and downloading Android applications.

## Deployment contract

- **GitHub is the source of truth.** All factory and generated-app source changes are developed and reviewed in GitHub.
- **InterServer Windows Server 2022 is runtime infrastructure only.** It hosts the dashboard/API, database, Android build workers, encrypted signing-key storage, and authenticated artifact downloads.
- **Android builds and signing run on InterServer.** GitHub Actions, Vercel, and Supabase are not part of this architecture.
- Each generated app receives its own Android signing keystore. Keystores and passwords must never be committed to Git.

## Repository layout

- `backend/` — FastAPI API, SQLAlchemy persistence, app registry, and durable build-job records.
- `frontend/` — static browser dashboard for app registration and build-queue requests.
- `docs/` — architecture, deployment, operations and security decisions.
- `templates/` — generated Android project templates (planned).

## Implemented foundation

- FastAPI service, liveness endpoint, and SQLAlchemy database initialization.
- Protected app registry endpoints using a fail-closed bearer token.
- AES-256-GCM encrypted keystore vault with per-app JKS provisioning and protected signing credentials.
- Opt-in Windows build-worker scaffold with exact GitHub repository allowlisting and build timeouts.
- Authenticated APK/AAB artifact download endpoint and dashboard download control.
- Persistent APK/AAB build-job queue records and job status lookup.
- Browser dashboard to connect, register apps, list projects, and enqueue APK/AAB requests.
- Android package-ID and GitHub repository URL validation.

**Not yet implemented or verified:** Android project generation, pinned source revisions, production-grade build isolation, signing-certificate verification, artifact checksum/retention, multi-user accounts/roles, crash recovery, and production deployment. The worker is disabled by default and has not been run on InterServer. A job marked `queued` is only a stored request; it is not a completed build.

## Development workflow

1. Make and review source changes in this GitHub repository.
2. Deploy a reviewed commit or release to the InterServer runtime.
3. Configure secrets and machine-specific paths outside the repository.
4. Serve `frontend/` as the site root and reverse-proxy `/api/*` to the FastAPI service.
5. Run health checks and a test build before accepting production jobs.

See [Architecture](docs/ARCHITECTURE.md), [Security](docs/SECURITY.md), [Windows build worker](docs/BUILD-WORKER.md), [InterServer deployment](docs/INTERSERVER-DEPLOYMENT.md), and [API guide](backend/README.md).
