"""Render one app's specification as eight linked Markdown files (plus spec.json).

IDs are stable within an app and each lives in one file:
F (features), R (roles), J (journeys), S (screens) in APP_SPEC.md; ADR in
ARCHITECTURE.md; D (dependencies) in TECH_STACK.md; E (entities) in DATA_AND_API.md;
P (permissions) in SECURITY_PRIVACY.md; T (tests) in TEST_PLAN.md. Every mention of an
ID links to the file that defines it, so the eight files read as one specification.
"""

from __future__ import annotations

import json

DOCUMENTS = [
    ("APP_SPEC.md", "Product specification"),
    ("DESIGN_SYSTEM.md", "Design system"),
    ("ARCHITECTURE.md", "Architecture"),
    ("TECH_STACK.md", "Technology stack"),
    ("DATA_AND_API.md", "Data and API"),
    ("SECURITY_PRIVACY.md", "Security and privacy"),
    ("TEST_PLAN.md", "Test plan"),
    ("RELEASE.md", "Release"),
]
FILENAMES = [name for name, _ in DOCUMENTS]
HOME = {"F": "APP_SPEC.md", "R": "APP_SPEC.md", "J": "APP_SPEC.md", "S": "APP_SPEC.md",
        "ADR": "ARCHITECTURE.md", "D": "TECH_STACK.md", "E": "DATA_AND_API.md",
        "P": "SECURITY_PRIVACY.md", "T": "TEST_PLAN.md"}

THEME_FILES = {
    "native": "app/src/main/res/values/colors.xml, values/dimens.xml, values/themes.xml (+ values-night)",
    "flutter": "lib/theme/tokens.dart",
    "react_native": "src/theme.js",
    "maui": "Theme/Tokens.cs",
    "capacitor": "www/tokens.css",
}


def ref(item_id: str) -> str:
    prefix = item_id.split("-", 1)[0]
    return f"[{item_id}]({HOME[prefix]}#{item_id.lower()})"


def refs(ids: list[str]) -> str:
    return ", ".join(ref(i) for i in ids) if ids else "—"


def anchor(item_id: str) -> str:
    return f'<a id="{item_id.lower()}"></a>'


