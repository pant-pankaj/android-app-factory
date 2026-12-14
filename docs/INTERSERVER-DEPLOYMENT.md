# InterServer deployment plan

The Windows Server 2022 machine is runtime infrastructure only. Do not edit application source code directly on the server; source changes belong in GitHub.

## Runtime services

- IIS (or another configured reverse proxy) terminates HTTPS and serves the static files in `frontend/`.
- The reverse proxy forwards `/api/*` to the FastAPI service on loopback.
- FastAPI backend service.
- Database service and durable job state.
- Windows build worker with a pinned JDK, Android SDK and Gradle-compatible toolchain.
- Protected data directory for encrypted keystores, job workspaces and build artifacts.

## Dashboard/API routing

- Publish the contents of `frontend/` as the website root.
- Proxy `/api/*` to the backend listener (default scaffold: `127.0.0.1:8080`).
- Preserve the `Authorization` header when proxying API requests.
- Keep the backend listener private; do not expose port 8080 directly to the internet.
- The dashboard stores the bearer token in tab-scoped session storage. This initial single-admin-token access model is a bootstrap mechanism, not a substitute for multi-user identity, roles, or a full production security review.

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
- [ ] Production-grade authentication and authorization enabled.
- [ ] Database migrations applied and backups tested.
- [ ] JDK, Android SDK and Gradle toolchain pinned and verified.
- [ ] Build worker runs under a restricted account.
- [ ] Keystore encryption key stored separately and protected.
- [ ] Per-app keystore creation and restore tested.
- [ ] APK/AAB signing and signature verification tested.
- [ ] Authenticated artifact downloads tested.
- [ ] Monitoring, log rotation and disk cleanup configured.
