"""Workflow pieces shared by the non-native release workflows.

Every technology keeps the same contract the factory relies on:
- file `.github/workflows/android-build.yml`, triggered by workflow_dispatch with input `build_type`
- steps named exactly "Build APK" / "Build AAB" (used to match runs to jobs)
- one artifact named `android-<build_type>-<run_number>` holding a single signed APK or AAB
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Look:
    """Brand colours a scaffold's single screen uses; plain black on white until the brief says more."""

    primary: str = "#000000"
    background: str = "#FFFFFF"


_HEADER = """name: Android release build

on:
  workflow_dispatch:
    inputs:
      build_type:
        description: Artifact to build
        required: true
        type: choice
        options: [aab, apk]
        default: aab

permissions:
  contents: read
  actions: read

concurrency:
  group: android-release-${{ github.ref }}
  cancel-in-progress: false

jobs:
  release:
    runs-on: ubuntu-latest
    timeout-minutes: 60
    env:
      AAF_APPLICATION_ID: ${{ vars.AAF_APPLICATION_ID }}
      AAF_APP_LABEL: ${{ vars.AAF_APP_LABEL }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-java@v4
        with:
          distribution: temurin
          java-version: '__JAVA__'
      - uses: android-actions/setup-android@v3
        with:
          packages: platform-tools
      - name: Install Android build tools
        run: |
          yes | sdkmanager --licenses > /dev/null
          sdkmanager "platform-tools" "build-tools;35.0.0"
"""



def header(java_version: str = "17") -> str:
    """Workflow start: trigger, checkout, JDK, Android SDK and build tools."""
    return _HEADER.replace("__JAVA__", java_version)


HEADER = header()

NODE_SETUP = """      - uses: actions/setup-node@v4
        with:
          node-version: '24'
"""

SIGNING_SETUP = """      - name: Validate signing secrets
        env:
          KEYSTORE_B64: ${{ secrets.AAF_SIGNING_KEYSTORE_BASE64 }}
          STORE_PASSWORD: ${{ secrets.AAF_SIGNING_STORE_PASSWORD }}
          KEY_PASSWORD: ${{ secrets.AAF_SIGNING_KEY_PASSWORD }}
          KEY_ALIAS: ${{ secrets.AAF_SIGNING_KEY_ALIAS }}
        shell: bash
        run: |
          set -euo pipefail
          for name in KEYSTORE_B64 STORE_PASSWORD KEY_PASSWORD KEY_ALIAS; do
            if [[ -z "${!name}" ]]; then echo "::error::Missing secret: $name"; exit 1; fi
          done
          if [[ -z "${AAF_APPLICATION_ID:-}" ]]; then echo "::error::Missing repository variable AAF_APPLICATION_ID"; exit 1; fi
      - name: Prepare keystore
        env:
          KEYSTORE_B64: ${{ secrets.AAF_SIGNING_KEYSTORE_BASE64 }}
        shell: bash
        run: |
          set -euo pipefail
          KEYSTORE_PATH="$RUNNER_TEMP/android-upload-key.jks"
          printf '%s' "$KEYSTORE_B64" | base64 --decode > "$KEYSTORE_PATH"
          chmod 600 "$KEYSTORE_PATH"
          echo "AAF_SIGNING_STORE_FILE=$KEYSTORE_PATH" >> "$GITHUB_ENV"
          mkdir -p dist
"""

SIGNING_ENV = """        env:
          AAF_SIGNING_STORE_PASSWORD: ${{ secrets.AAF_SIGNING_STORE_PASSWORD }}
          AAF_SIGNING_KEY_ALIAS: ${{ secrets.AAF_SIGNING_KEY_ALIAS }}
          AAF_SIGNING_KEY_PASSWORD: ${{ secrets.AAF_SIGNING_KEY_PASSWORD }}
"""

VERIFY_AND_UPLOAD = """      - name: Verify APK
        if: inputs.build_type == 'apk'
""" + SIGNING_ENV + """        shell: bash
        run: |
          set -euo pipefail
          APK="dist/app-release.apk"
          test -s "$APK"
          APKSIGNER="$(find "$ANDROID_HOME/build-tools" -type f -name apksigner | sort -V | tail -n 1)"
          "$APKSIGNER" verify --verbose --print-certs "$APK" > "$RUNNER_TEMP/apk-cert.txt"
          EXPECTED="$(keytool -exportcert -keystore "$AAF_SIGNING_STORE_FILE" -storepass:env AAF_SIGNING_STORE_PASSWORD -alias "$AAF_SIGNING_KEY_ALIAS" 2>/dev/null | sha256sum | awk '{print $1}')"
          ACTUAL="$(sed -n 's/.*certificate SHA-256 digest: *//p' "$RUNNER_TEMP/apk-cert.txt" | head -n 1 | tr -d ': ' | tr '[:upper:]' '[:lower:]')"
          test -n "$EXPECTED" && test "$EXPECTED" = "$ACTUAL"
      - name: Verify AAB
        if: inputs.build_type == 'aab'
""" + SIGNING_ENV + """        shell: bash
        run: |
          set -euo pipefail
          AAB="dist/app-release.aab"
          test -s "$AAB"
          jarsigner -verify "$AAB"
          EXPECTED="$(keytool -exportcert -keystore "$AAF_SIGNING_STORE_FILE" -storepass:env AAF_SIGNING_STORE_PASSWORD -alias "$AAF_SIGNING_KEY_ALIAS" 2>/dev/null | sha256sum | awk '{print $1}')"
          ACTUAL="$(keytool -printcert -jarfile "$AAB" | awk -F': ' '/SHA256:/{print $2; exit}' | tr -d ':' | tr '[:upper:]' '[:lower:]')"
          test -n "$EXPECTED" && test "$EXPECTED" = "$ACTUAL"
      - uses: actions/upload-artifact@v4
        with:
          name: android-${{ inputs.build_type }}-${{ github.run_number }}
          path: dist/app-release.${{ inputs.build_type }}
          if-no-files-found: error
          retention-days: 30
      - name: Clean signing material
        if: always()
        run: rm -f "$RUNNER_TEMP/android-upload-key.jks"
"""


