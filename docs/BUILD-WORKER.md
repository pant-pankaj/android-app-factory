# Legacy Windows build worker (deprecated)

## Status

The Windows worker in `backend/app/worker.py` is a legacy scaffold and is **not** the Android build executor. Android compilation, APK/AAB signing, signature verification, and artifact upload are assigned to GitHub Actions hosted runners. Keep `BUILD_WORKER_ENABLED=false`; do not install or launch `android-factory-worker` in production.

The worker source is retained temporarily for reference while its dependencies and deployment references are cleaned up. Do not remove the encrypted keystore vault or signing helpers: those remain useful for per-app key creation and secure backup/custody.

## Retained signing contract

The signing helper creates one JKS identity per app and stores the keystore and credentials together in the AES-256-GCM encrypted vault. The keystore is not committed to Git. The factory integration must provision the following values as encrypted repository Actions secrets:

- `AAF_SIGNING_KEYSTORE_BASE64` — base64-encoded JKS bytes.
- `AAF_SIGNING_STORE_PASSWORD` — JKS store password.
- `AAF_SIGNING_KEY_PASSWORD` — private-key password.
- `AAF_SIGNING_KEY_ALIAS` — key alias.

The workflow writes the keystore to the ephemeral GitHub-hosted runner and sets `AAF_SIGNING_STORE_FILE` and `AAF_SIGNING_STORE_TYPE=JKS` for Gradle. The app's release signing configuration must read those variables and the four credential secrets from the environment.

See [GitHub Actions Android build](GITHUB-ACTIONS-BUILD.md) for the workflow template and setup.

## Security requirements

Gradle build scripts execute arbitrary code and can read credentials exposed to the job. Only trusted, reviewed private repositories may run release workflows. Keep signing builds manually dispatched; never expose signing secrets to untrusted pull-request jobs. GitHub Actions secrets must be provisioned through GitHub's encrypted secret API, not committed or logged.

InterServer remains runtime infrastructure only. Do not develop or edit source files on that server.
