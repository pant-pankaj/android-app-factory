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
    FACTORY_ANDROID_PATCH,
    NODE_SETUP,
    SIGNING_SETUP,
    VERIFY_AND_UPLOAD,
    Look,
    header,
    sign_steps,
)
from app.starters.scaffold import factory_android_json, plan, screen_note

LABEL = "Ionic / Capacitor"
CAPACITOR_VERSION = "^9.2.0"
# Capacitor's Android project needs JDK 21.
JAVA_VERSION = "21"


def files(package_id: str, app_name: str = "Android App", look: Look = Look(),
          spec: dict | None = None) -> dict[str, str]:
    if spec is not None:
        return _spec_files(package_id, app_name, spec)
    return _legacy_files(package_id, app_name, look)


def _css_vars(palette: dict) -> str:
    return "\n".join(f"  --{k.replace('_', '-')}: {v};" for k, v in palette.items())


def _spec_files(package_id: str, app_name: str, spec: dict) -> dict[str, str]:
    p = plan(spec, "capacitor")
    slug = re.sub(r"[^a-z0-9]+", "-", app_name.lower()).strip("-")[:60] or "android-app"
    package = {
        "name": slug,
        "version": spec["release"]["version_name"],
        "private": True,
        "scripts": {"sync": "cap sync android"},
        "dependencies": {"@capacitor/android": CAPACITOR_VERSION, "@capacitor/core": CAPACITOR_VERSION},
        "devDependencies": {"@capacitor/cli": CAPACITOR_VERSION},
    }
    config = {"appId": package_id, "appName": app_name, "webDir": "www"}
    plugins = [pkg["name"] for pkg in p["packages"]]
    t, shape = p["typography"], p["shape"]
    light = p["light"] or p["dark"]
    dark_block = ""
    if p["theme_mode"] == "dark_only":
        light = p["dark"]
    elif p["theme_mode"] == "system" and p["dark"]:
        dark_block = f"""
@media (prefers-color-scheme: dark) {{
  :root {{
{_css_vars(p["dark"])}
  }}
}}
"""
    tokens = f"""/* Generated from spec/DESIGN_SYSTEM.md for {app_name}. Change the specification first. */
:root {{
{_css_vars(light)}
  --radius-small: {shape["radius_small"]}px;
  --radius-medium: {shape["radius_medium"]}px;
  --radius-large: {shape["radius_large"]}px;
  --space: {p["spacing"]["unit"]}px;
  --touch: {p["touch"]}px;
  --text-caption: {t["sizes"]["caption"]}px;
  --text-body: {t["sizes"]["body"]}px;
  --text-title: {t["sizes"]["title"]}px;
  --text-headline: {t["sizes"]["headline"]}px;
  --heading-weight: {t["weights"]["heading"]};
  --line-height: {t["line_height"]};
}}
{dark_block}"""
    screens = [{"id": s["id"], "key": s["key"], "title": s["title"], "note": s["purpose"] + " " + screen_note(s)} for s in p["screens"]]
    title = html.escape(app_name)
    return {
        "package.json": json.dumps(package, indent=2) + "\n",
        "capacitor.config.json": json.dumps(config, indent=2, ensure_ascii=False) + "\n",
        # Plugins from spec/TECH_STACK.md, installed on first build; commit the lock file after.
        ".factory/android.json": factory_android_json(p, npm_install=plugins),
        "www/tokens.css": tokens,
        "www/app.css": """body { margin: 0; font-family: system-ui, sans-serif; font-size: var(--text-body); line-height: var(--line-height);
       background: var(--background); color: var(--on-background); min-height: 100vh; display: flex; flex-direction: column; }
header { display: flex; align-items: center; gap: var(--space); padding: calc(var(--space) * 2); }
header h1 { font-size: var(--text-headline); font-weight: var(--heading-weight); margin: 0; }
main { flex: 1; padding: calc(var(--space) * 2); }
.card { background: var(--surface); color: var(--on-surface); border-radius: var(--radius-large); padding: calc(var(--space) * 2); }
.card h2 { font-size: var(--text-title); font-weight: var(--heading-weight); margin: 0 0 var(--space); }
.card p { color: var(--on-surface-muted); margin: 0; }
button { min-height: var(--touch); font: inherit; color: var(--on-surface); background: transparent; border: 0; cursor: pointer; }
button[aria-current="page"] { color: var(--primary); font-weight: var(--heading-weight); }
nav.tabs { display: flex; background: var(--surface); border-top: 1px solid var(--outline); }
nav.tabs button { flex: 1; }
nav.drawer, nav.home { display: flex; flex-direction: column; gap: var(--space); padding: var(--space); }
nav.drawer button, nav.home button { text-align: left; padding: 0 calc(var(--space) * 2); background: var(--surface); border-radius: var(--radius-medium); }
[hidden] { display: none !important; }
""",
        "www/index.html": f"""<!DOCTYPE html>
<html lang="{p["languages"][0]}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <title>{title}</title>
  <link rel="stylesheet" href="tokens.css">
  <link rel="stylesheet" href="app.css">
</head>
<body data-navigation="{p["navigation"]}">
  <header>
    <button id="menu" type="button" aria-label="Menu" hidden>&#9776;</button>
    <button id="back" type="button" aria-label="Back" hidden>&larr;</button>
    <h1 id="title">{title}</h1>
  </header>
  <nav id="drawer" class="drawer" hidden></nav>
  <main id="content"></main>
  <nav id="tabs" class="tabs" hidden></nav>
  <script src="screens.js"></script>
  <script src="app.js"></script>
</body>
</html>
""",
        "www/screens.js": "// Screens from spec/APP_SPEC.md; each is a placeholder until its features are built.\n"
                          f"window.APP_SCREENS = {json.dumps(screens, indent=2, ensure_ascii=False)};\n"
                          f"window.APP_TOP_LEVEL = {len(p['top'])};\n"
                          f"window.APP_NAME = {json.dumps(app_name, ensure_ascii=False)};\n",
        "www/app.js": """// Generated from spec/. Navigation pattern: spec/ARCHITECTURE.md ADR-03.
(function () {
  const screens = window.APP_SCREENS;
  const nav = document.body.dataset.navigation;
  const $ = (id) => document.getElementById(id);
  const button = (label, onClick) => { const b = document.createElement('button'); b.type = 'button'; b.textContent = label; b.addEventListener('click', onClick); return b; };

  function render() {
    const key = location.hash.slice(1);
    const index = screens.findIndex((s) => s.key === key);
    const content = $('content');
    content.replaceChildren();
    if (index < 0 && nav === 'home_list') {
      $('title').textContent = window.APP_NAME;
      $('back').hidden = true;
      const list = document.createElement('nav');
      list.className = 'home';
      screens.forEach((s) => list.append(button(s.title, () => { location.hash = s.key; })));
      content.append(list);
      return;
    }
    const screen = screens[Math.max(index, 0)];
    $('title').textContent = screen.title;
    $('back').hidden = nav !== 'home_list';
    const card = document.createElement('section');
    card.className = 'card';
    const h2 = document.createElement('h2');
    h2.textContent = screen.title;
    const p = document.createElement('p');
    p.textContent = screen.note;
    card.append(h2, p);
    content.append(card);
    document.querySelectorAll('nav button[data-key]').forEach((b) => {
      if (b.dataset.key === screen.key) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
    });
  }

  if (nav === 'bottom_tabs') {
    $('tabs').hidden = false;
    screens.slice(0, window.APP_TOP_LEVEL).forEach((s) => {
      const b = button(s.title, () => { location.hash = s.key; });
      b.dataset.key = s.key;
      $('tabs').append(b);
    });
  } else if (nav === 'drawer') {
    $('menu').hidden = false;
    $('menu').addEventListener('click', () => { $('drawer').hidden = !$('drawer').hidden; });
    screens.forEach((s) => {
      const b = button(s.title, () => { location.hash = s.key; $('drawer').hidden = true; });
      b.dataset.key = s.key;
      $('drawer').append(b);
    });
  }
  $('back').addEventListener('click', () => { location.hash = ''; });
  window.addEventListener('hashchange', render);
  render();
})();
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


def _legacy_files(package_id: str, app_name: str, look: Look) -> dict[str, str]:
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
          if [[ -f .factory/android.json ]]; then
            PLUGINS="$(python3 -c 'import json; print(" ".join(json.load(open(".factory/android.json")).get("npm_install", [])))')"
            if [[ -n "$PLUGINS" ]]; then npm install --no-audit --no-fund $PLUGINS; fi
          fi
          npm run build --if-present
          if [[ ! -d android ]]; then
""" + _PATCH_SCRIPT + """            npx cap add android
            AAF_MANIFEST=android/app/src/main/AndroidManifest.xml
            AAF_GRADLE_FILES="android/variables.gradle"
""" + FACTORY_ANDROID_PATCH + """          fi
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
