# Security requirements

These are implementation requirements, not a claim that the scaffold is already production-secure.

- Never commit `.env`, keystores, signing passwords, private keys, access tokens, or production data.
- Generate a unique keystore for each app; do not reuse one app's key for another.
- Encrypt keystore bytes at rest using authenticated encryption. Keep the key-encryption key outside the repository and separate from the encrypted files/database.
- Store only secret references and non-sensitive metadata in application records.
- Restrict access to signing and download operations by authenticated user and app ownership.
- Use HTTPS, secure session cookies, CSRF protection where cookie auth is used, rate limits, and login protections.
- Validate filenames, package IDs, build options and all user-supplied values.
- Invoke Gradle without shell-string interpolation; use argument arrays and strict timeouts.
- Run builds in per-job workspaces with resource limits and cleanup.
- Keep audit events for app creation, key provisioning, build, signing, download and administrative actions.
- Back up encrypted keystore data and the separately protected key-encryption key using a documented recovery procedure. Test restoration.
- Never log passwords, tokens, keystore contents, or secret environment values.

Before production, perform a security review and test authorization boundaries, backup restoration, key rotation/recovery, and concurrent build isolation.


## Encrypted keystore storage module

The backend includes an AES-256-GCM vault utility in `backend/app/keystore_vault.py`. It encrypts keystore bytes before writing them, authenticates the app ID as associated data, writes atomically, and rejects invalid/tampered envelopes. The utility is not yet connected to a key-generation or signing API.

- Configure `KEYSTORE_MASTER_KEY_B64` with base64 for exactly 32 cryptographically random bytes.
- Generate a key on a trusted administrative machine with PowerShell:
  `[Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))`
- Store the master key in protected server configuration or a secrets manager, never in GitHub or beside the encrypted keystore files.
- Back up the master key separately. If it is lost, encrypted keystores cannot be recovered.
- On Windows, enforce NTFS ACLs on the vault directory so only the dedicated API/signing service identity can read it. POSIX mode bits are not a substitute for Windows ACLs.
