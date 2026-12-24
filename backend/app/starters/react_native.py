"""React Native (Expo) starter project and release workflow.

The repository holds only JavaScript at first. When there is no `android/` folder, the
workflow writes the application ID and label from the repository variables into
app.json and runs `expo prebuild` to generate the native project, builds the release
with Gradle, then signs the output with the app's own upload key. Once a developer
commits their own `android/` folder, the workflow builds it as it is.
"""

import json
import re

from app.starters.common import (
    FACTORY_ANDROID_PATCH,
    NODE_SETUP,
    SIGNING_SETUP,
    VERIFY_AND_UPLOAD,
    header,
    sign_steps,
)
from app.starters.scaffold import factory_android_json, plan, screen_note

LABEL = "React Native (Expo)"

# Versions from the Expo SDK 58 blank template (create-expo-app --template blank).
EXPO_VERSION = "~58.1.4"
REACT_VERSION = "19.3.0"
REACT_NATIVE_VERSION = "0.88.2"
# The React Native Gradle plugin (Gradle 9) resolves its settings plugins reliably on JDK 21.
JAVA_VERSION = "21"


def _slug(app_name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", app_name.lower()).strip("-")[:60] or "android-app"


def files(package_id: str, app_name: str = "Android App", spec: dict | None = None) -> dict[str, str]:
    if spec is not None:
        return _spec_files(package_id, app_name, spec)
    return _legacy_files(package_id, app_name)


def _spec_files(package_id: str, app_name: str, spec: dict) -> dict[str, str]:
    p = plan(spec, "react_native")
    slug = _slug(app_name)
    modules = [pkg["name"] for pkg in p["packages"]]
    package = {
        "name": slug,
        "version": spec["release"]["version_name"],
        "main": "index.js",
        "private": True,
        "scripts": {"start": "expo start", "android": "expo run:android"},
        "dependencies": {"expo": EXPO_VERSION, "react": REACT_VERSION, "react-native": REACT_NATIVE_VERSION},
    }
    style = {"system": "automatic", "light_only": "light", "dark_only": "dark"}[p["theme_mode"]]
    app_config = {
        "expo": {
            "name": app_name,
            "slug": slug,
            "version": spec["release"]["version_name"],
            "orientation": "portrait",
            "userInterfaceStyle": style,
            "backgroundColor": (p["light"] or p["dark"])["background"],
            "android": {
                "package": package_id,
                "versionCode": spec["release"]["version_code"],
                "permissions": p["permissions"],
            },
        }
    }
    light = p["light"] or p["dark"]
    dark = p["dark"] or light
    t, shape = p["typography"], p["shape"]
    theme = {
        "light": light, "dark": dark, "mode": p["theme_mode"],
        "radius": {"small": shape["radius_small"], "medium": shape["radius_medium"], "large": shape["radius_large"]},
        "space": p["spacing"]["unit"], "touch": p["touch"],
        "text": t["sizes"], "headingWeight": str(t["weights"]["heading"]), "lineHeight": t["line_height"],
    }
    screens = [{"id": s["id"], "title": s["title"], "note": s["purpose"] + " " + screen_note(s)} for s in p["screens"]]
    return {
        "package.json": json.dumps(package, indent=2) + "\n",
        "app.json": json.dumps(app_config, indent=2, ensure_ascii=False) + "\n",
        # Expo modules from spec/TECH_STACK.md, installed at the SDK-matched version on first build.
        ".factory/android.json": factory_android_json(p, expo_install=modules),
        "index.js": """import { registerRootComponent } from 'expo';

import App from './App';

registerRootComponent(App);
""",
        "src/theme.js": "// Generated from spec/DESIGN_SYSTEM.md. Change the specification first.\n"
                        f"export const theme = {json.dumps(theme, indent=2)};\n",
        "src/screens.js": "// Screens from spec/APP_SPEC.md; each is a placeholder until its features are built.\n"
                          f"export const screens = {json.dumps(screens, indent=2, ensure_ascii=False)};\n"
                          f"export const topLevelCount = {len(p['top'])};\n",
        "App.js": _app_js(app_name, p["navigation"]),
        ".gitignore": """node_modules/
.expo/
dist/
android/
ios/
*.jks
*.keystore
npm-debug.*
""",
    }


def _app_js(app_name: str, nav: str) -> str:
    return f"""// Generated from spec/ for {json.dumps(app_name)[1:-1]}. Navigation: {nav} (spec/ARCHITECTURE.md ADR-03).
import {{ useState }} from 'react';
import {{ Pressable, SafeAreaView, ScrollView, StatusBar, StyleSheet, Text, View, useColorScheme }} from 'react-native';

import {{ screens, topLevelCount }} from './src/screens';
import {{ theme }} from './src/theme';

const NAVIGATION = '{nav}';

function usePalette() {{
  const scheme = useColorScheme();
  if (theme.mode === 'dark_only') return theme.dark;
  if (theme.mode === 'light_only') return theme.light;
  return scheme === 'dark' ? theme.dark : theme.light;
}}

function Placeholder({{ screen, c }}) {{
  return (
    <ScrollView contentContainerStyle={{{{ padding: theme.space * 2 }}}}>
      <View style={{{{ backgroundColor: c.surface, borderRadius: theme.radius.large, padding: theme.space * 2 }}}}>
        <Text accessibilityRole="header" style={{{{ color: c.on_surface, fontSize: theme.text.title, fontWeight: theme.headingWeight }}}}>{{screen.title}}</Text>
        <Text style={{{{ color: c.on_surface_muted, fontSize: theme.text.body, lineHeight: theme.text.body * theme.lineHeight, marginTop: theme.space }}}}>{{screen.note}}</Text>
      </View>
    </ScrollView>
  );
}}

function NavButton({{ label, active, onPress, c, wide }}) {{
  return (
    <Pressable accessibilityRole="button" accessibilityState={{{{ selected: active }}}} onPress={{onPress}}
      style={{{{ minHeight: theme.touch, justifyContent: 'center', paddingHorizontal: theme.space, flex: wide ? 0 : 1,
               backgroundColor: wide ? c.surface : 'transparent', borderRadius: wide ? theme.radius.medium : 0, marginBottom: wide ? theme.space : 0 }}}}>
      <Text style={{{{ color: active ? c.primary : c.on_surface, fontSize: theme.text.body, textAlign: wide ? 'left' : 'center' }}}}>{{label}}</Text>
    </Pressable>
  );
}}

export default function App() {{
  const c = usePalette();
  const [index, setIndex] = useState(NAVIGATION === 'home_list' ? -1 : 0);
  const [menuOpen, setMenuOpen] = useState(false);
  const top = screens.slice(0, topLevelCount);
  const current = index >= 0 ? screens[index] : null;

  return (
    <SafeAreaView style={{[styles.fill, {{ backgroundColor: c.background }}]}}>
      <StatusBar barStyle={{c === theme.dark ? 'light-content' : 'dark-content'}} backgroundColor={{c.background}} />
      <View style={{{{ flexDirection: 'row', alignItems: 'center', padding: theme.space * 2 }}}}>
        {{NAVIGATION === 'drawer' && <NavButton label="Menu" c={{c}} onPress={{() => setMenuOpen(!menuOpen)}} />}}
        {{NAVIGATION === 'home_list' && current && <NavButton label="Back" c={{c}} onPress={{() => setIndex(-1)}} />}}
        <Text style={{{{ color: c.on_background, fontSize: theme.text.headline, fontWeight: theme.headingWeight, flex: 4 }}}}>{{current ? current.title : {json.dumps(app_name)}}}</Text>
      </View>
      {{NAVIGATION === 'drawer' && menuOpen && (
        <View style={{{{ padding: theme.space }}}}>
          {{screens.map((s, i) => <NavButton key={{s.id}} wide label={{s.title}} active={{i === index}} c={{c}} onPress={{() => {{ setIndex(i); setMenuOpen(false); }}}} />)}}
        </View>
      )}}
      <View style={{styles.fill}}>
        {{current ? <Placeholder screen={{current}} c={{c}} /> : (
          <ScrollView contentContainerStyle={{{{ padding: theme.space * 2 }}}}>
            {{screens.map((s, i) => <NavButton key={{s.id}} wide label={{s.title}} c={{c}} onPress={{() => setIndex(i)}} />)}}
          </ScrollView>
        )}}
      </View>
      {{NAVIGATION === 'bottom_tabs' && (
        <View style={{{{ flexDirection: 'row', backgroundColor: c.surface, borderTopColor: c.outline, borderTopWidth: StyleSheet.hairlineWidth }}}}>
          {{top.map((s, i) => <NavButton key={{s.id}} label={{s.title}} active={{i === index}} c={{c}} onPress={{() => setIndex(i)}} />)}}
        </View>
      )}}
    </SafeAreaView>
  );
}}

const styles = StyleSheet.create({{ fill: {{ flex: 1 }} }});
"""


def _legacy_files(package_id: str, app_name: str) -> dict[str, str]:
    slug = _slug(app_name)
    package = {
        "name": slug,
        "version": "1.0.0",
        "main": "index.js",
        "private": True,
        "scripts": {"start": "expo start", "android": "expo run:android"},
        "dependencies": {
            "expo": EXPO_VERSION,
            "react": REACT_VERSION,
            "react-native": REACT_NATIVE_VERSION,
        },
    }
    app_config = {
        "expo": {
            "name": app_name,
            "slug": slug,
            "version": "1.0.0",
            "orientation": "portrait",
            "android": {"package": package_id, "versionCode": 1},
        }
    }
    return {
        "package.json": json.dumps(package, indent=2) + "\n",
        "app.json": json.dumps(app_config, indent=2, ensure_ascii=False) + "\n",
        "index.js": """import { registerRootComponent } from 'expo';

import App from './App';

registerRootComponent(App);
""",
        "App.js": f"""import {{ StyleSheet, Text, View }} from 'react-native';

export default function App() {{
  return (
    <View style={{styles.container}}>
      <Text style={{styles.title}}>{{{json.dumps(app_name)}}}</Text>
      <Text>Your app is ready to customize.</Text>
    </View>
  );
}}

const styles = StyleSheet.create({{
  container: {{ flex: 1, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center' }},
  title: {{ fontSize: 22, marginBottom: 8 }},
}});
""",
        ".gitignore": """node_modules/
.expo/
dist/
android/
ios/
*.jks
*.keystore
npm-debug.*
""",
    }


_PATCH_SCRIPT = r"""
            python3 - <<'PY'
          import json, os, pathlib
          path = pathlib.Path("app.json")
          config = json.loads(path.read_text(encoding="utf-8"))
          expo = config.setdefault("expo", {})
          expo.setdefault("android", {})["package"] = os.environ["AAF_APPLICATION_ID"]
          if os.environ.get("AAF_APP_LABEL"):
              expo["name"] = os.environ["AAF_APP_LABEL"]
          path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
          PY
"""


def workflow() -> str:
    return header(JAVA_VERSION) + NODE_SETUP + SIGNING_SETUP + """      - name: Prepare React Native Android project
        shell: bash
        run: |
          set -euo pipefail
          npm install --no-audit --no-fund
          if [[ -f .factory/android.json ]]; then
            MODULES="$(python3 -c 'import json; print(" ".join(json.load(open(".factory/android.json")).get("expo_install", [])))')"
            if [[ -n "$MODULES" ]]; then npx expo install $MODULES; fi
          fi
          if [[ ! -d android ]]; then
""" + _PATCH_SCRIPT + """            npx expo prebuild --platform android --no-install
            AAF_MANIFEST=android/app/src/main/AndroidManifest.xml
            AAF_GRADLE_FILES="android/gradle.properties"
""" + FACTORY_ANDROID_PATCH + """          fi
          chmod +x android/gradlew
      - name: Build APK
        if: inputs.build_type == 'apk'
        working-directory: android
        run: ./gradlew --no-daemon :app:assembleRelease
      - name: Build AAB
        if: inputs.build_type == 'aab'
        working-directory: android
        run: ./gradlew --no-daemon :app:bundleRelease
""" + sign_steps(
        "echo android/app/build/outputs/apk/release/app-release.apk",
        "android/app/build/outputs/bundle/release/app-release.aab",
    ) + VERIFY_AND_UPLOAD
