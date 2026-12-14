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
