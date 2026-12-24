# GitHub Actions Android builds

## Automated factory flow

The factory creates a private repository for a new app (unless an existing private repository is supplied), writes the app's eight specification files (and a one-screen scaffold if requested), installs the release workflow if the repository has none, and provisions a unique per-app JKS key as encrypted repository Actions secrets.

The workflow runs on GitHub-hosted ubuntu-latest runners. The standard native workflow installs JDK 17 and the Android SDK, uses the repository's Gradle wrapper or Gradle 9.4.1 when there is none, builds the selected APK/AAB, verifies the artifact signature, and uploads it with a 30-day retention period. InterServer does not run Android compilation.

## Required InterServer configuration

- GITHUB_TOKEN: classic GitHub PAT with repo scope, kept only in protected InterServer runtime configuration.
- KEYSTORE_MASTER_KEY_B64: base64-encoded 32-byte AES-GCM vault master key.
- KEYSTORE_VAULT_ROOT: persistent protected location for encrypted per-app JKS bundles.
- KEYTOOL_EXECUTABLE: keytool executable from the installed JDK.
- ARTIFACT_ROOT: protected persistent location for downloaded APK/AAB files.

The GitHub credential stays on InterServer. Repository secrets are encrypted with the repository's Actions public key using libsodium sealed boxes before upload.

## App repository contract

See [REGISTER-EXISTING-REPO.md](REGISTER-EXISTING-REPO.md) for what any repository must contain. The optional native scaffold uses Android Gradle Plugin 9.2.0, SDK 36 and an app application module. Its release signing configuration reads AAF_SIGNING_STORE_FILE, AAF_SIGNING_STORE_PASSWORD, AAF_SIGNING_KEY_ALIAS, AAF_SIGNING_KEY_PASSWORD, and AAF_SIGNING_STORE_TYPE.

The repository receives four encrypted Actions secrets: AAF_SIGNING_KEYSTORE_BASE64, AAF_SIGNING_STORE_PASSWORD, AAF_SIGNING_KEY_PASSWORD, and AAF_SIGNING_KEY_ALIAS.

## Job lifecycle and artifact retrieval

The API dispatches workflow_dispatch with the chosen build type and records the source revision. Job reads poll the matching workflow run, map GitHub states to factory states, fetch the workflow artifact ZIP on success, validate archive paths and extract exactly one APK/AAB into ARTIFACT_ROOT. The dashboard refreshes status automatically and offers an authenticated download.

## Security

Gradle scripts execute arbitrary code and can read credentials exposed to a workflow. Only trusted, reviewed private repositories may run signing workflows. Signing workflows are manually dispatched; do not add signing secrets to pull-request jobs. The server keeps its own encrypted recovery copy of the signing identity. Never commit keystores, passwords, GitHub tokens, or vault master keys.
