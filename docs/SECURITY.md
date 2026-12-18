# Security requirements

These controls apply to the running factory. They are not a substitute for a deployment security review.

- Never commit .env, keystores, signing passwords, private keys, access tokens, or production data.
- Generate one unique JKS upload key for each app. Do not reuse signing identities.
- Encrypt the complete keystore-and-password bundle at rest using AES-256-GCM. Keep the master key outside Git and separately backed up.
- Keep the GitHub API token only in protected InterServer runtime configuration. Never return it to the browser or write it to logs.
- Provision GitHub Actions secrets using the repository's public key and libsodium sealed-box encryption. Never send plaintext secrets in repository contents.
- Keep generated app repositories private. Do not provision signing secrets to public repositories.
- Gradle build scripts execute arbitrary code and can read every secret exposed to that workflow. Only trusted, reviewed source repositories may run release signing workflows.
- Release signing uses workflow_dispatch. Do not expose signing secrets to pull-request workflows.
- Restrict API and artifact download routes to authenticated users. The dashboard uses per-person username/password logins (scrypt-hashed passwords, server-side sessions stored only as SHA-256 hashes, 5-failure lockout per username) plus ADMIN_API_TOKEN for scripts. Accounts are either administrators or clients. A client sees only apps assigned to them (another client's app returns 404, not 403); every write action except exporting their own app is admin-only.
- Validate filenames, package IDs, repository URLs, build options, artifact archive paths and all user-supplied values.
- Android builds run on ephemeral GitHub-hosted runners. InterServer does not execute Gradle or Android SDK builds.
- Keep audit events for app creation, key provisioning, build dispatch, signing, download and administrative actions.
- Back up encrypted keystore data and the separately protected master key. Test restoration before relying on the backup.

## Encrypted signing vault

The backend includes an AES-256-GCM vault utility in backend/app/keystore_vault.py. The app-creation API now uses it to retain each app's JKS and signing credentials as one encrypted bundle.

- Configure KEYSTORE_MASTER_KEY_B64 with base64 for exactly 32 cryptographically random bytes.
- Generate a key on a trusted administrative machine with PowerShell:
  [Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
- Store the master key in protected InterServer configuration, never in GitHub or beside encrypted vault files.
- Back up the master key separately. If it is lost, encrypted signing identities cannot be recovered.
- On Windows, enforce NTFS ACLs so only the API service identity can read the vault directory.

## GitHub token permissions

The runtime GitHub credential must be able to create private repositories for the authenticated user, write repository contents, manage Actions secrets, and dispatch workflows. Use a dedicated account/token with the narrowest permissions GitHub supports for this flow. Rotate it if exposed and keep it out of the repository and frontend.

Before production, test token revocation, authorization boundaries, backup restoration, key recovery, artifact path validation, and failed/interrupted GitHub workflow synchronization.
