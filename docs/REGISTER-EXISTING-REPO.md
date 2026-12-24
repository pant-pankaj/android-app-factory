# Registering an existing repository in the Android factory

## What the repository must contain

1. **Private** GitHub repository owned by the same GitHub account as the factory. The factory refuses public ones.
2. **The finished app on the default branch.** Builds always run from there.
3. **Eight spec files at the repository root**, written for this app: `APP_SPEC.md`, `DESIGN_SYSTEM.md`, `ARCHITECTURE.md`, `TECH_STACK.md`, `DATA_AND_API.md`, `SECURITY_PRIVACY.md`, `TEST_PLAN.md`, `RELEASE.md`. No empty files, no TODO/TBD placeholders, no text copied from another app.
4. **Its own Android application ID**, the same in the project files and in the registration form. It can't change after registration.
5. **No keystores, passwords or tokens.** The factory creates the signing key.
6. **Target API 36.** Google Play requires it for new apps since 31 August 2026.
7. **A release workflow at `.github/workflows/android-build.yml`** (next section).

## Release workflow contract

- Runs on `workflow_dispatch` only, with a choice input `build_type` whose options are `aab` and `apk`. No push or pull request trigger in this file, because it reads signing secrets. Put tests in a separate workflow.
- One step named exactly `Build APK` with `if: inputs.build_type == 'apk'`, and one named exactly `Build AAB` with `if: inputs.build_type == 'aab'`.
- Uploads one artifact named `android-${{ inputs.build_type }}-${{ github.run_number }}` holding exactly one signed `.apk` or `.aab`.
- Signs with these repository secrets, which the factory adds at registration: `AAF_SIGNING_KEYSTORE_BASE64`, `AAF_SIGNING_STORE_PASSWORD`, `AAF_SIGNING_KEY_PASSWORD`, `AAF_SIGNING_KEY_ALIAS`.
- May read the repository variables `AAF_APPLICATION_ID` and `AAF_APP_LABEL`, also added by the factory.

Working examples per technology are in `backend/app/starters/` of the factory repository. To print one, run from `backend/`:
`python -c "from app.starters import flutter as t; print(t.workflow())"` (modules: `native`, `flutter`, `maui`, `react_native`, `capacitor`).

Signed builds can't run before registration, because the secrets don't exist yet. Test unsigned or debug builds in your own test workflow.

A repository without this file gets the factory's standard workflow for its technology. One with a file that breaks the contract is refused, never overwritten.

## Check it before registering

From `backend/` in a checkout of the factory:

    python -m app.repo_check <folder> <technology> <application id>

It runs the same checks as the dashboard and lists what to fix. It can't see whether the GitHub repository is private.

## Registering (an administrator does this in the dashboard)

1. Under **Create an Android app**, choose the technology and, if there is one, the client.
2. Enter the app name and application ID exactly as in the repository.
3. Under **Source code**, choose **Register an existing GitHub repository**, paste its URL and press **Check repository**.
4. Fill in the certificate details. They are permanent.
5. Press **Create app & generate identity**, then **Queue APK** to confirm it builds and signs.
