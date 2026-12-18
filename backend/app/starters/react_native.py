"""React Native (Expo) starter project and release workflow.

The repository holds only JavaScript at first. When there is no `android/` folder, the
workflow writes the application ID and label from the repository variables into
app.json and runs `expo prebuild` to generate the native project, builds the release
with Gradle, then signs the output with the app's own upload key. Once a developer
commits their own `android/` folder, the workflow builds it as it is.
"""

import json
import re

from app.starters.common import NODE_SETUP, SIGNING_SETUP, VERIFY_AND_UPLOAD, header, sign_steps

LABEL = "React Native (Expo)"

# Versions from the Expo SDK 58 blank template (create-expo-app --template blank).
EXPO_VERSION = "~58.1.4"
REACT_VERSION = "19.3.0"
REACT_NATIVE_VERSION = "0.88.2"
# The React Native Gradle plugin (Gradle 9) resolves its settings plugins reliably on JDK 21.
JAVA_VERSION = "21"


def _slug(app_name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", app_name.lower()).strip("-")[:60] or "android-app"


def files(package_id: str, app_name: str = "Android App") -> dict[str, str]:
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
          if [[ ! -d android ]]; then
""" + _PATCH_SCRIPT + """            npx expo prebuild --platform android --no-install
          fi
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
