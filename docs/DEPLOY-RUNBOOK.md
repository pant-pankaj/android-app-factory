# Deploy runbook (InterServer)

Production: **https://apps.nexoriahome.in/** on the InterServer Windows Server 2022 machine.

This runbook covers routine updates, logins, backups, rollback and troubleshooting. For first-time setup and the go-live checklist, see [INTERSERVER-DEPLOYMENT.md](INTERSERVER-DEPLOYMENT.md). Never edit source on the server; every change goes through a reviewed PR on GitHub first.

## Server layout

Confirmed on the production server on 2026-12-18:

| What | Where |
| --- | --- |
| Code (plain copy of the repo, **not** a Git checkout) | `C:\Apps\AndroidAppFactory\source` (`backend\`, `frontend\`) |
| Python virtualenv | `C:\Apps\AndroidAppFactory\venv` |
| Settings and secrets (JSON, not `.env`) | `C:\ProgramData\AndroidAppFactory\config\factory.json` |
| Service start script | `C:\ProgramData\AndroidAppFactory\config\start-api-service.ps1` (loads `factory.json` into the process environment, runs uvicorn on `127.0.0.1:8081`) |
| Windows service | `AndroidAppFactoryApi` (NSSM, runs `powershell.exe -File start-api-service.ps1`, auto-start) |
| Database, vault, artifacts, publishing assets | `C:\ProgramData\AndroidAppFactory\data` (`factory.db`, `keystores\`, `artifacts\`, `publishing\`) |
| Logs | `C:\ProgramData\AndroidAppFactory\logs\api-service.log` |
| Backups | `C:\ProgramData\AndroidAppFactory\backups` and `C:\Apps\AndroidAppFactory\source-backup-*` |
| IIS site | `AndroidAppFactory`, serving a copy of `frontend\` from `C:\inetpub\wwwroot\AndroidAppFactory`; its `web.config` proxies `/api/*` to `http://127.0.0.1:8081` |

The older `start-api.ps1` (port 8080, debug logging) was the manual launcher before the service existed; keep it only as a reference.

The same server hosts unrelated sites (`MyApi`, `ShopifyOrders`) and an NSSM service (`ShopifyWhatsApp`). Leave those alone.

`factory.json` contains the vault master key. Keep a copy in a password manager or offline; if it is lost, every app's signing key is unrecoverable.

## 1. Deploy an update

Run in an elevated PowerShell on the server once the change is merged to `main` and CI is green. It downloads `main` with the GitHub token already in `factory.json` (never printed), backs up the current code, copies the new code in, restarts the API and publishes the dashboard:

    $App = "C:\Apps\AndroidAppFactory"
    $Web = "C:\inetpub\wwwroot\AndroidAppFactory"
    $tok = (Get-Content C:\ProgramData\AndroidAppFactory\config\factory.json -Raw | ConvertFrom-Json).GITHUB_TOKEN
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

    New-Item -ItemType Directory C:\Temp -Force | Out-Null
    Remove-Item C:\Temp\factory-main, C:\Temp\factory-main.zip -Recurse -Force -ErrorAction SilentlyContinue
    Invoke-WebRequest "https://api.github.com/repos/pant-pankaj/android-app-factory/zipball/main" `
      -Headers @{ Authorization = "Bearer $tok" } -OutFile C:\Temp\factory-main.zip -UseBasicParsing
    Expand-Archive C:\Temp\factory-main.zip C:\Temp\factory-main -Force
    $New = (Get-ChildItem C:\Temp\factory-main -Directory | Select-Object -First 1).FullName

    Copy-Item "$App\source" "$App\source-backup-$(Get-Date -Format yyyyMMdd-HHmm)" -Recurse
    robocopy "$New\backend"  "$App\source\backend"  /E /XD build *.egg-info /NFL /NDL /NJH /NJS
    robocopy "$New\frontend" "$App\source\frontend" /E /NFL /NDL /NJH /NJS

    Restart-Service AndroidAppFactoryApi; Start-Sleep 8
    Invoke-RestMethod http://127.0.0.1:8081/api/health

    # /E adds and overwrites but never deletes, so IIS's web.config is kept.
    robocopy "$App\source\frontend" $Web /E /NFL /NDL /NJH /NJS

If a release adds a Python dependency to `backend/pyproject.toml`, also run `& "$App\venv\Scripts\python.exe" -m pip install "$App\source\backend"` before the restart.

Database schema changes are applied automatically on API startup (new tables and columns are added). There is no separate migration step. Users may need Ctrl+F5 to load the new dashboard.

## 2. Verify

1. `Invoke-RestMethod https://apps.nexoriahome.in/api/health` returns `status: ok`.
2. Open https://apps.nexoriahome.in/, sign in, and confirm the app list loads.
3. `/api/docs` is **not** reachable (disabled when `APP_ENV=production`).
4. For releases touching builds or signing, queue one APK build for a test app and confirm it completes and downloads.

## 3. Dashboard logins

Accounts live in the factory database. The account command must see the same settings as the service, so load `factory.json` first:

    $cfg = Get-Content C:\ProgramData\AndroidAppFactory\config\factory.json -Raw | ConvertFrom-Json
    foreach ($p in $cfg.PSObject.Properties) { [Environment]::SetEnvironmentVariable($p.Name, [string]$p.Value, "Process") }
    cd C:\Apps\AndroidAppFactory\source\backend
    ..\..\venv\Scripts\python.exe -m app.manage list-users
    ..\..\venv\Scripts\python.exe -m app.manage create-user someone
    ..\..\venv\Scripts\python.exe -m app.manage set-password someone
    ..\..\venv\Scripts\python.exe -m app.manage disable-user someone
    ..\..\venv\Scripts\python.exe -m app.manage enable-user someone

Passwords are asked for twice and must be at least 12 characters. `set-password` and `disable-user` sign that user out everywhere. Sessions last `SESSION_HOURS` (default 12; add it to `factory.json` to change) and five wrong passwords lock a username for 15 minutes. `ADMIN_API_TOKEN` keeps working for scripts and under "Use the server API token instead".

### Client accounts

Create and manage clients from the **Clients** panel in the dashboard (admins only): client name, username and a 12+ character password. Pick the client when creating an app, or reassign an existing app from its details. Clients see only their own apps, builds and the handover export. `app.manage create-user` creates **admin** accounts.

### Separation check

Add your own identifying details to `factory.json` so every export is scanned for them, then restart the service:

    "FACTORY_OWNER_IDENTIFIERS": "you@example.com, yourdomain.com, Your Name, Your Company"

The check runs automatically the first time you export from an app (or with **Run separation check**). It also flags package-ID prefixes, certificate names/organisations, repositories or certificates shared with another client's app.

### Technologies

Native Android, Flutter, .NET MAUI, React Native (Expo) and Ionic / Capacitor apps all use the same `android-build.yml` contract, so builds, downloads and exports work the same way. The non-native workflows read the application ID and label from repository variables `AAF_APPLICATION_ID` / `AAF_APP_LABEL`, which the factory sets when it creates the app.

- A repository that already has a valid `android-build.yml` keeps it; the factory adds its standard one only when there is none.
- Flutter, React Native and Capacitor generate their `android/` folder on the first build. If a developer commits their own `android/` folder, it is built as it is.
- React Native uses the Expo SDK pinned in the starter's package.json; Capacitor needs Node 24 and JDK 21 (the workflow installs both).

## 4. Backups

    $stamp = Get-Date -Format yyyyMMdd-HHmm
    $dest  = "C:\ProgramData\AndroidAppFactory\backups\data-$stamp"
    Stop-Service AndroidAppFactoryApi
    Copy-Item C:\ProgramData\AndroidAppFactory\data $dest -Recurse
    Start-Service AndroidAppFactoryApi

The service is down for a few seconds. Copy the backup folder **off the server** as well (it is on the same disk), and keep `factory.json` (master key) in a separate safe place, never beside the vault backup. Test a restore on another machine before relying on it.

## 5. Roll back

    $App = "C:\Apps\AndroidAppFactory"
    $Bak = (Get-ChildItem $App -Directory -Filter source-backup-* | Sort-Object Name -Descending | Select-Object -First 1).FullName
    Rename-Item "$App\source" "source-failed-$(Get-Date -Format yyyyMMdd-HHmm)"
    Copy-Item $Bak "$App\source" -Recurse
    Restart-Service AndroidAppFactoryApi
    robocopy "$App\source\frontend" C:\inetpub\wwwroot\AndroidAppFactory /E /NFL /NDL /NJH /NJS

Startup migrations only **add** tables and columns, so older code keeps working against a newer database. If a release corrupted data, stop the service and restore `data` from the latest backup.

## 6. Troubleshooting

| Symptom | Check |
| --- | --- |
| Service won't start | `Get-Content C:\ProgramData\AndroidAppFactory\logs\api-service.log -Tail 30`; confirm `factory.json` is valid JSON and NSSM's `AppDirectory` is `C:\Apps\AndroidAppFactory\source\backend`. |
| 502/504 from IIS | Service stopped, or `web.config` not pointing at `127.0.0.1:8081`. |
| "Wrong username or password" | Check the name with `app.manage list-users`; reset with `set-password`. After 5 failures wait 15 minutes. Type the password by hand; browsers may autofill an old one. |
| "Please sign in" after an update | The browser held an old token or the session expired. Sign in again (a private window rules out cached state). |
| Create app fails at signing step | `KEYTOOL_EXECUTABLE` in `factory.json` must be a full path; the service runs as SYSTEM and does not see the Administrator's PATH. |
| Create app fails at repository step | `GITHUB_TOKEN` in `factory.json` expired, revoked, or lacks `repo` scope. |
| Log file shows garbled characters | PowerShell 5.1 writes the "Starting Factory API" line as UTF-16 while uvicorn writes plain text. In `start-api-service.ps1`, change each `Out-File $ApiLog -Append` to `Out-File $ApiLog -Append -Encoding ascii`, then restart the service. |
| Build stays queued/running | Open the GitHub Actions run linked on the job; the dashboard only mirrors its status. |

## 7. Secret rotation

Edit `factory.json`, then `Restart-Service AndroidAppFactoryApi`.

- **Admin token:** change `ADMIN_API_TOKEN`.
- **GitHub token:** create a new classic PAT with `repo` scope, update `GITHUB_TOKEN`, restart, then revoke the old token.
- **Master key:** do not rotate in place. The vault has no re-encryption tool yet, so changing the key makes existing identities unreadable.
