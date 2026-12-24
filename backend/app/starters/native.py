"""Native Android (Gradle) starter project and release workflow."""

import re
from xml.sax.saxutils import escape

from app.starters.common import Look

LABEL = "Native Android (Kotlin/Java)"


def files(package_id: str, app_name: str = "Android App", look: Look = Look()) -> dict[str, str]:
    # aapt reads quotes, @ and ? in string resources as syntax.
    label = escape(re.sub(r"""(["'\\\\]|^[@?])""", r"\\\1", app_name))
    project = re.sub(r"[^A-Za-z0-9_-]+", "-", app_name).strip("-") or package_id.rsplit(".", 1)[-1]
    return {
        "settings.gradle.kts": f"""pluginManagement {{
    repositories {{ google(); mavenCentral(); gradlePluginPortal() }}
}}
dependencyResolutionManagement {{
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {{ google(); mavenCentral() }}
}}
rootProject.name = "{project}"
include(":app")
""",
        "build.gradle.kts": """plugins {
    id("com.android.application") version "9.2.0" apply false
}
""",
        "gradle.properties": """org.gradle.jvmargs=-Xmx2g -Dfile.encoding=UTF-8
android.useAndroidX=true
""",
        "app/build.gradle.kts": f"""plugins {{ id("com.android.application") }}

android {{
    namespace = "{package_id}"
    compileSdk = 36

    defaultConfig {{
        applicationId = "{package_id}"
        minSdk = 23
        targetSdk = 36
        versionCode = 1
        versionName = "1.0"
    }}

    signingConfigs {{
        create("factoryRelease") {{
            val storePath = System.getenv("AAF_SIGNING_STORE_FILE")
            if (!storePath.isNullOrBlank()) {{
                storeFile = file(storePath)
                storePassword = System.getenv("AAF_SIGNING_STORE_PASSWORD")
                keyAlias = System.getenv("AAF_SIGNING_KEY_ALIAS")
                keyPassword = System.getenv("AAF_SIGNING_KEY_PASSWORD")
                storeType = System.getenv("AAF_SIGNING_STORE_TYPE") ?: "JKS"
            }}
        }}
    }}

    buildTypes {{
        getByName("release") {{
            signingConfig = signingConfigs.getByName("factoryRelease")
            isMinifyEnabled = false
        }}
    }}
}}
""",
        "app/src/main/AndroidManifest.xml": """<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <application android:theme="@style/AppTheme"
        android:label="@string/app_name" android:allowBackup="false" android:supportsRtl="true">
        <activity android:name=".MainActivity" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
""",
        "app/src/main/res/values/strings.xml": f"""<resources>
    <string name="app_name">{label}</string>
</resources>
""",
        "app/src/main/res/values/styles.xml": f"""<resources>
    <style name="AppTheme" parent="@android:style/Theme.Material.NoActionBar">
        <item name="android:colorPrimary">{look.primary}</item>
        <item name="android:windowBackground">@color/background</item>
    </style>
    <color name="primary">{look.primary}</color>
    <color name="background">{look.background}</color>
</resources>
""",
        "app/src/main/kotlin/" + package_id.replace(".", "/") + "/MainActivity.kt": f"""package {package_id}

import android.app.Activity
import android.os.Bundle
import android.view.Gravity
import android.widget.TextView

class MainActivity : Activity() {{
    override fun onCreate(savedInstanceState: Bundle?) {{
        super.onCreate(savedInstanceState)
        setContentView(TextView(this).apply {{
            setText(R.string.app_name)
            setTextColor(getColor(R.color.primary))
            textSize = 20f
            gravity = Gravity.CENTER
        }})
    }}
}}
""",
        ".gitignore": """.gradle/
local.properties
.idea/
*.iml
/build/
**/build/
*.jks
*.keystore
""",
    }


