# Architecture

## Runtime topology

The InterServer Windows Server 2022 host is the factory's production control plane:

1. Browser users access the dashboard over HTTPS.
2. The dashboard calls the FastAPI backend.
3. The backend authenticates users, manages the app registry, persists build jobs, and orchestrates GitHub operations.
4. Each generated Android app has a private GitHub repository containing its source and release workflow.
5. GitHub Actions hosted runners check out a pinned source revision, run Gradle/Android SDK, sign the APK/AAB using that app's Actions secrets, verify the signature, and upload the artifact.
6. The factory backend synchronizes workflow status and provides authenticated artifact access.
7. InterServer retains encrypted backup signing material in its protected vault for continuity and recovery.

InterServer does not compile Android projects. It is runtime infrastructure and the orchestration/signing-key custody layer only. All source development happens in GitHub. Google Play upload remains manual.

## Trust boundaries

- The public web tier must not expose keystore files, signing passwords, build workspaces, or raw server paths.
- GitHub tokens and vault master keys exist only in protected runtime configuration, never in source.
- Each app has a distinct signing identity; secrets are scoped to that app's private repository.
- Signing material is encrypted at rest in the InterServer vault and encrypted in transit to GitHub's Actions secret API.
- Workflows use least-privilege permissions and manual release dispatch. Do not expose signing secrets to pull-request workflows.
- Gradle scripts execute arbitrary code and can read secrets available to the workflow. Only trusted, reviewed source repositories may run release builds.
- Build artifacts are retained by GitHub Actions and exposed to users only through an authenticated factory path or an authenticated GitHub session.

## Implementation sequence

1. API configuration, health endpoint, persistence, and authentication.
2. App registry, per-app specifications and optional scaffold.
3. Per-app signing identity creation and encrypted vault custody.
4. Private GitHub repository provisioning and Actions secret provisioning.
5. GitHub Actions workflow template for APK/AAB compilation, signing, verification, and artifact upload.
6. Workflow dispatch, pinned source revisions, status synchronization, and authenticated artifact retrieval.
7. InterServer deployment, integration tests, recovery tests, and operational hardening.

## Explicit exclusions

No Vercel, Supabase, Android compilation on InterServer, separate local signing PC, or automated Play Console publishing.
