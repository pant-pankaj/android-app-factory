# Windows Android build worker

## Status

The repository now contains an opt-in worker scaffold at `backend/app/worker.py` and a signing helper at `backend/app/signing.py`. It is not deployed, has not been run on InterServer, and is not production-certified. The worker is disabled by default.

## Safety gates

Before enabling it:

1. Review and pin the exact source repository revision that will be built. The current scaffold clones the default branch head; immutable commit pinning is a required next hardening step.
2. Add only the exact `owner/repository` to `BUILD_ALLOWED_REPOSITORIES`. Wildcards are not supported.
3. Run the worker as a dedicated Windows service account with read/write access only to its work, artifact and keystore directories.
4. Use a separate restricted build host or Windows Sandbox/Hyper-V isolation. Gradle build scripts execute arbitrary code and can read process environment variables, including signing credentials.
5. Restrict outbound network access from the build process. Do not run repositories that have not been reviewed and approved.
6. Configure NTFS ACLs on the data directories and protect the master key separately.
7. Verify JDK, keytool, Android SDK, Git and Gradle wrapper versions on the host.
8. Test a non-production app end-to-end before accepting real release jobs.

An allowlist is an administrative guardrail, not a sandbox. A repository allowed to run Gradle must be treated as trusted code.

## Worker configuration

Set these values in protected runtime configuration (not in Git):

- `BUILD_WORKER_ENABLED=true` only after the safety gates above are satisfied.
- `BUILD_ALLOWED_REPOSITORIES=owner/repository` with exact repository names.
- `BUILD_WORK_ROOT`, `ARTIFACT_ROOT`, and `KEYSTORE_VAULT_ROOT` to directories with restricted NTFS ACLs.
- `KEYSTORE_MASTER_KEY_B64` to a separately backed-up 32-byte AES key encoded as base64.
- `ANDROID_SDK_ROOT` to the installed Android SDK directory.
- `DATABASE_URL` to the same persistent database used by the API.

Install and launch from the deployed backend checkout:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install .
android-factory-worker
```

The source checkout is deployed from GitHub. Do not edit source files on InterServer.

## Android Gradle project contract

The source repository must include a Gradle wrapper and an Android application module named `app`. Its release signing configuration must read these environment variables:

- `AAF_SIGNING_STORE_FILE`
- `AAF_SIGNING_STORE_PASSWORD`
- `AAF_SIGNING_KEY_ALIAS`
- `AAF_SIGNING_KEY_PASSWORD`
- `AAF_SIGNING_STORE_TYPE`

The worker requests `assembleRelease` for APK and `bundleRelease` for AAB, and expects the standard Gradle outputs:

- `app/build/outputs/apk/release/app-release.apk`
- `app/build/outputs/bundle/release/app-release.aab`

The worker creates one unique JKS identity per app, encrypts the keystore and its credentials together in the AES-GCM vault, and materializes a temporary copy only inside the job workspace. The temporary copy is removed after the job. The encrypted vault entry is retained for future updates to the same app. Before accepting an artifact, it verifies the APK/AAB signature and compares the artifact certificate SHA-256 fingerprint with the app's stored upload key. Before accepting an artifact, it verifies the APK/AAB signature and compares the artifact certificate SHA-256 fingerprint with the app's stored upload key.

## Current limitations

- No generated Android project template is wired in yet.
- The worker clones the repository default branch rather than a pinned commit.
- Artifact files are copied to a server directory and exposed through an authenticated API download endpoint; retention and checksum records are still pending.
- The API still uses a single administrator bearer token; per-user authorization is not implemented.
- The worker is single-process/single-job and does not yet recover jobs left in `building` after a crash.
- Artifact checksum records, retention policy and backup/restore drills remain to be implemented.


### Release signing configuration example (Kotlin DSL)

The Android app module's `build.gradle.kts` must wire the worker-provided values into its release signing config. For example:

```kotlin
val signingStoreFile = System.getenv("AAF_SIGNING_STORE_FILE")
val signingStorePassword = System.getenv("AAF_SIGNING_STORE_PASSWORD")
val signingKeyAlias = System.getenv("AAF_SIGNING_KEY_ALIAS")
val signingKeyPassword = System.getenv("AAF_SIGNING_KEY_PASSWORD")
val signingStoreType = System.getenv("AAF_SIGNING_STORE_TYPE")

android {
    signingConfigs {
        create("factoryRelease") {
            if (!signingStoreFile.isNullOrBlank()) {
                storeFile = file(signingStoreFile)
                storePassword = signingStorePassword
                keyAlias = signingKeyAlias
                keyPassword = signingKeyPassword
                storeType = signingStoreType
            }
        }
    }
    buildTypes {
        getByName("release") {
            signingConfig = signingConfigs.getByName("factoryRelease")
        }
    }
}
```

Do not put any signing password or keystore into the repository. The environment variables exist only in the worker process environment for the duration of that build.


### Release signing configuration example (Kotlin DSL)

The Android app module's `build.gradle.kts` must wire the worker-provided values into its release signing config. For example:

```kotlin
val signingStoreFile = System.getenv("AAF_SIGNING_STORE_FILE")
val signingStorePassword = System.getenv("AAF_SIGNING_STORE_PASSWORD")
val signingKeyAlias = System.getenv("AAF_SIGNING_KEY_ALIAS")
val signingKeyPassword = System.getenv("AAF_SIGNING_KEY_PASSWORD")
val signingStoreType = System.getenv("AAF_SIGNING_STORE_TYPE")

android {
    signingConfigs {
        create("factoryRelease") {
            if (!signingStoreFile.isNullOrBlank()) {
                storeFile = file(signingStoreFile)
                storePassword = signingStorePassword
                keyAlias = signingKeyAlias
                keyPassword = signingKeyPassword
                storeType = signingStoreType
            }
        }
    }
    buildTypes {
        getByName("release") {
            signingConfig = signingConfigs.getByName("factoryRelease")
        }
    }
}
```

Do not put any signing password or keystore into the repository. The environment variables exist only in the worker process environment for the duration of that build.
