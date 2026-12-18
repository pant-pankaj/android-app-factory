# InterServer deployment

InterServer Windows Server 2022 is runtime/control-plane infrastructure only. Do not develop or edit source code on this server; all source changes are made in GitHub.

## Runtime services

- IIS (or another reverse proxy) terminates HTTPS and serves the static files in frontend/.
- The reverse proxy forwards /api/* to FastAPI on loopback.
- FastAPI API service and persistent database.
- Protected directories for encrypted signing vault data and downloaded APK/AAB artifacts.
- A JDK installation providing keytool for per-app signing-key generation.

Android SDK and Gradle compilation do not run on InterServer. GitHub Actions hosted runners perform Android builds, release signing, certificate verification, and artifact upload.

## Required protected runtime configuration

Configure these values outside the repository:

- ADMIN_API_TOKEN — dashboard/API bearer token.
- KEYSTORE_MASTER_KEY_B64 — base64-encoded 32-byte AES-GCM master key.
- GITHUB_TOKEN — GitHub credential able to create private repositories for the authenticated user, write repository contents, manage Actions secrets, and dispatch workflows.
- DATABASE_URL — persistent database location.
- KEYSTORE_VAULT_ROOT — persistent encrypted signing-key directory.
- ARTIFACT_ROOT — persistent downloaded-artifact directory.
- KEYTOOL_EXECUTABLE — keytool executable from the installed JDK (or its full path).

Never copy the GitHub token or vault master key into GitHub source, generated app repositories, browser storage, or logs. Back up the encrypted vault and master key separately.

## Dashboard/API routing

- Publish frontend/ as the website root.
- Proxy /api/* to 127.0.0.1:8080.
- Preserve the Authorization header.
- Keep the backend listener private; do not expose port 8080 directly to the internet.
- The dashboard signs in with username/password accounts created on the server (`python -m app.manage create-user`); ADMIN_API_TOKEN remains for scripts. All accounts are administrators today; client roles and per-app ownership are future work.

## Deployment principles

- Deploy a reviewed Git commit or release from GitHub.
- Keep machine-specific configuration outside the checkout.
- Run FastAPI under a dedicated least-privilege Windows service account.
- Give the API access only to required database, vault and artifact directories.
- Configure log rotation, disk-space monitoring, API process recovery, artifact retention and cleanup.

## Go-live checklist

Production is live at **https://apps.nexoriahome.in/** (confirmed by the owner on 2026-12-18). Items below are ticked only once confirmed; the rest still need a check on the server. Routine updates, backups and rollback are in [DEPLOY-RUNBOOK.md](DEPLOY-RUNBOOK.md).

- [x] HTTPS and DNS configured (apps.nexoriahome.in).
- [ ] ADMIN_API_TOKEN and GITHUB_TOKEN configured outside Git.
- [ ] KEYSTORE_MASTER_KEY_B64 generated and backed up separately.
- [ ] JDK/keytool installed and tested.
- [ ] Database, vault and artifact directories persistent with restrictive NTFS ACLs.
- [ ] GitHub token permissions verified using a non-production test repository.
- [ ] Create-app flow creates a private repo and provisions encrypted signing secrets.
- [ ] GitHub Actions APK and AAB builds run successfully.
- [ ] Certificate fingerprint matches the per-app upload key.
- [ ] Authenticated artifact downloads tested.
- [ ] Backup restoration, logging, monitoring and disk cleanup configured.
