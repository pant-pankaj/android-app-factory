# InterServer deployment plan

The Windows Server 2022 machine is runtime infrastructure only. Do not edit application source code directly on the server; source changes belong in GitHub.

## Runtime services

- Reverse proxy / HTTPS endpoint (IIS may be used if already configured).
- Frontend web application.
- FastAPI backend service.
- Database service and durable job state.
- Windows build worker with a pinned JDK, Android SDK and Gradle-compatible toolchain.
- Protected data directory for encrypted keystores, job workspaces and build artifacts.

## Deployment principles

- Deploy a reviewed Git commit or release from GitHub.
- Keep machine-specific configuration in environment variables or protected configuration files outside the checkout.
- Run services under dedicated least-privilege Windows service accounts.
- Give the API access only to required data directories; give the build worker access only to its workspaces and required signing interface.
- Bind internal services to loopback/private interfaces; expose only the HTTPS reverse-proxy endpoint.
- Configure log rotation, disk-space monitoring, build timeouts, worker concurrency and cleanup.
- Do not assume IIS, SQL Server Express, JDK, Android SDK, or available RAM/disk capacity until verified on the host.

## Go-live checklist

- [ ] HTTPS and DNS configured.
- [ ] Authentication and authorization enabled.
- [ ] Database migrations applied and backups tested.
- [ ] JDK, Android SDK and Gradle toolchain pinned and verified.
- [ ] Build worker runs under a restricted account.
- [ ] Keystore encryption key stored separately and protected.
- [ ] Per-app keystore creation and restore tested.
- [ ] APK/AAB signing and signature verification tested.
- [ ] Authenticated artifact downloads tested.
- [ ] Monitoring, log rotation and disk cleanup configured.