def sign_steps(find_apk: str, aab_path: str) -> str:
    """Steps that sign a release build with the app's own upload key into dist/.

    `find_apk` is a shell command printing the built APK path (debug-signed or unsigned);
    `aab_path` is the built bundle. Any signature the build tool applied is replaced.
    """
    return """      - name: Sign APK
        if: inputs.build_type == 'apk'
""" + SIGNING_ENV + """        shell: bash
        run: |
          set -euo pipefail
          APK_IN="$(""" + find_apk + """)"
          test -s "$APK_IN"
          BUILD_TOOLS="$(dirname "$(find "$ANDROID_HOME/build-tools" -type f -name apksigner | sort -V | tail -n 1)")"
          "$BUILD_TOOLS/zipalign" -f -P 16 4 "$APK_IN" "$RUNNER_TEMP/aligned.apk"
          "$BUILD_TOOLS/apksigner" sign --ks "$AAF_SIGNING_STORE_FILE" --ks-key-alias "$AAF_SIGNING_KEY_ALIAS" \\
            --ks-pass env:AAF_SIGNING_STORE_PASSWORD --key-pass env:AAF_SIGNING_KEY_PASSWORD \\
            --out dist/app-release.apk "$RUNNER_TEMP/aligned.apk"
      - name: Sign AAB
        if: inputs.build_type == 'aab'
""" + SIGNING_ENV + """        shell: bash
        run: |
          set -euo pipefail
          cp '""" + aab_path + """' dist/app-release.aab
          # Remove any debug signature the build applied, then sign with the app's upload key.
          zip -q -d dist/app-release.aab 'META-INF/*.SF' 'META-INF/*.RSA' 'META-INF/*.DSA' 'META-INF/*.EC' 'META-INF/MANIFEST.MF' || true
          jarsigner -keystore "$AAF_SIGNING_STORE_FILE" -storepass:env AAF_SIGNING_STORE_PASSWORD \\
            -keypass:env AAF_SIGNING_KEY_PASSWORD -sigalg SHA256withRSA -digestalg SHA-256 \\
            dist/app-release.aab "$AAF_SIGNING_KEY_ALIAS"
"""


# Applies the app's own build settings from `.factory/android.json` (written from its
# specification: the permission register and minSdk) to an Android folder that the build
# tool generated. Repositories without that file are left exactly as they are.
FACTORY_ANDROID_PATCH = r"""
            python3 - "$AAF_MANIFEST" $AAF_GRADLE_FILES <<'PY'
          import json, pathlib, re, sys
          cfg_path = pathlib.Path(".factory/android.json")
          if cfg_path.exists():
              cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
              manifest = pathlib.Path(sys.argv[1])
              text = manifest.read_text(encoding="utf-8")
              for name in cfg.get("permissions", []):
                  if f'android:name="{name}"' not in text:
                      text = text.replace("<application", f'<uses-permission android:name="{name}" />\n    <application', 1)
              manifest.write_text(text, encoding="utf-8")
              min_sdk = int(cfg.get("min_sdk") or 0)
              for name in sys.argv[2:]:
                  path = pathlib.Path(name)
                  if not min_sdk or not path.exists():
                      continue
                  gradle = path.read_text(encoding="utf-8")
                  if name.endswith("gradle.properties"):
                      gradle = re.sub(r"(?m)^android\.minSdkVersion=.*\n?", "", gradle).rstrip("\n") + f"\nandroid.minSdkVersion={min_sdk}\n"
                  else:
                      gradle = re.sub(r"minSdk\s*=\s*[^\n]+", f"minSdk = {min_sdk}", gradle)
                      gradle = re.sub(r"minSdkVersion\s*=\s*(\d+)", lambda m: f"minSdkVersion = {max(min_sdk, int(m.group(1)))}", gradle)
                      gradle = re.sub(r"minSdkVersion\s+flutter\.minSdkVersion", f"minSdkVersion {min_sdk}", gradle)
                  path.write_text(gradle, encoding="utf-8")
          PY
"""


def identifier(value: str, *, lower: bool) -> str:
    """Turn an app name into a safe code identifier (Dart package or C# namespace)."""
    words = [w for w in "".join(c if c.isalnum() else " " for c in value).split() if w.isascii()]
    if lower:
        name = "_".join(w.lower() for w in words) or "app"
    else:
        name = "".join(w[:1].upper() + w[1:] for w in words) or "App"
    if not name[0].isalpha():
        name = ("app_" if lower else "App") + name
    return name[:60]
