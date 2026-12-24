"""Native Android (Gradle, Java) project generator and release workflow.

With a specification, the project gets that app's theme (colours, type sizes, radii and
spacing from DESIGN_SYSTEM.md), one placeholder per screen in the navigation the
architecture chose, only the dependencies in its TECH_STACK.md, and exactly the
permissions in its SECURITY_PRIVACY.md register.
"""

from app.starters.scaffold import android_string, ident, java_string, plan, screen_note

LABEL = "Native Android (Java)"


def files(package_id: str, app_name: str = "Android App", spec: dict | None = None) -> dict[str, str]:
    if spec is not None:
        return _spec_files(package_id, app_name, spec)
    return _legacy_files(package_id, app_name)


def _legacy_files(package_id: str, app_name: str) -> dict[str, str]:
    return {
        "settings.gradle.kts": """pluginManagement {
    repositories { google(); mavenCentral(); gradlePluginPortal() }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories { google(); mavenCentral() }
}
rootProject.name = "AndroidApp"
include(":app")
""",
        "build.gradle.kts": """plugins {
    id("com.android.application") version "8.7.3" apply false
}
""",
        "gradle.properties": """org.gradle.jvmargs=-Xmx2g -Dfile.encoding=UTF-8
android.useAndroidX=true
""",
        "app/build.gradle.kts": f"""plugins {{ id("com.android.application") }}

android {{
    namespace = "{package_id}"
    compileSdk = 35

    defaultConfig {{
        applicationId = "{package_id}"
        minSdk = 23
        targetSdk = 35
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
    <application android:theme="@android:style/Theme.Material.Light.NoActionBar"
        android:label="Android App" android:allowBackup="false" android:supportsRtl="true">
        <activity android:name=".MainActivity" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
""",
        "app/src/main/java/" + package_id.replace(".", "/") + "/MainActivity.java": f"""package {package_id};

import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;
import android.view.Gravity;

public class MainActivity extends Activity {{
    @Override
    protected void onCreate(Bundle savedInstanceState) {{
        super.onCreate(savedInstanceState);
        TextView label = new TextView(this);
        label.setText("Your Android app is ready to customize.");
        label.setTextSize(20);
        label.setGravity(Gravity.CENTER);
        setContentView(label);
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
    path = "app/src/main/java/" + package_id.replace(".", "/")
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
        "build.gradle.kts": """plugins {
    id("com.android.application") version "8.7.3" apply false
}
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

    compileOptions {{
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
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
    out[f"{path}/MainActivity.java"] = _main_activity(package_id, p, t)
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
    keys = ", ".join(java_string(s["key"]) for s in p["screens"])
    titles = ", ".join(f"R.string.screen_{s['key']}" for s in p["screens"])
    notes = ", ".join(java_string(s["purpose"] + " " + screen_note(s)) for s in p["screens"])
    top = len(p["top"])
    bold = "true" if t["weights"]["heading"] >= 600 else "false"
    nav = p["navigation"]
    return f"""package {package_id};

import android.app.Activity;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/**
 * Generated from spec/ for this app. Navigation: {nav} (spec/ARCHITECTURE.md ADR-03).
 * Colours, sizes and radii come from res/values (spec/DESIGN_SYSTEM.md).
 * Each screen is a labelled placeholder until its features are built.
 */
public class MainActivity extends Activity {{
    private static final String NAVIGATION = "{nav}";
    private static final String[] SCREEN_KEYS = {{ {keys} }};
    private static final int[] SCREEN_TITLES = {{ {titles} }};
    private static final String[] SCREEN_NOTES = {{ {notes} }};
    private static final int TOP_LEVEL = {top};
    private static final boolean BOLD_HEADINGS = {bold};

    private FrameLayout content;
    private LinearLayout tabs;
    private LinearLayout drawer;
    private int current = -1;

    @Override
    protected void onCreate(Bundle savedInstanceState) {{
        super.onCreate(savedInstanceState);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(color(R.color.background));

        LinearLayout bar = new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(px(R.dimen.space_large), px(R.dimen.space_unit), px(R.dimen.space_large), px(R.dimen.space_unit));
        if (NAVIGATION.equals("drawer")) {{
            Button menu = navButton("\\u2630", false);
            menu.setContentDescription("Menu");
            menu.setOnClickListener(v -> drawer.setVisibility(drawer.getVisibility() == View.VISIBLE ? View.GONE : View.VISIBLE));
            bar.addView(menu);
        }}
        TextView title = text(getString(R.string.app_name), R.dimen.text_headline, R.color.on_background, true);
        bar.addView(title);
        root.addView(bar);

        FrameLayout body = new FrameLayout(this);
        content = new FrameLayout(this);
        body.addView(content);
        if (NAVIGATION.equals("drawer")) {{
            drawer = new LinearLayout(this);
            drawer.setOrientation(LinearLayout.VERTICAL);
            drawer.setBackground(rounded(R.color.surface, R.dimen.radius_large));
            drawer.setPadding(px(R.dimen.space_unit), px(R.dimen.space_unit), px(R.dimen.space_unit), px(R.dimen.space_unit));
            for (int i = 0; i < SCREEN_KEYS.length; i++) {{
                final int index = i;
                Button item = navButton(getString(SCREEN_TITLES[i]), false);
                item.setOnClickListener(v -> {{ show(index); drawer.setVisibility(View.GONE); }});
                drawer.addView(item);
            }}
            drawer.setVisibility(View.GONE);
            body.addView(drawer, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT));
        }}
        root.addView(body, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        if (NAVIGATION.equals("bottom_tabs")) {{
            tabs = new LinearLayout(this);
            tabs.setBackgroundColor(color(R.color.surface));
            for (int i = 0; i < TOP_LEVEL; i++) {{
                final int index = i;
                Button tab = navButton(getString(SCREEN_TITLES[i]), false);
                tab.setOnClickListener(v -> show(index));
                tabs.addView(tab, new LinearLayout.LayoutParams(0, px(R.dimen.touch_target), 1f));
            }}
            root.addView(tabs);
        }}
        setContentView(root);
        if (NAVIGATION.equals("home_list")) {{
            showHome();
        }} else {{
            show(0);
        }}
    }}

    private void showHome() {{
        current = -1;
        LinearLayout list = column();
        for (int i = 0; i < SCREEN_KEYS.length; i++) {{
            final int index = i;
            Button row = navButton(getString(SCREEN_TITLES[i]), false);
            row.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
            row.setBackground(rounded(R.color.surface, R.dimen.radius_medium));
            row.setOnClickListener(v -> show(index));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, px(R.dimen.touch_target));
            lp.bottomMargin = px(R.dimen.space_unit);
            list.addView(row, lp);
        }}
        setScreen(list);
    }}

    private void show(int index) {{
        current = index;
        LinearLayout card = column();
        card.setBackground(rounded(R.color.surface, R.dimen.radius_large));
        card.addView(text(getString(SCREEN_TITLES[index]), R.dimen.text_title, R.color.on_surface, true));
        TextView note = text(SCREEN_NOTES[index], R.dimen.text_body, R.color.on_surface_muted, false);
        note.setPadding(0, px(R.dimen.space_unit), 0, 0);
        card.addView(note);
        LinearLayout wrap = column();
        wrap.addView(card);
        setScreen(wrap);
        if (tabs != null) {{
            for (int i = 0; i < tabs.getChildCount(); i++) {{
                ((Button) tabs.getChildAt(i)).setTextColor(color(i == index ? R.color.primary : R.color.on_surface_muted));
            }}
        }}
    }}

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {{
        if (NAVIGATION.equals("home_list") && current >= 0) {{
            showHome();
        }} else {{
            super.onBackPressed();
        }}
    }}

    private void setScreen(View view) {{
        ScrollView scroll = new ScrollView(this);
        scroll.addView(view);
        content.removeAllViews();
        content.addView(scroll);
    }}

    private LinearLayout column() {{
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        int pad = px(R.dimen.space_large);
        column.setPadding(pad, pad, pad, pad);
        return column;
    }}

    private Button navButton(String label, boolean selected) {{
        Button button = new Button(this);
        button.setText(label);
        button.setAllCaps(false);
        button.setMinHeight(px(R.dimen.touch_target));
        button.setTextSize(TypedValue.COMPLEX_UNIT_PX, getResources().getDimension(R.dimen.text_body));
        button.setTextColor(color(selected ? R.color.primary : R.color.on_surface));
        button.setBackgroundColor(0);
        return button;
    }}

    private TextView text(String value, int size, int colorRes, boolean heading) {{
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(TypedValue.COMPLEX_UNIT_PX, getResources().getDimension(size));
        view.setTextColor(color(colorRes));
        if (heading && BOLD_HEADINGS) view.setTypeface(Typeface.DEFAULT_BOLD);
        return view;
    }}

    private GradientDrawable rounded(int colorRes, int radiusRes) {{
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(color(colorRes));
        shape.setCornerRadius(getResources().getDimension(radiusRes));
        return shape;
    }}

    private int color(int res) {{
        return getResources().getColor(res, getTheme());
    }}

    private int px(int dimen) {{
        return getResources().getDimensionPixelSize(dimen);
    }}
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
          sdkmanager "platforms;android-35" "build-tools;35.0.0"
      - uses: gradle/actions/setup-gradle@v4
        with:
          gradle-version: '8.9'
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
          gradle --no-daemon :app:assembleRelease
      - name: Build AAB
        if: inputs.build_type == 'aab'
        env:
          AAF_SIGNING_STORE_PASSWORD: ${{ secrets.AAF_SIGNING_STORE_PASSWORD }}
          AAF_SIGNING_KEY_ALIAS: ${{ secrets.AAF_SIGNING_KEY_ALIAS }}
          AAF_SIGNING_KEY_PASSWORD: ${{ secrets.AAF_SIGNING_KEY_PASSWORD }}
        run: |
          gradle --no-daemon :app:bundleRelease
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
