"""Flutter starter project and release workflow.

The repository holds only Dart code at first. The workflow generates the Android
platform folder with `flutter create` when it is missing (so it always matches the
installed Flutter version), sets the application ID from the repository variable
AAF_APPLICATION_ID, builds, then signs the output with the app's own upload key.
Once a developer commits their own `android/` folder, the workflow leaves it alone.
"""

import json

from app.starters.common import HEADER, SIGNING_ENV, SIGNING_SETUP, VERIFY_AND_UPLOAD, identifier

LABEL = "Flutter"


def files(package_id: str, app_name: str = "Android App") -> dict[str, str]:
    name = identifier(app_name, lower=True)
    title = json.dumps(app_name)  # a valid Dart string literal
    return {
        "pubspec.yaml": f"""name: {name}
description: {json.dumps(app_name)}
publish_to: none
version: 1.0.0+1

environment:
  sdk: ^3.5.0

dependencies:
  flutter:
    sdk: flutter

flutter:
  uses-material-design: true
""",
        "lib/main.dart": f"""import 'package:flutter/material.dart';

void main() => runApp(const MyApp());

class MyApp extends StatelessWidget {{
  const MyApp({{super.key}});

  @override
  Widget build(BuildContext context) {{
    return MaterialApp(
      title: {title},
      theme: ThemeData(useMaterial3: true),
      home: const Scaffold(
        body: Center(
          child: Text('Your app is ready to customize.', style: TextStyle(fontSize: 20)),
        ),
      ),
    );
  }}
}}
""",
        ".gitignore": """.dart_tool/
.flutter-plugins
.flutter-plugins-dependencies
.packages
build/
dist/
*.jks
*.keystore
android/local.properties
android/key.properties
""",
    }


_PATCH_SCRIPT = r"""
            python3 - <<'PY'
          import os, pathlib, re
          from xml.sax.saxutils import quoteattr
          app_id = os.environ["AAF_APPLICATION_ID"]
          label = os.environ.get("AAF_APP_LABEL", "")
          for name in ("android/app/build.gradle.kts", "android/app/build.gradle"):
              path = pathlib.Path(name)
              if path.exists():
                  text = path.read_text()
                  text = re.sub(r'applicationId\s*=\s*"[^"]*"', f'applicationId = "{app_id}"', text)
                  text = re.sub(r'applicationId\s+"[^"]*"', f'applicationId "{app_id}"', text)
                  path.write_text(text)
          manifest = pathlib.Path("android/app/src/main/AndroidManifest.xml")
          if label and manifest.exists():
              text = manifest.read_text()
              text = re.sub(r'android:label="[^"]*"', lambda _: "android:label=" + quoteattr(label), text, count=1)
              manifest.write_text(text)
          PY
"""


def workflow() -> str:
    return HEADER + """      - uses: subosito/flutter-action@v2
        with:
          channel: stable
          cache: true
""" + SIGNING_SETUP + """      - name: Prepare Flutter Android project
        shell: bash
        run: |
          set -euo pipefail
          if [[ ! -d android ]]; then
            NAME="$(sed -n 's/^name: *//p' pubspec.yaml | head -n 1 | tr -d '\\r ')"
            flutter create . --platforms=android --project-name "$NAME" --org "${AAF_APPLICATION_ID%.*}"
""" + _PATCH_SCRIPT + """          fi
          flutter pub get
      - name: Build APK
        if: inputs.build_type == 'apk'
        run: flutter build apk --release
      - name: Build AAB
        if: inputs.build_type == 'aab'
        run: flutter build appbundle --release
      - name: Sign APK
        if: inputs.build_type == 'apk'
""" + SIGNING_ENV + """        shell: bash
        run: |
          set -euo pipefail
          APKSIGNER="$(find "$ANDROID_HOME/build-tools" -type f -name apksigner | sort -V | tail -n 1)"
          "$APKSIGNER" sign --ks "$AAF_SIGNING_STORE_FILE" --ks-key-alias "$AAF_SIGNING_KEY_ALIAS" \\
            --ks-pass env:AAF_SIGNING_STORE_PASSWORD --key-pass env:AAF_SIGNING_KEY_PASSWORD \\
            --out dist/app-release.apk build/app/outputs/flutter-apk/app-release.apk
      - name: Sign AAB
        if: inputs.build_type == 'aab'
""" + SIGNING_ENV + """        shell: bash
        run: |
          set -euo pipefail
          cp build/app/outputs/bundle/release/app-release.aab dist/app-release.aab
          # Remove any debug signature Flutter applied, then sign with the app's upload key.
          zip -q -d dist/app-release.aab 'META-INF/*.SF' 'META-INF/*.RSA' 'META-INF/*.DSA' 'META-INF/*.EC' 'META-INF/MANIFEST.MF' || true
          jarsigner -keystore "$AAF_SIGNING_STORE_FILE" -storepass:env AAF_SIGNING_STORE_PASSWORD \\
            -keypass:env AAF_SIGNING_KEY_PASSWORD -sigalg SHA256withRSA -digestalg SHA-256 \\
            dist/app-release.aab "$AAF_SIGNING_KEY_ALIAS"
""" + VERIFY_AND_UPLOAD
