# Architecture

## Runtime topology

The InterServer Windows Server 2022 host is the sole production runtime:

1. Browser users access the web dashboard over HTTPS.
2. The dashboard calls the FastAPI backend.
3. The backend authenticates users, validates app/project requests, records jobs, and queues build work.
4. A controlled build worker generates or checks out an Android project, invokes Gradle and the Android SDK, and reports job progress.
5. The signing service obtains that app's signing material from protected server-side storage and signs the release artifact.
6. The artifact service makes the APK/AAB available only to an authenticated, authorized user.

GitHub stores source code and reviewed changes. It is not the Android build executor.

## Trust boundaries

- The public web tier must not expose keystore files, signing passwords, build workspaces, or raw server paths.
- Build jobs run with restricted filesystem permissions and validated arguments; never interpolate user input into shell commands.
- Each app has a distinct signing identity.
- Signing material is encrypted at rest with a key-encryption key held separately from the encrypted keystore data.
- Build outputs are isolated by job and app.
- Database records store secret references, never plaintext keystore passwords.

## Initial implementation sequence

1. API configuration, health endpoint, structured errors and persistence layer.
2. Authentication, authorization and audit trail.
3. App/project registry and generated-project template.
4. Durable job queue and isolated Windows build worker.
5. Per-app keystore provisioning, encrypted storage, backup and signing.
6. Authenticated artifact download and dashboard.
7. Integration tests, recovery tests and deployment hardening.

## Explicit exclusions

No Vercel, Supabase, GitHub Actions Android build pipeline, separate local signing PC, or automated Play Console publishing.
