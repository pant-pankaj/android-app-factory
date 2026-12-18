# Deploy runbook (InterServer)

Production: **https://apps.nexoriahome.in/** on the InterServer Windows Server 2022 machine.

This runbook covers routine updates, rollback, backups and health checks. For first-time setup and the go-live checklist, see [INTERSERVER-DEPLOYMENT.md](INTERSERVER-DEPLOYMENT.md). Never edit source on the server; every change goes through a reviewed PR on GitHub first.

## Server layout

Confirmed on the production server on 2026-12-18:

| What | Where |
| --- | --- |
| Install folder | `C:\Apps\AndroidAppFactory` |
| Python virtualenv | `C:\Apps\AndroidAppFactory\venv` |
| API process | `venv\Scripts\python.exe -m uvicorn app.main:app`, started from the folder that contains `app\` (the backend folder). Port 8080 today; 8081 as the `AndroidAppFactoryApi` service after section 0 |
| IIS site | `AndroidAppFactory`, serving a copy of `frontend/` from `C:\inetpub\wwwroot\AndroidAppFactory` |
| Database, vault, artifacts | Paths set by `DATABASE_URL`, `DATA_ROOT`, `KEYSTORE_VAULT_ROOT` and `ARTIFACT_ROOT` in the runtime `.env` beside `app\` |

The scripts below start with variables. If the backend folder is not `C:\Apps\AndroidAppFactory\backend`, change `$Api` once at the top.

To print the data paths (these values are not secrets):

    Select-String -Path "$Api\.env" -Pattern '^(DATA_ROOT|DATABASE_URL|KEYSTORE_VAULT_ROOT|ARTIFACT_ROOT)='

The same server also hosts other sites (`MyApi`, `ShopifyOrders`) and an NSSM service (`ShopifyWhatsApp`). Leave those alone.

## First rollout of this version (order matters)

This release adds logins and moves the API to a service. To keep the live site working throughout:

1. Section 2, steps 1 and 2 only: get the new code and update Python packages. The running process is unaffected.
2. Section 0: start the service on 8081 (it loads the new code) and switch IIS to it.
3. Section 2, step 3: copy the new dashboard into IIS. Until you do, the old token screen keeps working.
4. Section 0b: create your login, then sign in at https://apps.nexoriahome.in/.

## 0. One-time: run the API as a Windows service (no downtime)

As of 2026-12-18 the API runs as a plain `python.exe` process on port 8080, not a service. It will not come back after a reboot or a crash, and it logs at `debug` level. NSSM is already installed on the server.

To switch without interrupting anyone, start the service **next to** the running process on port 8081, move IIS over, then stop the old process. Builds run on GitHub and all app/job state is in the database, so nothing in flight is lost.

1. Register and start the service on port 8081 (elevated PowerShell). The old process keeps serving on 8080:

       $App  = "C:\Apps\AndroidAppFactory"
       $Api  = "$App\backend"
       $Nssm = "C:\Program Files\NSSM\nssm.exe"
       New-Item -ItemType Directory "$App\logs" -Force | Out-Null

       & $Nssm install AndroidAppFactoryApi "$App\venv\Scripts\python.exe" "-m uvicorn app.main:app --host 127.0.0.1 --port 8081 --log-level info"
       & $Nssm set AndroidAppFactoryApi AppDirectory $Api
       & $Nssm set AndroidAppFactoryApi AppStdout "$App\logs\api.log"
       & $Nssm set AndroidAppFactoryApi AppStderr "$App\logs\api.log"
       & $Nssm set AndroidAppFactoryApi AppRotateFiles 1
       & $Nssm set AndroidAppFactoryApi AppRotateBytes 10485760
       & $Nssm set AndroidAppFactoryApi Start SERVICE_AUTO_START
       Start-Service AndroidAppFactoryApi

2. Check it answers: `Invoke-RestMethod http://127.0.0.1:8081/api/health`
3. In IIS Manager, open the **AndroidAppFactory** site, then **URL Rewrite**, and change the rule's `127.0.0.1:8080` to `127.0.0.1:8081`. (Or edit the same value in `C:\inetpub\wwwroot\AndroidAppFactory\web.config`.) IIS applies it immediately without a restart.
4. Open https://apps.nexoriahome.in/ and confirm the dashboard works.
5. Stop the old process on 8080:

       Stop-Process -Id (Get-NetTCPConnection -LocalPort 8080 -State Listen).OwningProcess

From now on the API lives on **port 8081** and every later step uses `Restart-Service AndroidAppFactoryApi`.

## 0b. One-time: create dashboard logins

The dashboard signs in with a username and password. Accounts are created on the server, in the backend folder (so the command uses the same `.env` and database as the API). You are asked for the password twice; it is never shown or stored in plain text:

    cd C:\Apps\AndroidAppFactory\backend
    ..\venv\Scripts\python.exe -m app.manage create-user pankaj

Other account commands (`set-password` and `disable-user` also sign that user out everywhere):

    ..\venv\Scripts\python.exe -m app.manage list-users
    ..\venv\Scripts\python.exe -m app.manage set-password pankaj
    ..\venv\Scripts\python.exe -m app.manage disable-user someone
    ..\venv\Scripts\python.exe -m app.manage enable-user someone

Sessions last `SESSION_HOURS` (default 12) and five wrong passwords lock that username for 15 minutes. `ADMIN_API_TOKEN` keeps working for scripts and as a fallback under "Use the server API token instead".

## 1. Before every deploy

