"""Flutter starter project and release workflow.

The repository holds only Dart code at first. The workflow generates the Android
platform folder with `flutter create` when it is missing (so it always matches the
installed Flutter version), sets the application ID from the repository variable
AAF_APPLICATION_ID, builds, then signs the output with the app's own upload key.
Once a developer commits their own `android/` folder, the workflow leaves it alone.
"""

import json

from app.starters.common import (
    FACTORY_ANDROID_PATCH,
    HEADER,
    SIGNING_SETUP,
    VERIFY_AND_UPLOAD,
    Look,
    identifier,
    sign_steps,
)
from app.starters.scaffold import factory_android_json, plan, screen_note

LABEL = "Flutter"


def files(package_id: str, app_name: str = "Android App", look: Look = Look(),
          spec: dict | None = None) -> dict[str, str]:
    if spec is not None:
        return _spec_files(package_id, app_name, spec)
    return _legacy_files(package_id, app_name, look)


def _legacy_files(package_id: str, app_name: str, look: Look) -> dict[str, str]:
    name = identifier(app_name, lower=True)
    widget = identifier(app_name, lower=False) + "Root"
    title = json.dumps(app_name).replace("$", "\\$")  # a valid Dart string literal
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

void main() => runApp(const {widget}());

class {widget} extends StatelessWidget {{
  const {widget}({{super.key}});

