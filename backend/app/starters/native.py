"""Native Android (Gradle, Kotlin) project generator and release workflow.

With an approved specification, the project gets that app's theme (colours, type sizes, radii
and spacing from DESIGN_SYSTEM.md), one placeholder per screen in the navigation the
architecture chose, only the dependencies in its TECH_STACK.md, and exactly the permissions in
its SECURITY_PRIVACY.md register. Without one, it is a one-screen scaffold in the brief's colours.
"""

import json
import re
from xml.sax.saxutils import escape

from app.starters.common import Look
from app.starters.scaffold import android_string, ident, plan, screen_note

LABEL = "Native Android (Kotlin/Java)"
AGP_VERSION = "9.2.0"


def files(package_id: str, app_name: str = "Android App", look: Look = Look(),
          spec: dict | None = None) -> dict[str, str]:
    if spec is not None:
        return _spec_files(package_id, app_name, spec)
    return _legacy_files(package_id, app_name, look)


def _legacy_files(package_id: str, app_name: str, look: Look) -> dict[str, str]:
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


COLOR_NAMES = ("primary", "on_primary", "secondary", "on_secondary", "background", "on_background",
               "surface", "on_surface", "surface_variant", "on_surface_muted", "outline", "error")


def _colors(palette: dict) -> str:
    rows = "\n".join(f'    <color name="{n}">{palette[n]}</color>' for n in COLOR_NAMES)
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!-- Generated from spec/DESIGN_SYSTEM.md. Change the specification first. -->
<resources>
{rows}
</resources>
"""


def _theme(parent: str, light_status: bool) -> str:
    light_bars = '\n        <item name="android:windowLightStatusBar">true</item>' if light_status else ""
    return f"""<?xml version="1.0" encoding="utf-8"?>
<resources>
    <style name="AppTheme" parent="{parent}">
        <item name="android:colorPrimary">@color/primary</item>
        <item name="android:colorPrimaryDark">@color/background</item>
        <item name="android:colorAccent">@color/secondary</item>
        <item name="android:windowBackground">@color/background</item>
        <item name="android:statusBarColor">@color/background</item>
        <item name="android:navigationBarColor">@color/surface</item>
        <item name="android:textColorPrimary">@color/on_background</item>
        <item name="android:textColorSecondary">@color/on_surface_muted</item>{light_bars}
    </style>
</resources>
"""


def _gradle_dependencies(packages: list[dict]) -> str:
    if not packages:
        return "dependencies {\n    // No libraries: spec/TECH_STACK.md lists only built-in platform APIs for this app.\n}\n"
    lines = [f'    {p["scope"]}("{p["name"]}:{p["version"]}") // {p["dependency"]} in spec/TECH_STACK.md' for p in packages]
    return "dependencies {\n" + "\n".join(lines) + "\n}\n"


def _spec_files(package_id: str, app_name: str, spec: dict) -> dict[str, str]:
    p = plan(spec, "native")
    t, shape, spacing = p["typography"], p["shape"], p["spacing"]
    path = "app/src/main/kotlin/" + package_id.replace(".", "/")
    uses_provider = bool({"image_capture", "file_share"} & p["needs"])
    perms = "".join(f'    <uses-permission android:name="{name}" />\n' for name in p["permissions"])
    provider = ("""        <provider android:name="androidx.core.content.FileProvider"
            android:authorities="${applicationId}.files" android:exported="false"
            android:grantUriPermissions="true">
            <meta-data android:name="android.support.FILE_PROVIDER_PATHS" android:resource="@xml/file_paths" />
        </provider>
""" if uses_provider else "")
    out: dict[str, str] = {
        "settings.gradle.kts": f"""pluginManagement {{
    repositories {{ google(); mavenCentral(); gradlePluginPortal() }}
}}
dependencyResolutionManagement {{
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {{ google(); mavenCentral() }}
}}
rootProject.name = "{ident(app_name)}"
include(":app")
""",
        "build.gradle.kts": f"""plugins {{
    id("com.android.application") version "{AGP_VERSION}" apply false
}}
""",
        "gradle.properties": """org.gradle.jvmargs=-Xmx2g -Dfile.encoding=UTF-8
android.useAndroidX=true
""",
        "app/build.gradle.kts": f"""plugins {{ id("com.android.application") }}

