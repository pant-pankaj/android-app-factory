# GitHub Actions Android builds

## Build execution

Android compilation and release signing run on GitHub-hosted `ubuntu-latest` runners. InterServer is the factory control plane and encrypted signing-key vault; it does not run Gradle or the Android SDK for release builds.

The reusable workflow template is at `templates/github-actions-android/.github/workflows/android-build.yml`. Copy it into each generated app repository at `.github/workflows/android-build.yml`. The current workflow is manually dispatched from the repository Actions tab and accepts `apk` or `aab`.

## Required app project contract

- Gradle wrapper at repository root.
- Android application module named `app`.
- Release signing configuration reads `AAF_SIGNING_STORE_FILE`, `AAF_SIGNING_STORE_PASSWORD`, `AAF_SIGNING_KEY_ALIAS`, `AAF_SIGNING_KEY_PASSWORD`, and `AAF_SIGNING_STORE_TYPE`.
- Standard output paths: `app/build/outputs/apk/release/*.apk` and `app/build/outputs/bundle/release/*.aab`.

## Required repository secrets

The factory must provision these encrypted Actions secrets separately for each private app repository:

- `AAF_SIGNING_KEYSTORE_BASE64`
- `AAF_SIGNING_STORE_PASSWORD`
- `AAF_SIGNING_KEY_PASSWORD`
- `AAF_SIGNING_KEY_ALIAS`

The InterServer vault remains the recovery copy. GitHub receives only encrypted repository secrets. Never print or log secret values.

## Security

The workflow uses `workflow_dispatch`, read-only repository permissions, and a GitHub-hosted ephemeral runner. Do not add signing secrets to pull-request workflows. A Gradle build can execute arbitrary code and read all secrets made available to that job, so only reviewed source code is eligible for release signing.

## Current integration boundary

This commit adds the workflow template and documents the target topology. The factory API does not yet create per-app repositories, upload Actions secrets, dispatch workflows, synchronize run state, or proxy private artifacts. The dashboard's current queue therefore remains a stored request until those backend integrations are implemented. Do not treat a queued record as a running GitHub build.