def workflow() -> str:
    return """name: Android release build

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
    timeout-minutes: 45
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-java@v4
        with:
          distribution: temurin
          java-version: '17'
      - uses: android-actions/setup-android@v3
        with:
          packages: platform-tools
      - name: Install Android SDK packages
        run: |
          yes | sdkmanager --licenses
          sdkmanager "platforms;android-36" "build-tools;36.0.0"
      - uses: gradle/actions/setup-gradle@v4
        with:
          gradle-version: '9.4.1'
      - name: Validate signing secrets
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
          echo "AAF_SIGNING_STORE_TYPE=JKS" >> "$GITHUB_ENV"
      - name: Build APK
        if: inputs.build_type == 'apk'
        env:
          AAF_SIGNING_STORE_PASSWORD: ${{ secrets.AAF_SIGNING_STORE_PASSWORD }}
          AAF_SIGNING_KEY_ALIAS: ${{ secrets.AAF_SIGNING_KEY_ALIAS }}
          AAF_SIGNING_KEY_PASSWORD: ${{ secrets.AAF_SIGNING_KEY_PASSWORD }}
        run: |
          if [[ -f gradlew ]]; then chmod +x gradlew; GRADLE=./gradlew; else GRADLE=gradle; fi
          "$GRADLE" --no-daemon :app:assembleRelease
      - name: Build AAB
        if: inputs.build_type == 'aab'
        env:
          AAF_SIGNING_STORE_PASSWORD: ${{ secrets.AAF_SIGNING_STORE_PASSWORD }}
          AAF_SIGNING_KEY_ALIAS: ${{ secrets.AAF_SIGNING_KEY_ALIAS }}
          AAF_SIGNING_KEY_PASSWORD: ${{ secrets.AAF_SIGNING_KEY_PASSWORD }}
        run: |
          if [[ -f gradlew ]]; then chmod +x gradlew; GRADLE=./gradlew; else GRADLE=gradle; fi
          "$GRADLE" --no-daemon :app:bundleRelease
      - name: Verify APK
        if: inputs.build_type == 'apk'
        env:
          AAF_SIGNING_STORE_PASSWORD: ${{ secrets.AAF_SIGNING_STORE_PASSWORD }}
          AAF_SIGNING_KEY_ALIAS: ${{ secrets.AAF_SIGNING_KEY_ALIAS }}
        run: |
          set -euo pipefail
          APK="app/build/outputs/apk/release/app-release.apk"
          test -s "$APK"
          APKSIGNER="$(find "$ANDROID_HOME/build-tools" -type f -name apksigner | sort -V | tail -n 1)"
          "$APKSIGNER" verify --verbose --print-certs "$APK" > "$RUNNER_TEMP/apk-cert.txt"
          EXPECTED="$(keytool -exportcert -keystore "$AAF_SIGNING_STORE_FILE" -storepass:env AAF_SIGNING_STORE_PASSWORD -alias "$AAF_SIGNING_KEY_ALIAS" 2>/dev/null | sha256sum | awk '{print $1}')"
          ACTUAL="$(sed -n 's/.*certificate SHA-256 digest: *//p' "$RUNNER_TEMP/apk-cert.txt" | head -n 1 | tr -d ': ' | tr '[:upper:]' '[:lower:]')"
          test -n "$EXPECTED" && test "$EXPECTED" = "$ACTUAL"
      - name: Verify AAB
        if: inputs.build_type == 'aab'
        env:
          AAF_SIGNING_STORE_PASSWORD: ${{ secrets.AAF_SIGNING_STORE_PASSWORD }}
          AAF_SIGNING_KEY_ALIAS: ${{ secrets.AAF_SIGNING_KEY_ALIAS }}
        run: |
          set -euo pipefail
          AAB="app/build/outputs/bundle/release/app-release.aab"
          test -s "$AAB"
          jarsigner -verify -verbose -certs "$AAB"
          EXPECTED="$(keytool -exportcert -keystore "$AAF_SIGNING_STORE_FILE" -storepass:env AAF_SIGNING_STORE_PASSWORD -alias "$AAF_SIGNING_KEY_ALIAS" 2>/dev/null | sha256sum | awk '{print $1}')"
          ACTUAL="$(keytool -printcert -jarfile "$AAB" | awk -F': ' '/SHA256:/{print $2; exit}' | tr -d ':' | tr '[:upper:]' '[:lower:]')"
          test -n "$EXPECTED" && test "$EXPECTED" = "$ACTUAL"
      - uses: actions/upload-artifact@v4
        with:
          name: android-${{ inputs.build_type }}-${{ github.run_number }}
          path: ${{ inputs.build_type == 'apk' && 'app/build/outputs/apk/release/*.apk' || 'app/build/outputs/bundle/release/*.aab' }}
          if-no-files-found: error
          retention-days: 30
      - name: Clean signing material
        if: always()
        run: rm -f "$RUNNER_TEMP/android-upload-key.jks"
"""