  @override
  Widget build(BuildContext context) {{
    return MaterialApp(
      title: {title},
      home: const Scaffold(
        backgroundColor: Color(0xFF{look.background[1:]}),
        body: Center(
          child: Text({title}, style: TextStyle(fontSize: 20, color: Color(0xFF{look.primary[1:]}))),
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


def _dart_color(hex_value: str) -> str:
    return "Color(0xFF" + hex_value.lstrip("#").upper() + ")"


def _scheme(palette: dict, brightness: str) -> str:
    return f"""ColorScheme(
    brightness: Brightness.{brightness},
    primary: {_dart_color(palette["primary"])},
    onPrimary: {_dart_color(palette["on_primary"])},
    secondary: {_dart_color(palette["secondary"])},
    onSecondary: {_dart_color(palette["on_secondary"])},
    error: {_dart_color(palette["error"])},
    onError: {_dart_color(palette["on_error"])},
    surface: {_dart_color(palette["surface"])},
    onSurface: {_dart_color(palette["on_surface"])},
    surfaceContainerHighest: {_dart_color(palette["surface_variant"])},
    onSurfaceVariant: {_dart_color(palette["on_surface_muted"])},
    outline: {_dart_color(palette["outline"])},
  )"""


def _spec_files(package_id: str, app_name: str, spec: dict) -> dict[str, str]:
    p = plan(spec, "flutter")
    name = identifier(app_name, lower=True)
    t, shape = p["typography"], p["shape"]
    deps = []
    for pkg in p["packages"]:
        if pkg["version"] == "sdk":
            deps.append(f"  {pkg['name']}:\n    sdk: flutter  # {pkg['dependency']} in spec/TECH_STACK.md")
        else:
            deps.append(f"  {pkg['name']}: {pkg['version']}  # {pkg['dependency']} in spec/TECH_STACK.md")
    light = p["light"] or p["dark"]
    dark = p["dark"]
    mode = {"system": "ThemeMode.system", "light_only": "ThemeMode.light", "dark_only": "ThemeMode.dark"}[p["theme_mode"]]
    heading = {400: "w400", 500: "w500", 600: "w600", 700: "w700", 800: "w800"}[t["weights"]["heading"]]
    screens = ",\n".join(
        f"  ScreenInfo({json.dumps(s['id'])}, {json.dumps(s['title'])}, {json.dumps(s['purpose'] + ' ' + screen_note(s))})"
        for s in p["screens"])
    top = len(p["top"])
    return {
        "pubspec.yaml": f"""name: {name}
description: {json.dumps(spec["app"]["purpose"][:180])}
publish_to: none
version: {spec["release"]["version_name"]}+{spec["release"]["version_code"]}

environment:
  sdk: ^3.5.0

# One entry per need in spec/TECH_STACK.md; nothing else.
dependencies:
  flutter:
    sdk: flutter
""" + ("\n".join(deps) + "\n" if deps else "") + """
flutter:
  uses-material-design: true
""",
        ".factory/android.json": factory_android_json(p),
        "lib/theme/tokens.dart": f"""// Generated from spec/DESIGN_SYSTEM.md for {app_name}. Change the specification first.
import 'package:flutter/material.dart';

class AppTokens {{
  static const double radiusSmall = {shape["radius_small"]};
  static const double radiusMedium = {shape["radius_medium"]};
  static const double radiusLarge = {shape["radius_large"]};
  static const double space = {p["spacing"]["unit"]};
  static const double touchTarget = {p["touch"]};
  static const ThemeMode themeMode = {mode};

  static const ColorScheme light = {_scheme(light, "light")};
""" + (f"""
  static const ColorScheme dark = {_scheme(dark, "dark")};
""" if dark else "") + f"""
  static const Color background = {_dart_color(light["background"])};

  static ThemeData theme(ColorScheme scheme) {{
    return ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: scheme.brightness == Brightness.light ? background : {_dart_color((dark or light)["background"])},
      textTheme: const TextTheme(
        displaySmall: TextStyle(fontSize: {t["sizes"]["display"]}, fontWeight: FontWeight.{heading}),
        headlineSmall: TextStyle(fontSize: {t["sizes"]["headline"]}, fontWeight: FontWeight.{heading}),
        titleMedium: TextStyle(fontSize: {t["sizes"]["title"]}, fontWeight: FontWeight.{heading}),
        bodyLarge: TextStyle(fontSize: {t["sizes"]["body"]}, height: {t["line_height"]}),
        bodyMedium: TextStyle(fontSize: {t["sizes"]["body"]}, height: {t["line_height"]}),
        labelSmall: TextStyle(fontSize: {t["sizes"]["caption"]}),
      ),
      cardTheme: CardThemeData(
        elevation: {0 if spec["design"]["elevation"] == "flat" else 1 if spec["design"]["elevation"] == "soft" else 3},
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(radiusLarge)),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          minimumSize: const Size(touchTarget, touchTarget),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(radiusMedium)),
        ),
      ),
    );
  }}
}}
""",
        "lib/screens.dart": f"""// Screens from spec/APP_SPEC.md. Each is a placeholder until its features are built.
import 'package:flutter/material.dart';

import 'theme/tokens.dart';

class ScreenInfo {{
  const ScreenInfo(this.id, this.title, this.note);
  final String id;
  final String title;
  final String note;
}}

const List<ScreenInfo> screens = [
{screens},
];

const int topLevelCount = {top};

class PlaceholderScreen extends StatelessWidget {{
  const PlaceholderScreen({{super.key, required this.info}});
  final ScreenInfo info;

  @override
  Widget build(BuildContext context) {{
    final text = Theme.of(context).textTheme;
    return ListView(
      padding: const EdgeInsets.all(AppTokens.space * 2),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(AppTokens.space * 2),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(info.title, style: text.titleMedium),
                const SizedBox(height: AppTokens.space),
                Text(info.note, style: text.bodyMedium),
              ],
            ),
          ),
        ),
      ],
    );
  }}
}}
""",
        "lib/main.dart": _flutter_main(app_name, p, bool(dark)),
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


def _flutter_main(app_name: str, p: dict, has_dark: bool) -> str:
    nav = p["navigation"]
    dark = "\n      darkTheme: AppTokens.theme(AppTokens.dark)," if has_dark else ""
    if nav == "bottom_tabs":
        shell = """class AppShell extends StatefulWidget {
  const AppShell({super.key});

  @override
  State<AppShell> createState() => _AppShellState();
}

class _AppShellState extends State<AppShell> {
  int index = 0;

  @override
  Widget build(BuildContext context) {
    final top = screens.take(topLevelCount).toList();
    return Scaffold(
      appBar: AppBar(title: Text(top[index].title)),
      body: PlaceholderScreen(info: top[index]),
      bottomNavigationBar: NavigationBar(
        selectedIndex: index,
        onDestinationSelected: (value) => setState(() => index = value),
        destinations: [
          for (final screen in top)
            NavigationDestination(icon: const Icon(Icons.circle_outlined), selectedIcon: const Icon(Icons.circle), label: screen.title),
        ],
      ),
    );
  }
}
"""
    elif nav == "drawer":
        shell = """class AppShell extends StatefulWidget {
  const AppShell({super.key});

  @override
  State<AppShell> createState() => _AppShellState();
}

class _AppShellState extends State<AppShell> {
  int index = 0;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(screens[index].title)),
      drawer: NavigationDrawer(
        selectedIndex: index,
        onDestinationSelected: (value) {
          setState(() => index = value);
          Navigator.of(context).pop();
        },
        children: [
          for (final screen in screens)
            NavigationDrawerDestination(icon: const Icon(Icons.circle_outlined), label: Text(screen.title)),
        ],
      ),
      body: PlaceholderScreen(info: screens[index]),
    );
  }
}
"""
    elif nav == "home_list":
        shell = f"""class AppShell extends StatelessWidget {{
  const AppShell({{super.key}});

  @override
  Widget build(BuildContext context) {{
    return Scaffold(
      appBar: AppBar(title: Text({json.dumps(app_name)})),
      body: ListView.separated(
        padding: const EdgeInsets.all(AppTokens.space * 2),
        itemCount: screens.length,
        separatorBuilder: (_, __) => const SizedBox(height: AppTokens.space),
        itemBuilder: (context, i) => Card(
          child: ListTile(
            minVerticalPadding: AppTokens.space,
            title: Text(screens[i].title, style: Theme.of(context).textTheme.titleMedium),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(
              builder: (_) => Scaffold(appBar: AppBar(title: Text(screens[i].title)), body: PlaceholderScreen(info: screens[i])),
            )),
          ),
        ),
      ),
    );
  }}
}}
"""
    else:
        shell = """class AppShell extends StatelessWidget {
  const AppShell({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(appBar: AppBar(title: Text(screens.first.title)), body: PlaceholderScreen(info: screens.first));
  }
}
"""
    return f"""// Generated from spec/ for {app_name}. Navigation: {nav} (spec/ARCHITECTURE.md ADR-03).
import 'package:flutter/material.dart';

import 'screens.dart';
import 'theme/tokens.dart';

void main() => runApp(const App());

class App extends StatelessWidget {{
  const App({{super.key}});

  @override
  Widget build(BuildContext context) {{
    return MaterialApp(
      title: {json.dumps(app_name)},
      theme: AppTokens.theme(AppTokens.light),{dark}
      themeMode: AppTokens.themeMode,
      home: const AppShell(),
    );
  }}
}}

{shell}"""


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
""" + _PATCH_SCRIPT + """            AAF_MANIFEST=android/app/src/main/AndroidManifest.xml
            AAF_GRADLE_FILES="android/app/build.gradle.kts android/app/build.gradle"
""" + FACTORY_ANDROID_PATCH + """            if [[ -f .factory/android.json ]]; then
              # Android's release lint crashes on some plugin sources (a lint tool bug, e.g. on
              # image_picker_android), which would fail the build; run lint during development instead.
              for f in android/app/build.gradle.kts android/app/build.gradle; do
                if [[ -f "$f" ]]; then printf '\\nandroid {\\n    lint {\\n        checkReleaseBuilds = false\\n    }\\n}\\n' >> "$f"; fi
              done
            fi
          fi
          flutter pub get
      - name: Build APK
        if: inputs.build_type == 'apk'
        run: flutter build apk --release
      - name: Build AAB
        if: inputs.build_type == 'aab'
        run: flutter build appbundle --release
""" + sign_steps(
    "echo build/app/outputs/flutter-apk/app-release.apk",
    "build/app/outputs/bundle/release/app-release.aab",
) + VERIFY_AND_UPLOAD
