# Android App Factory

A self-hosted web platform for generating, building, signing, and downloading Android applications.

## Deployment contract

- **GitHub is the source of truth.** All factory and generated-app source changes are developed and reviewed in GitHub.
- **InterServer Windows Server 2022 is runtime infrastructure only.** It hosts the dashboard/API, database, orchestration, and encrypted signing-key vault. Do not develop or edit source code on the server.
- **GitHub Actions hosted runners compile and sign Android APK/AAB releases.** Android SDK, Gradle, signature verification, and artifact creation run in GitHub Actions—not on InterServer.
- **InterServer creates and retains each app's unique signing identity** in its AES-256-GCM encrypted vault and provisions credentials as encrypted repository Actions secrets.
- Google Play publishing remains manual: download the AAB and upload it to Play Console.

## Implemented

- FastAPI API, dashboard with username/password logins (accounts created on the server with `python -m app.manage`), persistent app registry and build jobs.
- **Specification-first apps.** Every new repository starts from that app's own eight specification files (`APP_SPEC.md`, `DESIGN_SYSTEM.md`, `ARCHITECTURE.md`, `TECH_STACK.md`, `DATA_AND_API.md`, `SECURITY_PRIVACY.md`, `TEST_PLAN.md`, `RELEASE.md`), written one of two ways:
  - **From an approved specification (recommended):** the Factory turns the client's brief into the app's specification, choosing the technology, architecture, navigation, design tokens, dependencies and permissions from the brief with a recorded reason for each. The eight files link to each other and are checked for agreement, close matches with earlier apps need a stated reason, and an admin approves before anything is generated. The repository then gets a project built from the specification that produces a signed APK/AAB straight away (switch it off for specification files only). See [docs/SPEC-FIRST-GENERATION.md](docs/SPEC-FIRST-GENERATION.md).
  - **From a hand-written product brief:** the admin's answers are written into the eight files as given, with a release workflow for the chosen technology: **Native Android (Kotlin/Java)**, **Flutter**, **.NET MAUI**, **React Native (Expo)** or **Ionic / Capacitor**. A one-screen scaffold in the brand colours is available on request.
- Register an app that already has its own private repository. It is checked first and keeps its own code and release workflow (see [docs/REGISTER-EXISTING-REPO.md](docs/REGISTER-EXISTING-REPO.md)).
- Client accounts: administrators create client logins in the dashboard and assign each app to a client. Clients sign in and see only their own apps, builds and handover export; creating apps, builds, listing edits and account management stay admin-only.
- Separation check before export: flags another client's matching package prefix, certificate name/organisation, repository or certificate, and scans the app's source for your own details (set `FACTORY_OWNER_IDENTIFIERS`). It also reports missing specifications and any specification text, source files or complete dependency set shared with another registered app.
- Per-app JKS signing identity creation with required owner/company/department/city/state/country certificate subject fields, RSA-3072 keys, X.509 certificate fingerprints, unique aliases and encrypted server-side custody. The immutable System ID is the app UUID; existing identities are never silently regenerated.
- GitHub Actions workflow installation and encrypted repository-secret provisioning.
- APK/AAB workflow dispatch, run-state synchronization, GitHub artifact retrieval and authenticated dashboard downloads.
- Per-app Google Play listing metadata and publishing-image workspace (icon, feature graphic, phone/tablet screenshots); assets are stored in the InterServer runtime data directory and included in the app-specific handover ZIP.
- Startup migration for GitHub workflow metadata in existing SQLite databases.

## Required InterServer runtime configuration

Set these in the protected runtime .env file on InterServer (never commit real values):

- ADMIN_API_TOKEN — factory dashboard/API bearer token.
- KEYSTORE_MASTER_KEY_B64 — base64-encoded 32-byte AES key. Back it up separately and securely.
- GITHUB_TOKEN — GitHub token used to create private repositories, write repository files, configure Actions secrets, and dispatch workflows.
- KEYSTORE_VAULT_ROOT, DATABASE_URL, and ARTIFACT_ROOT — persistent directories/database.
- KEYTOOL_EXECUTABLE — keytool from an installed JDK.

The GitHub token must have permission to create private repositories for the authenticated user, write repository contents, manage Actions secrets, and dispatch workflows. Use a classic GitHub PAT with the repo scope for private-repository creation, contents, Actions secrets, and workflow dispatch; use a dedicated account and rotate the token periodically. Never place the token in the GitHub repository or browser.

## Build lifecycle

1. Connect to the dashboard with the factory API token.
2. Create an app: draft and approve the client's specification (step 1 of the dashboard) and create the app from it, fill in a hand-written product brief, or register an existing private repository. An app without a generated project can be built once its code is on the default branch.
3. The server assigns a unique System ID, creates a new per-app JKS signing key and X.509 certificate from the submitted certificate subject, records the certificate fingerprint and serial number, encrypts the identity in its vault, installs the release workflow if the repository has none, and provisions encrypted repository Actions secrets. Certificate subject details are immutable after creation; existing app keys are never regenerated.
4. Queue APK or AAB. The API dispatches GitHub Actions; the dashboard refreshes the run status.
5. On success, the API retrieves the artifact from GitHub and exposes it through the authenticated download endpoint.
6. Upload the downloaded AAB to Google Play Console manually.

Only trusted source repositories should receive signing secrets: Gradle build scripts can execute arbitrary code and read secrets available to the workflow. Release builds are manually dispatched; do not expose signing credentials to pull-request workflows.

Production: https://apps.nexoriahome.in/ (see docs/DEPLOY-RUNBOOK.md for updates, backups and rollback).

See docs/SPEC-FIRST-GENERATION.md, docs/ARCHITECTURE.md, docs/SECURITY.md, docs/GITHUB-ACTIONS-BUILD.md, docs/INTERSERVER-DEPLOYMENT.md, docs/DEPLOY-RUNBOOK.md, and backend/README.md.
