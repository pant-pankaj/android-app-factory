"""Ionic / Capacitor starter project and release workflow.

The repository holds a web app in `www/` at first (any framework that builds into the
`webDir` works; `npm run build` runs when package.json defines it). When there is no
`android/` folder, the workflow writes the application ID and label from the repository
variables into capacitor.config.json and runs `cap add android`. Each build copies the
web assets in with `cap sync`, builds with Gradle, then signs with the app's own key.
"""

import html
import json
import re

from app.starters.common import (
    NODE_SETUP,
    SIGNING_SETUP,
    VERIFY_AND_UPLOAD,
    Look,
    header,
    sign_steps,
)

LABEL = "Ionic / Capacitor"
CAPACITOR_VERSION = "^9.2.0"
# Capacitor's Android project needs JDK 21.
JAVA_VERSION = "21"


def files(package_id: str, app_name: str = "Android App", look: Look = Look()) -> dict[str, str]:
    slug = re.sub(r"[^a-z0-9]+", "-", app_name.lower()).strip("-")[:60] or "android-app"
    package = {
        "name": slug,
        "version": "1.0.0",
        "private": True,
        "scripts": {"sync": "cap sync android"},
        "dependencies": {"@capacitor/android": CAPACITOR_VERSION, "@capacitor/core": CAPACITOR_VERSION},
        "devDependencies": {"@capacitor/cli": CAPACITOR_VERSION},
    }
    config = {"appId": package_id, "appName": app_name, "webDir": "www"}
    title = html.escape(app_name)
    return {
        "package.json": json.dumps(package, indent=2) + "\n",
        "capacitor.config.json": json.dumps(config, indent=2, ensure_ascii=False) + "\n",
        "www/index.html": f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <title>{title}</title>
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 0; min-height: 100vh;
           display: flex; flex-direction: column; align-items: center; justify-content: center;
           color: {look.primary}; background: {look.background}; }}
  </style>
</head>
<body>
  <h1>{title}</h1>
</body>
</html>
""",
        ".gitignore": """node_modules/
dist/
*.jks
*.keystore
android/local.properties
android/app/build/
android/build/
android/.gradle/
""",
    }


_PATCH_SCRIPT = r"""
            python3 - <<'PY'
          import json, os, pathlib
          path = pathlib.Path("capacitor.config.json")
          config = json.loads(path.read_text(encoding="utf-8"))
          config["appId"] = os.environ["AAF_APPLICATION_ID"]
          if os.environ.get("AAF_APP_LABEL"):
              config["appName"] = os.environ["AAF_APP_LABEL"]
          path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
          PY
"""


def workflow() -> str:
    return header(JAVA_VERSION) + NODE_SETUP + SIGNING_SETUP + """      - name: Prepare Capacitor Android project
        shell: bash
        run: |
          set -euo pipefail
          npm install --no-audit --no-fund
          npm run build --if-present
          if [[ ! -d android ]]; then
""" + _PATCH_SCRIPT + """            npx cap add android
          fi
          npx cap sync android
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
        "find android/app/build/outputs/apk/release -name '*.apk' | head -n 1",
        "android/app/build/outputs/bundle/release/app-release.aab",
    ) + VERIFY_AND_UPLOAD