// SDK levels and versions: spec/RELEASE.md. Libraries: spec/TECH_STACK.md.
android {{
    namespace = "{package_id}"
    compileSdk = {spec["release"]["compile_sdk"]}

    defaultConfig {{
        applicationId = "{package_id}"
        minSdk = {p["min_sdk"]}
        targetSdk = {p["target_sdk"]}
        versionCode = {spec["release"]["version_code"]}
        versionName = "{spec["release"]["version_name"]}"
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

""" + _gradle_dependencies(p["packages"]),
        "app/src/main/AndroidManifest.xml": f"""<?xml version="1.0" encoding="utf-8"?>
<!-- Permissions: exactly the register in spec/SECURITY_PRIVACY.md. -->
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
{perms}    <application android:theme="@style/AppTheme" android:label="@string/app_name"
        android:allowBackup="false" android:supportsRtl="true">
        <activity android:name=".MainActivity" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
{provider}    </application>
</manifest>
""",
        "app/src/main/res/values/dimens.xml": """<?xml version="1.0" encoding="utf-8"?>
<!-- Generated from spec/DESIGN_SYSTEM.md. -->
<resources>
""" + "".join(f'    <dimen name="text_{k}">{v}sp</dimen>\n' for k, v in t["sizes"].items()) + f"""    <dimen name="radius_small">{shape["radius_small"]}dp</dimen>
    <dimen name="radius_medium">{shape["radius_medium"]}dp</dimen>
    <dimen name="radius_large">{shape["radius_large"]}dp</dimen>
    <dimen name="space_unit">{spacing["unit"]}dp</dimen>
    <dimen name="space_large">{spacing["unit"] * 2}dp</dimen>
    <dimen name="touch_target">{p["touch"]}dp</dimen>
</resources>
""",
        "app/src/main/res/values/strings.xml": """<?xml version="1.0" encoding="utf-8"?>
<resources>
""" + f'    <string name="app_name">{android_string(app_name)}</string>\n' + "".join(
            f'    <string name="screen_{s["key"]}">{android_string(s["title"])}</string>\n' for s in p["screens"]) + """</resources>
""",
    }
    palettes = {"light": p["light"], "dark": p["dark"]}
    if p["theme_mode"] == "dark_only":
        out["app/src/main/res/values/colors.xml"] = _colors(palettes["dark"])
        out["app/src/main/res/values/themes.xml"] = _theme("android:Theme.Material.NoActionBar", False)
    else:
        out["app/src/main/res/values/colors.xml"] = _colors(palettes["light"])
        out["app/src/main/res/values/themes.xml"] = _theme("android:Theme.Material.Light.NoActionBar", True)
        if p["theme_mode"] == "system" and palettes["dark"]:
            out["app/src/main/res/values-night/colors.xml"] = _colors(palettes["dark"])
            out["app/src/main/res/values-night/themes.xml"] = _theme("android:Theme.Material.NoActionBar", False)
    if uses_provider:
        out["app/src/main/res/xml/file_paths.xml"] = """<?xml version="1.0" encoding="utf-8"?>
<paths>
    <cache-path name="captures" path="captures/" />
    <cache-path name="exports" path="exports/" />
</paths>
"""
    out[f"{path}/MainActivity.kt"] = _main_activity(package_id, p, t)
    out[".gitignore"] = """.gradle/
local.properties
.idea/
*.iml
/build/
**/build/
*.jks
*.keystore
"""
    return out



def _main_activity(package_id: str, p: dict, t: dict) -> str:
    keys = ", ".join(json.dumps(s["key"]) for s in p["screens"])
    titles = ", ".join(f"R.string.screen_{s['key']}" for s in p["screens"])
    notes = ",\n        ".join(json.dumps(s["purpose"] + " " + screen_note(s)).replace("$", "\\$") for s in p["screens"])
    bold = "true" if t["weights"]["heading"] >= 600 else "false"
    nav = p["navigation"]
    return f"""package {package_id}

import android.app.Activity
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/**
 * Generated from this app's specification. Navigation: {nav} (ARCHITECTURE.md ADR-03).
 * Colours, sizes and radii come from res/values (DESIGN_SYSTEM.md).
 * Each screen is a labelled placeholder until its features are built.
 */
class MainActivity : Activity() {{
    private val navigation = "{nav}"
    private val screenKeys = arrayOf({keys})
    private val screenTitles = intArrayOf({titles})
    private val screenNotes = arrayOf(
        {notes},
    )
    private val topLevel = {len(p["top"])}
    private val boldHeadings = {bold}

    private lateinit var content: FrameLayout
    private var tabs: LinearLayout? = null
    private var drawer: LinearLayout? = null
    private var current = -1

    override fun onCreate(savedInstanceState: Bundle?) {{
        super.onCreate(savedInstanceState)
        val root = LinearLayout(this).apply {{
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(color(R.color.background))
        }}
        val bar = LinearLayout(this).apply {{
            gravity = Gravity.CENTER_VERTICAL
            setPadding(px(R.dimen.space_large), px(R.dimen.space_unit), px(R.dimen.space_large), px(R.dimen.space_unit))
        }}
        if (navigation == "drawer") {{
            bar.addView(navButton("\\u2630").apply {{
                contentDescription = "Menu"
                setOnClickListener {{ drawer?.let {{ it.visibility = if (it.visibility == View.VISIBLE) View.GONE else View.VISIBLE }} }}
            }})
        }}
        bar.addView(text(getString(R.string.app_name), R.dimen.text_headline, R.color.on_background, true))
        root.addView(bar)

        val body = FrameLayout(this)
        content = FrameLayout(this)
        body.addView(content)
        if (navigation == "drawer") {{
            val panel = LinearLayout(this).apply {{
                orientation = LinearLayout.VERTICAL
                background = rounded(R.color.surface, R.dimen.radius_large)
                setPadding(px(R.dimen.space_unit), px(R.dimen.space_unit), px(R.dimen.space_unit), px(R.dimen.space_unit))
                visibility = View.GONE
            }}
            screenKeys.indices.forEach {{ index ->
                panel.addView(navButton(getString(screenTitles[index])).apply {{
                    setOnClickListener {{ show(index); panel.visibility = View.GONE }}
                }})
            }}
            drawer = panel
            body.addView(panel, FrameLayout.LayoutParams(FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT))
        }}
        root.addView(body, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f))

        if (navigation == "bottom_tabs") {{
            val bottom = LinearLayout(this).apply {{ setBackgroundColor(color(R.color.surface)) }}
            for (index in 0 until topLevel) {{
                bottom.addView(
                    navButton(getString(screenTitles[index])).apply {{ setOnClickListener {{ show(index) }} }},
                    LinearLayout.LayoutParams(0, px(R.dimen.touch_target), 1f),
                )
            }}
            tabs = bottom
            root.addView(bottom)
        }}
        setContentView(root)
        if (navigation == "home_list") showHome() else show(0)
    }}

    private fun showHome() {{
        current = -1
        val list = column()
        screenKeys.indices.forEach {{ index ->
            val row = navButton(getString(screenTitles[index])).apply {{
                gravity = Gravity.START or Gravity.CENTER_VERTICAL
                background = rounded(R.color.surface, R.dimen.radius_medium)
                setOnClickListener {{ show(index) }}
            }}
            list.addView(row, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, px(R.dimen.touch_target)).apply {{
                bottomMargin = px(R.dimen.space_unit)
            }})
        }}
        setScreen(list)
    }}

    private fun show(index: Int) {{
        current = index
        val card = column().apply {{
            background = rounded(R.color.surface, R.dimen.radius_large)
            addView(text(getString(screenTitles[index]), R.dimen.text_title, R.color.on_surface, true))
            addView(text(screenNotes[index], R.dimen.text_body, R.color.on_surface_muted, false).apply {{
                setPadding(0, px(R.dimen.space_unit), 0, 0)
            }})
        }}
        setScreen(column().apply {{ addView(card) }})
        tabs?.let {{ bar ->
            for (i in 0 until bar.childCount) {{
                (bar.getChildAt(i) as Button).setTextColor(color(if (i == index) R.color.primary else R.color.on_surface_muted))
            }}
        }}
    }}

    @Deprecated("Deprecated in Java")
    @Suppress("DEPRECATION")
    override fun onBackPressed() {{
        if (navigation == "home_list" && current >= 0) showHome() else super.onBackPressed()
    }}

    private fun setScreen(view: View) {{
        content.removeAllViews()
        content.addView(ScrollView(this).apply {{ addView(view) }})
    }}

    private fun column() = LinearLayout(this).apply {{
        orientation = LinearLayout.VERTICAL
        val pad = px(R.dimen.space_large)
        setPadding(pad, pad, pad, pad)
    }}

    private fun navButton(label: String) = Button(this).apply {{
        text = label
        isAllCaps = false
        minHeight = px(R.dimen.touch_target)
        setTextSize(TypedValue.COMPLEX_UNIT_PX, resources.getDimension(R.dimen.text_body))
        setTextColor(color(R.color.on_surface))
        setBackgroundColor(0)
    }}

    private fun text(value: String, size: Int, colorRes: Int, heading: Boolean) = TextView(this).apply {{
        text = value
        setTextSize(TypedValue.COMPLEX_UNIT_PX, resources.getDimension(size))
        setTextColor(color(colorRes))
        if (heading && boldHeadings) typeface = Typeface.DEFAULT_BOLD
    }}

    private fun rounded(colorRes: Int, radiusRes: Int) = GradientDrawable().apply {{
        setColor(color(colorRes))
        cornerRadius = resources.getDimension(radiusRes)
    }}

    private fun color(res: Int) = resources.getColor(res, theme)

    private fun px(dimen: Int) = resources.getDimensionPixelSize(dimen)
}}
"""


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