1. Confirm the target commit is merged to `main` and both CI workflows (Backend tests, Frontend checks) are green.
2. Take a backup (section 4). The database is required; the vault is required if any app was created since the last backup.
3. Note the commit currently running, so you can roll back to it (if the install folder is a Git checkout):

       git -C C:\Apps\AndroidAppFactory rev-parse HEAD

## 2. Deploy an update

Run in an elevated PowerShell on the server:

    $App = "C:\Apps\AndroidAppFactory"
    $Api = "$App\backend"
    $Web = "C:\inetpub\wwwroot\AndroidAppFactory"

    # 1. Get the new code (Git checkout). If the folder is not a checkout, download the
    #    main-branch ZIP from GitHub and copy backend\ and frontend\ over instead.
    git -C $App fetch origin main
    git -C $App checkout --detach origin/main      # or a specific reviewed commit SHA

    # 2. Update Python dependencies
    & "$App\venv\Scripts\python.exe" -m pip install -e $Api

    # 3. Copy the dashboard into the IIS folder. /E adds and overwrites but never deletes,
    #    so IIS's own web.config (URL rewrite to the API) is kept.
    robocopy "$App\frontend" $Web /E /NFL /NDL /NJH /NJS

    # 4. Restart the API
    Restart-Service AndroidAppFactoryApi

Hard-refresh the browser (Ctrl+F5) to drop cached `app.js`/`styles.css`.

Database schema changes are applied automatically on API startup (`backend/app/main.py` creates missing tables and adds missing columns). There is no separate migration step.

## 3. Verify

1. Health check, on the server and from outside:

       Invoke-RestMethod http://127.0.0.1:8081/api/health   # 8080 until section 0 is done
       Invoke-RestMethod https://apps.nexoriahome.in/api/health

   Both should return `{"status":"ok","service":"android-app-factory-api"}`.
2. Open https://apps.nexoriahome.in/, connect with the admin token, and confirm the app list loads.
3. Confirm `/api/docs` is **not** reachable (it is disabled when `APP_ENV=production`).
4. For releases touching builds or signing, queue one APK build for a test app and confirm it completes and downloads.

## 4. Backups

Stop the service briefly for a consistent SQLite copy. Set `$Data` and `$Vault` to the `DATA_ROOT` and `KEYSTORE_VAULT_ROOT` values from `.env` (see "Server layout"), and keep backups on a different disk or off the server:

    $Data  = "<DATA_ROOT from .env>"
    $Vault = "<KEYSTORE_VAULT_ROOT from .env>"
    $dest  = "<backup drive>\AndroidAppFactory\$(Get-Date -Format yyyyMMdd-HHmm)"

    Stop-Service AndroidAppFactoryApi
    New-Item -ItemType Directory $dest -Force | Out-Null
    Copy-Item $Data  "$dest\data"      -Recurse
    Copy-Item $Vault "$dest\keystores" -Recurse
    Start-Service AndroidAppFactoryApi

If `DATABASE_URL` points outside `DATA_ROOT`, copy that `.db` file too.

- `data` holds the database and Play Store publishing assets. `keystores` holds the encrypted signing identities. Artifacts can be re-downloaded from GitHub while the run's artifacts are retained, so backing them up is optional.
- **Back up `KEYSTORE_MASTER_KEY_B64` separately** (e.g. a password manager or offline media), never next to the vault backup. Without it the vault cannot be decrypted and apps can no longer be updated on Google Play with the same key.
- Test a restore on a non-production machine before relying on backups.

## 5. Roll back

    $App = "C:\Apps\AndroidAppFactory"
    git -C $App checkout --detach <previous-commit-sha>
    & "$App\venv\Scripts\python.exe" -m pip install -e "$App\backend"
    robocopy "$App\frontend" C:\inetpub\wwwroot\AndroidAppFactory /E /NFL /NDL /NJH /NJS
    Restart-Service AndroidAppFactoryApi

Startup migrations only **add** tables and columns, so older code keeps working against a newer database. If a release corrupted data, stop the service and restore `data` (and `keystores` if needed) from the pre-deploy backup.

## 6. Troubleshooting

| Symptom | Check |
| --- | --- |
| "Wrong username or password" for a known account | Check the name with `python -m app.manage list-users`; reset with `set-password`. After 5 failures wait 15 minutes. |
| "Please sign in again" mid-session | The session expired (`SESSION_HOURS`) or the password was changed. Sign in again. |
| 502/504 from IIS | API service is stopped or IIS points at the wrong port (8081 after section 0): `Get-Service AndroidAppFactoryApi`, then read `C:\Apps\AndroidAppFactory\logs\api.log`. |
| Create app fails at repository step | `GITHUB_TOKEN` expired, revoked, or lacks `repo` scope. |
| Create app fails at signing step | `KEYTOOL_EXECUTABLE` not found or JDK missing: `& keytool -help`. |
| Dashboard shows old behaviour after a deploy | The `robocopy` step was skipped, or the browser cached `app.js`: re-run it and press Ctrl+F5. |
| Build stays queued/running | Open the GitHub Actions run linked on the job; the dashboard only mirrors its status. |

## 7. Secret rotation

- **Admin token:** change `ADMIN_API_TOKEN` in `.env`, restart the service, and reconnect the dashboard.
- **GitHub token:** create a new classic PAT with `repo` scope, update `GITHUB_TOKEN`, restart, then revoke the old token.
- **Master key:** do not rotate in place. The vault has no re-encryption tool yet, so changing the key makes existing identities unreadable.