def _cell(text: object) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _table(headers: list[str], rows: list[list[object]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(_cell(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


def _header(spec: dict, filename: str, title: str, context: dict) -> str:
    app = spec["app"]
    status = context.get("status", "draft")
    status_text = (f"approved {context['approved_at']} by {context.get('approved_by', 'the Factory team')}"
                   if status != "draft" and context.get("approved_at") else "draft, awaiting approval")
    related = " · ".join(f"[{n.removesuffix('.md')}]({n})" if n != filename else f"**{n.removesuffix('.md')}**"
                         for n in FILENAMES)
    return (f"# {title}: {app['name']}\n\n"
            f"> Specification pack for **{app['name']}** (client: {app['client']}). "
            f"Spec version {spec['version']}, {status_text}.  \n"
            f"> Every ID links to the file that defines it. Related: {related}\n")


def _index(spec: dict, kind: str) -> dict[str, list[str]]:
    """Reverse links: which tests / screens / dependencies point at each ID."""
    out: dict[str, list[str]] = {}
    if kind == "tests":
        for t in spec["tests"]:
            for c in t["covers"]:
                out.setdefault(c, []).append(t["id"])
    elif kind == "screens":
        for s in spec["screens"]:
            for f in s["features"]:
                out.setdefault(f, []).append(s["id"])
    elif kind == "dependencies":
        for d in spec["dependencies"]:
            for f in d["features"]:
                out.setdefault(f, []).append(d["id"])
    elif kind == "permissions":
        for p in spec["permissions"]:
            for f in p["features"]:
                out.setdefault(f, []).append(p["id"])
            for d in p["dependencies"]:
                out.setdefault(d, []).append(p["id"])
    return out


# --------------------------------------------------------------------------- APP_SPEC

def app_spec(spec: dict, context: dict) -> str:
    app = spec["app"]
    tests, screens, deps, perms = (_index(spec, k) for k in ("tests", "screens", "dependencies", "permissions"))
    role_name = {r["id"]: r["name"] for r in spec["roles"]}
    parts = [_header(spec, "APP_SPEC.md", "Product specification", context)]
    parts.append(f"## Purpose\n\n{app['purpose']}\n\n## Problem\n\n{app['problem']}\n\n## Audience\n\n{app['audience']}\n")
    if app["out_of_scope"]:
        parts.append("## Out of scope\n\n" + "\n".join(f"- {x}" for x in app["out_of_scope"]) + "\n")
    parts.append("## Roles\n\n" + "\n".join(f"- {anchor(r['id'])}**{r['id']} {r['name']}**" for r in spec["roles"]) + "\n")
    parts.append("## Features\n\nEach feature lists the data it uses, the screens that show it, what it needs from the "
                 "device or libraries, and the tests that prove it.\n")
    for f in spec["features"]:
        parts.append(
            f"### {anchor(f['id'])}{f['id']} {f['name']} ({f['priority']})\n\n{f['description']}\n\n"
            f"- Used by: {', '.join(role_name[r] for r in f['roles'])}\n"
            f"- Data: {refs(f['entities'])}\n"
            f"- Screens: {refs(screens.get(f['id'], []))}\n"
            f"- Needs: {refs(deps.get(f['id'], []))}; permissions: {refs(perms.get(f['id'], []))}\n"
            f"- Tests: {refs(tests.get(f['id'], []))}\n")
    if spec["journeys"]:
        parts.append("## User journeys\n")
        for j in spec["journeys"]:
            steps = "\n".join(f"{i}. {s}" for i, s in enumerate(j["steps"], 1))
            parts.append(f"### {anchor(j['id'])}{j['id']} {j['name']} ({role_name[j['role']]})\n\n{steps}\n\n"
                         f"Features: {refs(j['features'])}. Tests: {refs(tests.get(j['id'], []))}.\n")
    nav = spec["architecture"]["navigation"]
    parts.append(f"## Screens\n\nNavigation: **{nav['pattern'].replace('_', ' ')}** ({ref('ADR-03')}). "
                 f"Visual rules come from [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md).\n")
    parts.append(_table(["ID", "Screen", "Purpose", "Features", "Top level", "Tests"], [
        [anchor(s["id"]) + s["id"], s["title"], s["purpose"], refs(s["features"]), "yes" if s["top_level"] else "no",
         refs(tests.get(s["id"], []))] for s in spec["screens"]]) + "\n")
    acc = [t for t in spec["tests"] if t["kind"] == "acceptance"]
    parts.append("## Acceptance criteria\n\nThe app is accepted when every test below passes (details in "
                 "[TEST_PLAN.md](TEST_PLAN.md)):\n\n" + "\n".join(f"- {ref(t['id'])} {t['title']}" for t in acc) + "\n")
    parts.append("## Quality requirements\n\n"
                 f"- Devices: {app['target_devices'].replace('_', ' ')}; minimum Android API {spec['release']['min_sdk']} ([RELEASE.md](RELEASE.md))\n"
                 f"- Connectivity: {app['connectivity'].replace('_', ' ')} ({ref('ADR-02')})\n"
                 f"- Languages: {', '.join(app['languages'])}\n"
                 f"- Accessibility: {'; '.join(app['accessibility_needs']) or 'WCAG AA contrast and TalkBack support'} ([DESIGN_SYSTEM.md](DESIGN_SYSTEM.md))\n"
                 f"- Expected users: {app['expected_users']}\n"
                 f"- Monetization: {app['monetization'].replace('_', ' ')}\n")
    if app.get("notes"):
        parts.append(f"## Client notes\n\n{app['notes']}\n")
    return "\n".join(parts)


# --------------------------------------------------------------------------- DESIGN_SYSTEM

def design_system(spec: dict, context: dict) -> str:
    d = spec["design"]
    tech = spec["technology"]["choice"]
    parts = [_header(spec, "DESIGN_SYSTEM.md", "Design system", context)]
    parts.append(
        "## Brand inputs\n\n"
        f"- Primary colour: `{d['brand_primary']}`" + (" (deepened for contrast; see table)" if d["primary_adjusted_for_contrast"] else "") + "\n"
        f"- Secondary colour: `{d['brand_secondary']}` ({d['secondary_source']})\n"
        f"- Personality: **{d['personality']}**\n"
        f"- Theme modes: {', '.join(d['color'])} ({d['dark_mode'].replace('_', ' ')})\n\n"
        f"These tokens belong to this app only ({ref('ADR-07')}). They are generated into `{THEME_FILES[tech]}`; "
        "change them here first, then in code.\n")
    names = list(next(iter(d["color"].values())).keys())
    modes = list(d["color"])
    parts.append("## Colour tokens\n\n" + _table(["Token"] + modes, [[f"`{n}`"] + [f"`{d['color'][m][n]}`" for m in modes] for n in names]) + "\n")
    parts.append("## Contrast\n\nEvery text pair meets WCAG AA (4.5:1; 3:1 for UI parts). Checked by "
                 f"{refs([t['id'] for t in spec['tests'] if t['kind'] == 'accessibility'])}.\n\n" +
                 _table(["Mode", "Foreground", "Background", "Ratio", "Minimum", "Passes"],
                        [[r["mode"], r["foreground"], r["background"], r["ratio"], r["minimum"], "yes" if r["passes"] else "NO"]
                         for r in d["contrast"]]) + "\n")
    t = d["typography"]
    parts.append("## Typography\n\n"
                 f"- Family: {t['font_family']}. {t['font_note']}\n"
                 f"- Base size {t['base_size']} sp, scale ratio {t['scale_ratio']}, line height {t['line_height']}\n"
                 f"- Weights: body {t['weights']['body']}, headings {t['weights']['heading']}\n\n" +
                 _table(["Style", "Size (sp)"], [[k, v] for k, v in t["sizes"].items()]) + "\n")
    s = d["shape"]
    parts.append("## Shape, spacing and touch\n\n"
                 f"- Corner radius: small {s['radius_small']} dp, medium {s['radius_medium']} dp, large {s['radius_large']} dp\n"
                 f"- Spacing unit {d['spacing']['unit']} dp; scale {', '.join(str(x) for x in d['spacing']['scale'])}\n"
                 f"- Minimum touch target: {d['touch_target']} dp\n"
                 f"- Elevation: {d['elevation']}\n"
                 f"- Motion: {d['motion']['description']}\n")
    nav = spec["architecture"]["navigation"]["pattern"].replace("_", " ")
    parts.append("## Components\n\n" + _table(["Component", "Rule"], [
        ["Primary button", f"`primary` fill, `on_primary` text, radius {s['radius_medium']} dp, height ≥ {d['touch_target']} dp"],
        ["Secondary button", f"`outline` border, `primary` text, radius {s['radius_medium']} dp"],
        ["Text input", "`surface` fill, `outline` border, `on_surface` text, label always visible, error in `error`"],
        ["Card / list row", f"`surface` on `background`, radius {s['radius_large']} dp, padding {d['spacing']['scale'][3]} dp"],
        ["Navigation", f"{nav} ({ref('ADR-03')}); active item in `primary`, inactive in `on_surface_muted`"],
        ["Empty state", "Plain sentence saying what will appear and the one action that adds it"],
        ["Loading", "Skeleton rows in `surface_variant`; no spinner longer than 1 s without text"],
        ["Error", "`error` text with what happened and what to do next; never a raw error code"],
    ]) + "\n")
    parts.append("## Screen inventory\n\n" + _table(["Screen", "Purpose"], [[ref(x["id"]) + " " + x["title"], x["purpose"]] for x in spec["screens"]]) + "\n")
    return "\n".join(parts)


# --------------------------------------------------------------------------- ARCHITECTURE

def architecture(spec: dict, context: dict) -> str:
    a = spec["architecture"]
    tech = spec["technology"]
    parts = [_header(spec, "ARCHITECTURE.md", "Architecture", context)]
    parts.append(f"## Overview\n\n- Technology: **{tech['label']}** ({ref('ADR-01')}, details in [TECH_STACK.md](TECH_STACK.md))\n"
                 f"- Complexity: {a['complexity']}\n- Pattern: {a['pattern']}\n"
                 f"- Data: {a['data_strategy']['summary']} ({ref('ADR-02')}, [DATA_AND_API.md](DATA_AND_API.md))\n"
                 f"- Navigation: {a['navigation']['pattern'].replace('_', ' ')}; {a['navigation']['nested_reason']} ({ref('ADR-03')})\n"
                 f"- State: {a['state_management']['approach']} ({ref('ADR-04')})\n")
    parts.append("## Modules\n\n" + _table(["Module", "Features", "Entities"],
                                          [[f"`{m['name']}`", refs(m["features"]), refs(m["entities"])] for m in a["modules"]]) + "\n")
    parts.append("## Boundaries\n\n"
                 f"- Device permissions are requested only by the modules whose features need them ([SECURITY_PRIVACY.md](SECURITY_PRIVACY.md): {refs([p['id'] for p in spec['permissions']])}).\n"
                 f"- Libraries are used only by the needs listed in [TECH_STACK.md](TECH_STACK.md) ({refs([d['id'] for d in spec['dependencies']])}).\n"
                 "- The build and signing pipeline is described in [RELEASE.md](RELEASE.md).\n")
    parts.append("## Decisions\n")
    for adr in a["decisions"]:
        parts.append(f"### {anchor(adr['id'])}{adr['id']} {adr['title']}\n\n- Context: {adr['context']}\n"
                     f"- Decision: {adr['decision']}\n- Consequences: {adr['consequences']}\n")
    parts.append("## Scaffold status\n\nThe Factory generates the theme from [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md), one placeholder per "
                 "screen in the navigation above, and the dependency manifest from [TECH_STACK.md](TECH_STACK.md). "
                 "Feature logic, data access and API calls are implemented against this specification and are not "
                 "finished until their tests in [TEST_PLAN.md](TEST_PLAN.md) pass.\n")
    return "\n".join(parts)


# --------------------------------------------------------------------------- TECH_STACK

def tech_stack(spec: dict, context: dict) -> str:
    tech = spec["technology"]
    perms = _index(spec, "permissions")
    tests = _index(spec, "tests")
    parts = [_header(spec, "TECH_STACK.md", "Technology stack", context)]
    parts.append(f"## Choice\n\n**{tech['label']}**. Toolchain: {tech['toolchain']}. Decision record: {ref('ADR-01')}.\n")
    if tech["override_reason"]:
        parts.append(f"The scoring recommended `{tech['recommended']}`; the Factory team chose `{tech['choice']}` because: "
                     f"{tech['override_reason']}\n")
    parts.append("## How each option scored for this brief\n\n" + _table(["Technology", "Score", "Reasons"], [
        [("**" + r["tech"] + "**") if r["tech"] == tech["choice"] else r["tech"], r["score"], "; ".join(r["reasons"]) or "no brief signal"]
        for r in tech["scores"]]) + "\n")
    parts.append("## Dependency plan\n\nOne entry per need in this brief. `built_in` means no package is added; `auto` packages "
                 "are written into the project by the Factory; `manual` ones need the client's keys or a version check first.\n")
    for d in spec["dependencies"]:
        pkgs = ", ".join(f"`{p['name']}` {p['version']}" for p in d["packages"]) or "none"
        parts.append(f"### {anchor(d['id'])}{d['id']} {d['need'].replace('_', ' ')} ({d['status']})\n\n"
                     f"- Need: {d['need_description']}\n- Packages: {pkgs}\n"
                     f"- Why: {'; '.join(d['reasons'])}\n- Features: {refs(d['features'])}\n"
                     f"- Permissions: {refs(perms.get(d['id'], []))}\n- Tests: {refs(tests.get(d['id'], []))}\n" +
                     (f"- Note: {d['note']}\n" if d["note"] else ""))
    needs = {d["need"] for d in spec["dependencies"]}
    absent = [n for n in ("analytics", "crash_reporting") if n not in needs]
    parts.append("## Deliberately not included\n\n" +
                 ("\n".join(f"- No {n.replace('_', ' ')} SDK: the brief does not ask for it ({ref('ADR-06')})." for n in absent) or "- Nothing extra.") +
                 "\n- No advertising SDK unless monetization is ads.\n- No library is added without an entry above.\n")
    parts.append("## Rules\n\n- Pin exact versions (or commit the lock file after the first build for SDK-matched/latest-compatible entries).\n"
                 "- Generate a CycloneDX SBOM for every release and check licences and known vulnerabilities "
                 f"({refs([t['id'] for t in spec['tests'] if t['kind'] == 'release' and any(c.startswith('D-') for c in t['covers'])])}).\n"
                 "- Adding a package means adding an entry here with its need, features and permissions first.\n")
    return "\n".join(parts)


# --------------------------------------------------------------------------- DATA_AND_API

def data_and_api(spec: dict, context: dict) -> str:
    data = spec["data"]
    tests = _index(spec, "tests")
    parts = [_header(spec, "DATA_AND_API.md", "Data and API", context)]
    parts.append(f"## Strategy\n\n{data['strategy']['summary']} Source of truth: {data['strategy']['source_of_truth']}. "
                 f"Decision: {ref('ADR-02')}.\n\n- Backend: {data['backend'].replace('_', ' ')}\n"
                 f"- Sign-in: {data['authentication'].replace('_', ' ')} ({ref('ADR-05')})\n"
                 f"- Integrations: {', '.join(data['integrations']) or 'none'}\n- Conflicts: {data['conflict_policy']}\n")
    if spec["entities"]:
        parts.append("## Entities\n\nPrivacy handling for each entity is in [SECURITY_PRIVACY.md](SECURITY_PRIVACY.md).\n")
        for e in spec["entities"]:
            parts.append(f"### {anchor(e['id'])}{e['id']} {e['name']}\n\n" + (f"{e['description']}\n\n" if e["description"] else "") +
                         f"- Fields: {', '.join(f'`{x}`' for x in e['fields'])}\n- Classification: {e['classification']}\n"
                         f"- Used by: {refs(e['features'])}\n- Stored on device: {'yes' if e['stored_on_device'] else 'no'}; "
                         f"sent to server: {'yes' if e['sent_to_server'] else 'no'}\n- Tests: {refs(tests.get(e['id'], []))}\n")
    else:
        parts.append("## Entities\n\nThe app keeps no business records.\n")
    parts.append(f"## API\n\n{data['api_status']}\n")
    if data["api"]:
        parts.append(_table(["Entity", "Endpoints"], [[ref(r["entity"]), "<br>".join(f"`{x}`" for x in r["endpoints"])] for r in data["api"]]) + "\n")
    http = next((d for d in spec["dependencies"] if d["need"] == "http_client"), None)
    if http:
        parts.append(f"Network access goes through {ref(http['id'])}.\n")
    parts.append("## Errors and offline behaviour\n\n- Every network call has a timeout and a user-facing message (style in [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md)).\n"
                 "- Failed writes are " + ("queued and retried by the sync worker." if data["strategy"]["name"] == "offline_first_sync" else
                                           "kept on screen so the user can retry." if data["backend"] != "none" else "not applicable (no network writes).") + "\n")
    return "\n".join(parts)


# --------------------------------------------------------------------------- SECURITY_PRIVACY

def security_privacy(spec: dict, context: dict) -> str:
    sec = spec["security"]
    tests = _index(spec, "tests")
    parts = [_header(spec, "SECURITY_PRIVACY.md", "Security and privacy", context)]
    parts.append("## Permission register\n\nThe manifest must contain exactly these permissions. Each one is tied to the "
                 "features that need it.\n")
    if spec["permissions"]:
        for p in spec["permissions"]:
            parts.append(f"### {anchor(p['id'])}{p['id']} `{p['name']}`\n\n- Asked at runtime: {'yes' if p['runtime'] else 'no'}\n"
                         f"- Why: {p['rationale']}\n- Features: {refs(p['features'])}; comes with: {refs(p['dependencies'])}\n"
                         f"- Tests: {refs(tests.get(p['id'], []))}\n")
    else:
        parts.append("This app needs **no** Android permissions.\n")
    parts.append(f"## Sensitive data\n\nCategories in the brief: {', '.join(sec['sensitive_categories']) or 'none'}.\n\n"
                 f"- Encryption: {sec['encryption']}" +
                 (f" ({refs([d['id'] for d in spec['dependencies'] if d['need'] == 'secure_storage'])})" if any(d["need"] == "secure_storage" for d in spec["dependencies"]) else "") +
                 f"\n- Retention: {sec['retention']}\n- Deletion: {sec['deletion']}\n")
    if sec["data_safety"]:
        parts.append("## Data inventory (for the Play Data Safety form)\n\n" + _table(
            ["Entity", "Leaves device", "Shared with third parties", "Encrypted at rest", "Purpose"],
            [[ref(r["entity"]), "yes" if r["leaves_device"] else "no", "yes" if r["shared_with_third_parties"] else "no",
              "yes" if r["encrypted_at_rest"] else "no", r["purpose"]] for r in sec["data_safety"]]) + "\n")
    third = [d for d in spec["dependencies"] if d["status"] != "built_in"]
    parts.append("## Third-party code\n\nEvery package in the app comes from [TECH_STACK.md](TECH_STACK.md): " + refs([d["id"] for d in third]) +
                 f". Analytics, ads and tracking: {ref('ADR-06')}.\n")
    parts.append("## Before release\n\n- Privacy policy names every data type above and every third party.\n"
                 + ("- Families policy applies (children's data).\n" if sec["children"] else "")
                 + ("- Ads disclosure and consent flow are in place.\n" if sec["ads"] else "")
                 + f"- {refs([t['id'] for t in spec['tests'] if t['kind'] in {'privacy', 'security'}])} pass.\n")
    return "\n".join(parts)


# --------------------------------------------------------------------------- TEST_PLAN

def test_plan(spec: dict, context: dict) -> str:
    parts = [_header(spec, "TEST_PLAN.md", "Test plan", context)]
    parts.append("Each test names what it covers, so every feature, journey, screen, permission and dependency is "
                 "traceable to at least one test.\n")
    kinds = []
    for t in spec["tests"]:
        if t["kind"] not in kinds:
            kinds.append(t["kind"])
    for kind in kinds:
        parts.append(f"## {kind.capitalize()} tests\n")
        parts.append("\n".join(f"- {anchor(t['id'])}**{t['id']}** {t['title']}. Covers: {refs(t['covers'])}"
                               for t in spec["tests"] if t["kind"] == kind) + "\n")
    tests = _index(spec, "tests")
    rows = [[ref(f["id"]) + " " + f["name"], refs(tests.get(f["id"], []))] for f in spec["features"]]
    parts.append("## Traceability\n\n" + _table(["Feature", "Tests"], rows) + "\n")
    parts.append(f"## Release gates\n\nA release candidate ships only when these pass: {refs(spec['release']['gates'])}. "
                 "See [RELEASE.md](RELEASE.md).\n")
    return "\n".join(parts)


# --------------------------------------------------------------------------- RELEASE

def release(spec: dict, context: dict) -> str:
    r = spec["release"]
    app = spec["app"]
    parts = [_header(spec, "RELEASE.md", "Release", context)]
    parts.append("## Identity\n\n" + _table(["Item", "Value"], [
        ["App name", app["name"]],
        ["Application ID", f"`{context['package_id']}`" if context.get("package_id") else "set when the app is created"],
        ["Repository", context.get("repository") or "private repository created with the app"],
        ["Technology", f"{spec['technology']['label']} ([TECH_STACK.md](TECH_STACK.md))"],
        ["Signing", "This app's own upload key, generated by the Factory at creation and kept in its encrypted vault; never shared with another app"],
    ]) + "\n")
    parts.append("## SDK levels and versions\n\n" + _table(["Setting", "Value"], [
        ["minSdk", r["min_sdk"]], ["targetSdk", r["target_sdk"]], ["compileSdk", r["compile_sdk"]],
        ["First version", f"{r['version_name']} (code {r['version_code']})"],
    ]) + "\n\nVersion code goes up by one for every Play upload; version name follows semantic versioning.\n")
    short = app["purpose"] if len(app["purpose"]) <= 80 else app["purpose"][:77].rsplit(" ", 1)[0] + "…"
    parts.append(f"## Store listing draft\n\n- Category: {r['store_category']}\n- Short description: {short}\n"
                 f"- Full description: start from the purpose and features in [APP_SPEC.md](APP_SPEC.md); claim nothing the app does not do.\n"
                 f"- Data Safety: from [SECURITY_PRIVACY.md](SECURITY_PRIVACY.md).\n")
    parts.append(f"## Build\n\n{r['build_pipeline']}: builds, signs and verifies the APK/AAB with this app's certificate.\n")
    parts.append("## Release checklist\n\n"
                 f"- [ ] Gates pass: {refs(r['gates'])}\n"
                 f"- [ ] Manifest permissions equal the register ({refs([p['id'] for p in spec['permissions']])})\n"
                 f"- [ ] SBOM generated; dependencies {refs([d['id'] for d in spec['dependencies'] if d['status'] != 'built_in'])} reviewed\n"
                 "- [ ] No placeholder screens left in release functionality\n"
                 "- [ ] Store listing, screenshots and privacy policy match the app\n"
                 "- [ ] Human review recorded\n")
    return "\n".join(parts)


RENDERERS = {
    "APP_SPEC.md": app_spec, "DESIGN_SYSTEM.md": design_system, "ARCHITECTURE.md": architecture,
    "TECH_STACK.md": tech_stack, "DATA_AND_API.md": data_and_api, "SECURITY_PRIVACY.md": security_privacy,
    "TEST_PLAN.md": test_plan, "RELEASE.md": release,
}


def render_documents(spec: dict, context: dict | None = None) -> dict[str, str]:
    context = context or {}
    docs = {name: RENDERERS[name](spec, context).rstrip() + "\n" for name in FILENAMES}
    docs["spec.json"] = json.dumps(spec, indent=2, ensure_ascii=False) + "\n"
    return docs


def render_readme(spec: dict, folder: str = "spec") -> str:
    app = spec["app"]
    links = "\n".join(f"- [{title}]({folder}/{name})" for name, title in DOCUMENTS)
    return (f"# {app['name']}\n\n{app['purpose']}\n\nBuilt for {app['client']}.\n\n## Specification\n\n"
            f"This project was generated from its own approved specification. Read it before changing code:\n\n{links}\n\n"
            f"Machine-readable copy: [{folder}/spec.json]({folder}/spec.json).\n\n## Status\n\n"
            "The theme, navigation and dependency manifest come from the specification. Each screen is a labelled "
            "placeholder until its features are implemented and their tests in TEST_PLAN.md pass.\n")
