# Android App Factory

A self-hosted web platform for creating, building, signing, and downloading Android applications.

## Deployment contract

- **GitHub is the source of truth.** Application and factory source changes are made in GitHub.
- **InterServer Windows Server 2022 is runtime infrastructure only.** It hosts the dashboard/API, job orchestration, Android build workers, encrypted signing-key storage, and artifact downloads.
- **Android builds and signing run on InterServer.** GitHub Actions, Vercel, and Supabase are not part of this architecture.
- Each generated app receives its own Android signing keystore. Keystores and passwords must never be committed to Git.

## Repository layout

- `backend/` — FastAPI service, persistence, job orchestration, signing and artifact APIs.
- `frontend/` — browser dashboard.
- `docs/` — architecture, deployment, operations and security decisions.
- `templates/` — generated Android project templates (added in the implementation phase).

## Current status

**Foundation scaffold.** The deployment architecture and security boundaries are documented. Production authentication, database migrations, Android project generation, Gradle execution, keystore encryption, and artifact delivery must be implemented and tested before production use.

## Development workflow

1. Make and review source changes in this GitHub repository.
2. Deploy a tagged/reviewed version to the InterServer runtime.
3. Configure secrets and machine-specific paths outside the repository.
4. Run health checks and a test build before accepting production jobs.

See [Architecture](docs/ARCHITECTURE.md), [Security](docs/SECURITY.md), and [InterServer deployment](docs/INTERSERVER-DEPLOYMENT.md).
