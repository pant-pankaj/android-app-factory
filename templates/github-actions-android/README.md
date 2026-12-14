# GitHub Actions Android build template

Copy `.github/workflows/android-build.yml` into the root of a generated Android
repository that has a Gradle wrapper and an `app` application module.

Run it from the repository's **Actions** tab using **Android release build**.
Choose APK or AAB. The workflow runs on a GitHub-hosted Ubuntu runner, signs the
release using repository Actions secrets, verifies the output signature, and
uploads the artifact for 30 days.

## Required repository Actions secrets

| Secret | Value |
|---|---|
| `AAF_SIGNING_KEYSTORE_BASE64` | Base64-encoded per-app JKS keystore |
| `AAF_SIGNING_STORE_PASSWORD` | JKS store password |
| `AAF_SIGNING_KEY_PASSWORD` | Private-key password |
| `AAF_SIGNING_KEY_ALIAS` | Key alias |

The app's `app/build.gradle.kts` must configure its release signing config from
these environment variables: `AAF_SIGNING_STORE_FILE`,
`AAF_SIGNING_STORE_PASSWORD`, `AAF_SIGNING_KEY_ALIAS`,
`AAF_SIGNING_KEY_PASSWORD`, and `AAF_SIGNING_STORE_TYPE`.

Never commit the keystore or credentials. Only trusted, reviewed repositories
may run release workflows: Gradle build scripts execute arbitrary code and can
read secrets exposed to the job. This workflow is manually dispatched; do not
expose signing secrets to pull-request workflows.

The workflow currently assumes JDK 17, an `app` module, and standard Gradle
release output paths. Align the JDK with the Android Gradle Plugin version used
by the generated project when the project template is finalized.
