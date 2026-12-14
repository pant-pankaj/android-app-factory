# GitHub Actions Android builds

## Automated factory flow

The factory creates a private repository for a new app (unless an existing private repository is supplied), writes a minimal Android application project, installs the release workflow, and provisions a unique per-app JKS key as encrypted repository Actions secrets.

The workflow runs on GitHub-hosted ubuntu-latest runners. It installs JDK 17, Android SDK platform/build tools, and Gradle 8.9, builds the selected APK/AAB, verifies the artifact signature, and uploads it with a 30-day retention period. InterServer does not run Android compilation.

## Required InterServer configuration

- GITHUB_TOKEN: GitHub credential with permission to create private repositories for the authenticated user, write repository contents, manage Actions secrets, and dispatch workflows.
- KEYSTORE_MASTER_KEY_B64: base64-encoded 32-byte AES-GCM vault master key.
- KEYSTORE_VAULT_ROOT: persistent protected location for encrypted per-app JKS bundles.
- KEYTOOL_EXECUTABLE: keytool executable from the installed JDK.
- ARTIFACT_ROOT: protected persistent location for downloaded APK/AAB files.

The GitHub credential stays on InterServer. Repository secrets are encrypted with the repository's Actions public key using libsodium sealed boxes before upload.

## App repository contract

The generated starter project uses Android Gradle Plugin 8.7.3, Gradle 8.9, JDK 17, SDK 35, and an app application module. Its release signing configuration reads AAF_SIGNING_STORE_FILE, AAF_SIGNING_STORE_PASSWORD, AAF_SIGNING_KEY_ALIAS, AAF_SIGNING_KEY_PASSWORD, and AAF_SIGNING_STORE_TYPE.

The repository receives four encrypted Actions secrets: AAF_SIGNING_KEYSTORE_BASE64, AAF_SIGNING_STORE_PASSWORD, AAF_SIGNING_KEY_PASSWORD, and AAF_SIGNING_KEY_ALIAS.

## Job lifecycle and artifact retrieval

The API dispatches workflow_dispatch with the chosen build type and records the source revision. Job reads poll the matching workflow run, map GitHub states to factory states, fetch the workflow artifact ZIP on success, validate archive paths and extract exactly one APK/AAB into ARTIFACT_ROOT. The dashboard refreshes status automatically and offers an authenticated download.

## Security

Gradle scripts execute arbitrary code and can read credentials exposed to a workflow. Only trusted, reviewed private repositories may run signing workflows. Signing workflows are manually dispatched; do not add signing secrets to pull-request jobs. The server keeps its own encrypted recovery copy of the signing identity. Never commit keystores, passwords, GitHub tokens, or vault master keys.
