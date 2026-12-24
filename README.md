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
- **Specification-first apps.** Every new app starts from its client's brief. The Factory turns the brief into that app's own eight linked specification files (`APP_SPEC.md`, `DESIGN_SYSTEM.md`, `ARCHITECTURE.md`, `TECH_STACK.md`, `DATA_AND_API.md`, `SECURITY_PRIVACY.md`, `TEST_PLAN.md`, `RELEASE.md`), checks that they agree with each other, flags close matches with earlier apps, and generates the repository only after an admin approves the specification. Technology, navigation, theme, dependencies and permissions all come from the specification. See docs/SPEC-FIRST-GENERATION.md.
- Create-app flow provisions a private GitHub repository from the approved specification when no source repository is supplied. Choose the technology per app: **Native Android (Kotlin/Java)**, **Flutter**, **.NET MAUI**, **React Native (Expo)** or **Ionic / Capacitor**. Each gets its own starter project and a matching GitHub Actions release workflow that builds and signs APK/AAB with that app's own key.
- Client accounts: administrators create client logins in the dashboard and assign each app to a client. Clients sign in and see only their own apps, builds and handover export; creating apps, builds, listing edits and account management stay admin-only.
- Separation check before export: flags another client's matching package prefix, certificate name/organisation, repository or certificate, and scans the app's source for your own details (set `FACTORY_OWNER_IDENTIFIERS`).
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
2. Draft the client's specification from their brief, read the eight files, answer any close matches, and approve it. Then create the app. Leave the repository field blank to create a private GitHub repo with the spec files and a project built from them, or provide an existing private Android project repository (the spec files are added to `spec/` if missing).
3. The server assigns a unique System ID, creates a new per-app JKS signing key and X.509 certificate from the submitted certificate subject, records the certificate fingerprint and serial number, encrypts the identity in its vault, installs the release workflow, and provisions encrypted repository Actions secrets. Certificate subject details are immutable after creation; existing app keys are never regenerated.
4. Queue APK or AAB. The API dispatches GitHub Actions; the dashboard refreshes the run status.
5. On success, the API retrieves the artifact from GitHub and exposes it through the authenticated download endpoint.
6. Upload the downloaded AAB to Google Play Console manually.

Only trusted source repositories should receive signing secrets: Gradle build scripts can execute arbitrary code and read secrets available to the workflow. Release builds are manually dispatched; do not expose signing credentials to pull-request workflows.

Production: https://apps.nexoriahome.in/ (see docs/DEPLOY-RUNBOOK.md for updates, backups and rollback).

See docs/SPEC-FIRST-GENERATION.md, docs/ARCHITECTURE.md, docs/SECURITY.md, docs/GITHUB-ACTIONS-BUILD.md, docs/INTERSERVER-DEPLOYMENT.md, docs/DEPLOY-RUNBOOK.md, and backend/README.md.
