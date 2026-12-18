# Deploy runbook (InterServer)

Production: **https://apps.nexoriahome.in/** on the InterServer Windows Server 2022 machine.

This runbook covers routine updates, rollback, backups and health checks. For first-time setup and the go-live checklist, see [INTERSERVER-DEPLOYMENT.md](INTERSERVER-DEPLOYMENT.md). Never edit source on the server; every change goes through a reviewed PR on GitHub first.

## Assumed layout

Adjust these to match the server and keep them consistent with the protected `.env`:

| What | Example path |
| --- | --- |
| Git checkout (read-only deploy copy) | `D:\AndroidAppFactory\app` |
| Python virtualenv | `D:\AndroidAppFactory\app\backend\.venv` |
| Runtime `.env` (outside Git) | `D:\AndroidAppFactory\app\backend\.env` (listed in `.gitignore`) |
| Database (SQLite) | `D:\AndroidAppFactory\data\factory.db` |
| Data root (publishing assets etc.) | `D:\AndroidAppFactory\data` |
| Encrypted signing vault | `D:\AndroidAppFactory\keystores` |
| Downloaded APK/AAB artifacts | `D:\AndroidAppFactory\artifacts` |
| API Windows service | `AndroidAppFactoryApi` (uvicorn on `127.0.0.1:8080`) |
| IIS site root | `D:\AndroidAppFactory\app\frontend` |

## 1. Before every deploy

1. Confirm the target commit is merged to `main` and both CI workflows (Backend tests, Frontend checks) are green.
2. Note the commit currently running, so you can roll back to it:

       cd D:\AndroidAppFactory\app
       git rev-parse HEAD

3. Take a backup (section 4). The database is required; the vault is required if any app was created since the last backup.

## 2. Deploy an update

Run in an elevated PowerShell on the server:

    cd D:\AndroidAppFactory\app
    git fetch origin main
    git checkout --detach origin/main      # or a specific reviewed commit SHA
    .\backend\.venv\Scripts\python.exe -m pip install -e .\backend
    Restart-Service AndroidAppFactoryApi

The dashboard (`frontend/`) is static and served by IIS directly from the checkout, so it updates with the `git checkout`. Hard-refresh the browser (Ctrl+F5) to drop cached `app.js`/`styles.css`.

Database schema changes are applied automatically on API startup (`backend/app/main.py` creates missing tables and adds missing columns). There is no separate migration step.

## 3. Verify

1. Health check, on the server and from outside:

       Invoke-RestMethod http://127.0.0.1:8080/api/health
       Invoke-RestMethod https://apps.nexoriahome.in/api/health

   Both should return `{"status":"ok","service":"android-app-factory-api"}`.
2. Open https://apps.nexoriahome.in/, connect with the admin token, and confirm the app list loads.
3. Confirm `/api/docs` is **not** reachable (it is disabled when `APP_ENV=production`).
4. For releases touching builds or signing, queue one APK build for a test app and confirm it completes and downloads.

## 4. Backups

Stop the service briefly for a consistent SQLite copy, or use the SQLite backup API:

    Stop-Service AndroidAppFactoryApi
    $stamp = Get-Date -Format yyyyMMdd-HHmm
    $dest  = "E:\Backups\AndroidAppFactory\$stamp"
    New-Item -ItemType Directory $dest | Out-Null
    Copy-Item D:\AndroidAppFactory\data       "$dest\data"       -Recurse
    Copy-Item D:\AndroidAppFactory\keystores  "$dest\keystores"  -Recurse
    Start-Service AndroidAppFactoryApi

- `data` holds the database and Play Store publishing assets. `keystores` holds the encrypted signing identities. Artifacts can be re-downloaded from GitHub while the run's artifacts are retained, so backing them up is optional.
- **Back up `KEYSTORE_MASTER_KEY_B64` separately** (e.g. a password manager or offline media), never next to the vault backup. Without it the vault cannot be decrypted and apps can no longer be updated on Google Play with the same key.
- Test a restore on a non-production machine before relying on backups.

## 5. Roll back

    cd D:\AndroidAppFactory\app
    git checkout --detach <previous-commit-sha>
    .\backend\.venv\Scripts\python.exe -m pip install -e .\backend
    Restart-Service AndroidAppFactoryApi

Startup migrations only **add** tables and columns, so older code keeps working against a newer database. If a release corrupted data, stop the service and restore `data` (and `keystores` if needed) from the pre-deploy backup.

## 6. Troubleshooting

| Symptom | Check |
| --- | --- |
| Dashboard loads but every call fails with 503 | `ADMIN_API_TOKEN` is missing from `.env`; protected endpoints fail closed. |
| 502/504 from IIS | API service is stopped or not on `127.0.0.1:8080`: `Get-Service AndroidAppFactoryApi`, then check its logs. |
| Create app fails at repository step | `GITHUB_TOKEN` expired, revoked, or lacks `repo` scope. |
| Create app fails at signing step | `KEYTOOL_EXECUTABLE` not found or JDK missing: `& keytool -help`. |
| Build stays queued/running | Open the GitHub Actions run linked on the job; the dashboard only mirrors its status. |

## 7. Secret rotation

- **Admin token:** change `ADMIN_API_TOKEN` in `.env`, restart the service, and reconnect the dashboard.
- **GitHub token:** create a new classic PAT with `repo` scope, update `GITHUB_TOKEN`, restart, then revoke the old token.
- **Master key:** do not rotate in place. The vault has no re-encryption tool yet, so changing the key makes existing identities unreadable.
