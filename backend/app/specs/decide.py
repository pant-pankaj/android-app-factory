"""Turn one client's brief into that app's specification.

Every decision records the brief facts it came from, so the eight documents can show
*why* this app has this stack, this structure, this look and these dependencies.
"""

from __future__ import annotations

import re

from app.specs.brief import ClientBrief
from app.specs.catalog import CATALOG, NEEDS, PERMISSIONS, PRECISE_LOCATION, TECH_LABELS, TOOLCHAINS
from app.specs.tokens import derive_tokens

SPEC_VERSION = 1
TECHNOLOGIES = ("native", "flutter", "react_native", "maui", "capacitor")
TARGET_SDK = 36  # Google Play's minimum for new apps since 31 August 2026
COMPILE_SDK = 36

SKILL_TECH = {
    "kotlin_java": "native",
    "dart_flutter": "flutter",
    "csharp_dotnet": "maui",
    "javascript_react": "react_native",
    "web_html_css": "capacitor",
}
HEAVY_NATIVE_CAPS = {"bluetooth", "background_sync", "barcode_scan", "audio_recording", "biometric"}
CAP_NEED = {
    "camera": "image_capture", "photo_library": "image_capture", "location": "location",
    "maps": "maps", "push_notifications": "push", "local_notifications": "local_notifications",
    "biometric": "biometric", "barcode_scan": "barcode", "bluetooth": "bluetooth",
    "background_sync": "background_work", "file_export": "file_share",
    "audio_recording": "audio", "contacts": "contacts", "payments": "payments",
}


class SpecError(ValueError):
    pass


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:40] or "item"


def _ids(prefix: str, count: int) -> list[str]:
    return [f"{prefix}-{i:02d}" for i in range(1, count + 1)]


# --------------------------------------------------------------------------- technology

def score_technologies(brief: ClientBrief) -> list[dict]:
    scores = {tech: {"tech": tech, "score": 0, "reasons": []} for tech in TECHNOLOGIES}

    def add(tech: str, points: int, reason: str) -> None:
        scores[tech]["score"] += points
        scores[tech]["reasons"].append(f"{'+' if points >= 0 else ''}{points} {reason}")

    for skill in brief.team_skills:
        add(SKILL_TECH[skill], 4, f"the maintaining team works in {skill.replace('_', '/')}")
    if "javascript_react" in brief.team_skills:
        add("capacitor", 1, "web skills carry over to a Capacitor app")
    if brief.existing_web_app:
        add("capacitor", 4, "the client already has a web app to reuse")
        add("react_native", 1, "some web logic can be shared")
    if brief.target_devices == "low_end":
        add("native", 3, "low-end phones: smallest download and memory use")
        add("flutter", 1, "compiled UI runs well on modest phones")
        add("react_native", -1, "JavaScript runtime adds memory on low-end phones")
        add("capacitor", -1, "WebView rendering is slow on low-end phones")
        add("maui", -2, ".NET runtime makes the app large for low-end phones")
    if brief.connectivity in {"often_offline", "offline_first"}:
        for tech, pts in (("native", 2), ("flutter", 2), ("maui", 1), ("react_native", 1), ("capacitor", -1)):
            add(tech, pts, "offline-first storage support" if pts > 0 else "offline storage in a WebView is limited")
    heavy = HEAVY_NATIVE_CAPS & set(brief.capabilities)
    if heavy:
        names = ", ".join(sorted(heavy))
        add("native", 2 * min(len(heavy), 2), f"direct access to device features ({names})")
        add("flutter", 1, f"mature plugins for {names}")
        add("capacitor", -1, f"WebView plugins are weakest for {names}")
    if brief.brand.personality in {"playful", "bold"}:
        add("flutter", 2, f"custom, animated UI suits a {brief.brand.personality} brand")
        add("react_native", 1, f"animation libraries suit a {brief.brand.personality} brand")
    simple = len(brief.features) <= 3 and not brief.capabilities and brief.connectivity == "always_online"
    if simple:
        add("capacitor", 2, "small, online, content-led app")
        add("react_native", 1, "small, online app")
    if brief.expected_users == "large":
        add("native", 1, "large audience: best performance headroom")
        add("flutter", 1, "large audience: consistent rendering across devices")
    for platform in brief.future_platforms:
        if platform == "ios":
            for tech in ("flutter", "react_native", "maui"):
                add(tech, 2, "the client plans an iOS version from the same code")
            add("capacitor", 1, "the client plans an iOS version")
            add("native", -2, "an iOS version would need a second codebase")
        elif platform == "web":
            add("capacitor", 2, "the client plans a web version")
            add("react_native", 1, "react-native-web can serve a web version")
            add("flutter", 1, "Flutter web can serve a web version")
        elif platform == "desktop":
            add("maui", 2, "the client plans a desktop version")
            add("flutter", 1, "Flutter desktop can serve a desktop version")
    # Ties go to the option with fewer runtime layers between the app and Android.
    order = {tech: i for i, tech in enumerate(TECHNOLOGIES)}
    return sorted(scores.values(), key=lambda row: (-row["score"], order[row["tech"]]))


# --------------------------------------------------------------------------- structure

def _complexity(brief: ClientBrief) -> str:
    points = len(brief.features) + len(brief.entities) + 2 * (len(brief.user_roles) - 1)
    points += 2 if brief.backend in {"existing_api", "new_backend"} else 0
    points += 2 if brief.connectivity in {"often_offline", "offline_first"} and brief.backend != "none" else 0
    if points <= 6:
        return "small"
    if points <= 14:
        return "medium"
    return "large"


def _screens(brief: ClientBrief, features: list[dict]) -> list[dict]:
    screens: list[dict] = []
    if brief.screens:
        for title in brief.screens:
            linked = [f["id"] for f in features if _slug(f["name"]) in _slug(title) or _slug(title) in _slug(f["name"])]
            screens.append({"title": title, "features": linked})
        unassigned = [f["id"] for f in features if not any(f["id"] in s["features"] for s in screens)]
        if unassigned:
            screens[0]["features"].extend(unassigned)
    else:
        primary = [f for f in features if f["priority"] == "must"] or features
        others = [f for f in features if f not in primary]
        for feature in primary:
            screens.append({"title": feature["name"], "features": [feature["id"]]})
        if len(others) == 1:
            screens.append({"title": others[0]["name"], "features": [others[0]["id"]]})
        elif others:
            screens.append({"title": "More", "features": [f["id"] for f in others]})
    if brief.authentication != "none" or len(brief.languages) > 1:
        title = "Account & settings" if brief.authentication != "none" else "Settings"
        if not any(_slug(s["title"]) in {"settings", "account", "account_settings"} for s in screens):
            screens.append({"title": title, "features": []})
    top_level_limit = 5
    out = []
    for index, (sid, screen) in enumerate(zip(_ids("S", len(screens)), screens, strict=True)):
        names = [f["description"].rstrip(".") + "." for f in features if f["id"] in screen["features"]]
        purpose = " ".join(names) if names else (
            "Sign-in, language and app preferences." if "Account" in screen["title"] else "Language and app preferences.")
        out.append({
            "id": sid, "title": screen["title"], "features": screen["features"], "purpose": purpose,
            "top_level": index < top_level_limit, "key": _slug(screen["title"]),
        })
    return out


def _navigation(brief: ClientBrief, screens: list[dict]) -> dict:
    top = [s for s in screens if s["top_level"]]
    n = len(top)
    longest = max((len(j.steps) for j in brief.journeys), default=0)
    if n == 1:
        pattern, why = "single", "the app has one main screen"
    elif brief.brand.personality == "utilitarian":
        pattern, why = "home_list", "a utilitarian brand and its audience are best served by one home list of large, labelled rows"
    elif len(brief.user_roles) > 1 and n > 3:
        pattern, why = "drawer", f"{len(brief.user_roles)} roles see different areas, so a drawer groups them"
    elif n <= 5:
        pattern, why = "bottom_tabs", f"{n} top-level areas fit a bottom tab bar"
    else:
        pattern, why = "drawer", f"{n} top-level areas are too many for tabs"
    nested = longest >= 4
    return {
        "pattern": pattern,
        "reason": why,
        "nested_stacks": nested,
        "nested_reason": (f"the longest journey has {longest} steps, so each area keeps its own back stack"
                          if nested else "journeys are short, so screens open in place"),
    }


def _data_strategy(brief: ClientBrief) -> dict:
    has_data = bool(brief.entities)
    if not has_data:
        return {"name": "stateless", "summary": "The app keeps no business records on the device.",
                "source_of_truth": "server" if brief.backend != "none" else "none"}
    if brief.connectivity in {"often_offline", "offline_first"}:
        if brief.backend == "none":
            return {"name": "local_only", "summary": "Records live in an on-device database; nothing leaves the phone unless the user exports it.",
                    "source_of_truth": "device"}
        return {"name": "offline_first_sync", "summary": "The on-device database is the source of truth for the user; changes queue locally and sync when a connection returns.",
                "source_of_truth": "device, reconciled with the server"}
    if brief.backend == "none":
        return {"name": "local_only", "summary": "Records live in an on-device database.", "source_of_truth": "device"}
    if brief.connectivity == "mostly_online":
        return {"name": "network_first_cache", "summary": "Reads come from the server and are cached for short outages; writes need a connection.",
                "source_of_truth": "server"}
    return {"name": "network_only", "summary": "All records stay on the server; the app holds no business data at rest.",
            "source_of_truth": "server"}


def needs_for(brief: ClientBrief, data_strategy: str, complexity: str) -> dict[str, dict]:
    """Every need this app has, with the features (by name) and reason behind it."""
    needs: dict[str, dict] = {}

    def need(name: str, reason: str, features: list[str] | None = None) -> None:
        entry = needs.setdefault(name, {"reasons": [], "features": []})
        if reason not in entry["reasons"]:
            entry["reasons"].append(reason)
        for f in features or []:
            if f not in entry["features"]:
                entry["features"].append(f)

    data_features = [f.name for f in brief.features if f.entities]
    if data_strategy in {"local_only", "offline_first_sync", "network_first_cache"}:
        need("local_database", f"data strategy is {data_strategy.replace('_', ' ')}", data_features)
    if brief.backend != "none" or brief.integrations:
        why = f"backend: {brief.backend.replace('_', ' ')}" + (f"; integrations: {', '.join(brief.integrations)}" if brief.integrations else "")
        need("http_client", why, data_features or [f.name for f in brief.features[:1]])
    if brief.authentication != "none":
        need("secure_storage", f"sign-in ({brief.authentication.replace('_', ' ')}) keeps a session token")
    if {"health", "financial", "government_id"} & set(brief.sensitive_data):
        sens = [e.name for e in brief.entities if e.sensitive]
        feats = [f.name for f in brief.features if set(f.entities) & set(sens)]
        need("secure_storage", "sensitive data (" + ", ".join(sorted({"health", "financial", "government_id"} & set(brief.sensitive_data))) + ") must be encrypted at rest", feats)
    if data_strategy == "offline_first_sync":
        need("background_work", "queued changes sync when the connection returns", data_features)
    image_fields = [f.name for f in brief.features for e in brief.entities
                    if e.name in f.entities and any(re.search(r"photo|image|picture|avatar", x, re.IGNORECASE) for x in e.fields)]
    if brief.backend != "none" and image_fields:
        need("image_loading", "records include images served by the backend", image_fields)
    for feature in brief.features:
        for cap in feature.capabilities:
            need(CAP_NEED[cap], f"feature needs {cap.replace('_', ' ')}", [feature.name])
    if complexity == "large":
        need("state_management_large", f"{complexity} app: shared state across many screens and roles")
    elif complexity == "medium":
        need("state_management", f"{complexity} app: state shared between screens")
    if len(brief.languages) > 1:
        need("localization", "languages: " + ", ".join(brief.languages))
    if brief.analytics != "none":
        need("analytics", f"client asked for {brief.analytics.replace('_', ' ')} analytics")
    if brief.crash_reporting:
        need("crash_reporting", "client asked for crash reporting")
    return needs


def _catalog_entry(tech: str, need: str) -> dict:
    options = CATALOG[tech]
    if need == "state_management_large":
        return options.get("state_management_large") or options["state_management"]
    return options[need]


# --------------------------------------------------------------------------- main

def build_spec(brief: ClientBrief, technology_override: str | None = None,
               override_reason: str | None = None) -> dict:
    if technology_override and technology_override not in TECHNOLOGIES:
        raise SpecError(f"Unknown technology '{technology_override}'")
    if technology_override and len((override_reason or "").strip()) < 15:
        raise SpecError("Say why you are choosing the technology yourself (at least 15 characters)")

    roles = [{"id": rid, "name": name} for rid, name in zip(_ids("R", len(brief.user_roles)), brief.user_roles, strict=True)]
    role_id = {r["name"].lower(): r["id"] for r in roles}
    entities_raw = brief.entities
    entity_ids = dict(zip((e.name.lower() for e in entities_raw), _ids("E", len(entities_raw)), strict=True))

    features = []
    for fid, f in zip(_ids("F", len(brief.features)), brief.features, strict=True):
        features.append({
            "id": fid, "name": f.name, "description": f.description, "priority": f.priority,
            "capabilities": list(f.capabilities),
            "entities": [entity_ids[e.lower()] for e in f.entities],
            "roles": [role_id[r.lower()] for r in f.roles] or [r["id"] for r in roles],
        })
    feature_id = {f["name"].lower(): f["id"] for f in features}

    journeys = []
    for jid, j in zip(_ids("J", len(brief.journeys)), brief.journeys, strict=True):
        linked = [feature_id[n.lower()] for n in j.features]
        if not linked:
            text = " ".join(j.steps).lower() + " " + j.name.lower()
            linked = [f["id"] for f in features if f["name"].lower() in text]
        journeys.append({
            "id": jid, "name": j.name, "role": role_id.get((j.role or "").lower(), roles[0]["id"]),
            "steps": list(j.steps), "features": linked,
        })

    # Technology
    scores = score_technologies(brief)
    chosen = technology_override or scores[0]["tech"]
    technology = {
        "choice": chosen,
        "label": TECH_LABELS[chosen],
        "toolchain": TOOLCHAINS[chosen],
        "scores": scores,
        "override_reason": override_reason.strip() if technology_override else None,
        "recommended": scores[0]["tech"],
    }

    complexity = _complexity(brief)
    data_strategy = _data_strategy(brief)
    screens = _screens(brief, features)
    navigation = _navigation(brief, screens)

    # Entities and storage
    entities = []
    for e in entities_raw:
        eid = entity_ids[e.name.lower()]
        used_by = [f["id"] for f in features if eid in f["entities"]]
        entities.append({
            "id": eid, "name": e.name, "fields": list(e.fields), "description": e.description,
            "sensitive": e.sensitive, "features": used_by,
            "classification": "sensitive personal data" if e.sensitive else "business data",
            "stored_on_device": data_strategy["name"] in {"local_only", "offline_first_sync", "network_first_cache"},
            "sent_to_server": brief.backend != "none",
        })

    # Dependencies (one entry per need, always with a reason)
    needs = needs_for(brief, data_strategy["name"], complexity)
    dependencies = []
    for did, (need, info) in zip(_ids("D", len(needs)), needs.items(), strict=True):
        entry = _catalog_entry(chosen, need)
        base_need = "state_management" if need == "state_management_large" else need
        dependencies.append({
            "id": did,
            "need": base_need,
            "need_description": NEEDS[base_need],
            "status": entry["status"],
            "packages": [dict(p) for p in entry["packages"]],
            "note": entry["note"],
            "reasons": info["reasons"],
            "features": [feature_id[n.lower()] for n in info["features"] if n.lower() in feature_id],
        })

    # Permissions, each tied to the features that need it
    permissions: dict[str, dict] = {}
    for dep in dependencies:
        perms = list(PERMISSIONS.get(dep["need"], []))
        if dep["need"] == "location" and "precise_location" in brief.sensitive_data:
            perms.append(PRECISE_LOCATION)
        if dep["need"] == "image_capture" and chosen in {"capacitor", "maui", "react_native"} and any(
                "camera" in f["capabilities"] for f in features if f["id"] in dep["features"]):
            perms.append(("android.permission.CAMERA", True))
        for name, runtime in perms:
            row = permissions.setdefault(name, {"name": name, "runtime": runtime, "features": [], "dependencies": []})
            for fid in dep["features"]:
                if fid not in row["features"]:
                    row["features"].append(fid)
            row["dependencies"].append(dep["id"])
    permission_rows = []
    for pid, row in zip(_ids("P", len(permissions)), permissions.values(), strict=True):
        if not row["features"]:
            row["features"] = [features[0]["id"]]
        row["id"] = pid
        row["rationale"] = _permission_rationale(row["name"], [f for f in features if f["id"] in row["features"]])
        permission_rows.append(row)

    # Design
    tokens = derive_tokens(
        brief.brand.primary_color, brief.brand.secondary_color, brief.brand.personality,
        brief.brand.font_preference, brief.brand.dark_mode, brief.target_devices == "low_end",
    )

    state = next((d for d in dependencies if d["need"] == "state_management"), None)
    state_management = {
        "approach": (", ".join(p["name"] for p in state["packages"]) if state and state["packages"]
                     else (state["note"] if state else _simple_state(chosen))),
        "reason": state["reasons"][0] if state else f"{complexity} app: screen-local state is enough",
    }
    min_sdk = brief.min_android_api or (24 if brief.target_devices in {"low_end", "mixed"} else 26)
    modules = _modules(features, entities)
    decisions = _decisions(brief, technology, data_strategy, navigation, state_management, complexity, dependencies)

    spec = {
        "version": SPEC_VERSION,
        "app": {
            "name": brief.app_name, "client": brief.client_name, "purpose": brief.purpose,
            "problem": brief.problem, "audience": brief.audience, "out_of_scope": list(brief.out_of_scope),
            "languages": list(brief.languages), "store_category": brief.store_category or "To be chosen with the client",
            "accessibility_needs": list(brief.accessibility_needs), "target_devices": brief.target_devices,
            "connectivity": brief.connectivity, "expected_users": brief.expected_users,
            "monetization": brief.monetization, "notes": brief.notes,
        },
        "roles": roles,
        "features": features,
        "journeys": journeys,
        "screens": screens,
        "entities": entities,
        "technology": technology,
        "architecture": {
            "complexity": complexity,
            "pattern": _pattern(chosen, complexity),
            "data_strategy": data_strategy,
            "navigation": navigation,
            "state_management": state_management,
            "modules": modules,
            "decisions": decisions,
        },
        "dependencies": dependencies,
        "permissions": permission_rows,
        "design": tokens,
        "data": _data_section(brief, entities, data_strategy),
        "security": _security_section(brief, entities, permission_rows, dependencies),
        "release": {
            "min_sdk": min_sdk, "target_sdk": TARGET_SDK, "compile_sdk": COMPILE_SDK,
            "version_name": "1.0.0", "version_code": 1,
            "build_pipeline": f"GitHub Actions android-build.yml ({TECH_LABELS[chosen]})",
            "store_category": brief.store_category or "To be chosen with the client",
        },
    }
    spec["tests"] = _tests(spec)
    spec["release"]["gates"] = [t["id"] for t in spec["tests"] if t["kind"] in {"release", "acceptance", "privacy"}]
    return spec


def _simple_state(tech: str) -> str:
    return {
        "native": "Activity fields and plain Java classes",
        "flutter": "StatefulWidget and setState",
        "react_native": "React useState/useContext",
        "maui": "Page code-behind with bindable properties",
        "capacitor": "Plain JavaScript modules",
    }[tech]


def _pattern(tech: str, complexity: str) -> str:
    table = {
        "native": {"small": "One activity, screens as views; plain classes for data access",
                   "medium": "Single activity with ViewModel + repository per feature module",
                   "large": "Single activity, feature modules, ViewModel + repository + use cases"},
        "flutter": {"small": "Widgets with local state; one data service",
                    "medium": "Feature folders; provider for shared state; repository per data source",
                    "large": "Feature folders; Riverpod providers; repository and domain layers"},
        "react_native": {"small": "Function components with hooks; one data module",
                         "medium": "Feature folders; zustand store; data modules per source",
                         "large": "Feature folders; zustand stores per domain; data and domain layers"},
        "maui": {"small": "Pages with code-behind; one data service",
                 "medium": "MVVM with CommunityToolkit.Mvvm; services injected through MauiProgram",
                 "large": "MVVM, feature folders, services and repositories injected through MauiProgram"},
        "capacitor": {"small": "Static pages with small JavaScript modules",
                      "medium": "Hash-routed views; one module per feature; data module over IndexedDB/fetch",
                      "large": "Hash-routed views; feature modules; data and domain modules"},
    }
    return table[tech][complexity]


def _modules(features: list[dict], entities: list[dict]) -> list[dict]:
    modules = []
    for f in features:
        modules.append({
            "name": _slug(f["name"]), "features": [f["id"]],
            "entities": f["entities"],
        })
    if entities:
        modules.append({"name": "data", "features": [], "entities": [e["id"] for e in entities]})
    return modules


def _permission_rationale(name: str, features: list[dict]) -> str:
    short = name.rsplit(".", 1)[-1]
    feats = ", ".join(f"{f['id']} {f['name']}" for f in features)
    text = {
        "INTERNET": "Reach the backend and integrations",
        "ACCESS_NETWORK_STATE": "Wait for a connection before syncing queued changes",
        "ACCESS_COARSE_LOCATION": "Approximate location",
        "ACCESS_FINE_LOCATION": "Precise location (the brief marks precise location as needed)",
        "POST_NOTIFICATIONS": "Show notifications (Android 13+ asks the user)",
        "USE_BIOMETRIC": "Unlock with fingerprint or face",
        "CAMERA": "Use the camera inside the app",
        "BLUETOOTH_SCAN": "Find nearby Bluetooth devices",
        "BLUETOOTH_CONNECT": "Connect to a paired Bluetooth device",
        "RECORD_AUDIO": "Record audio",
        "READ_CONTACTS": "Read the address book",
    }.get(short, short)
    return f"{text} for {feats}."


def _decisions(brief: ClientBrief, technology: dict, data_strategy: dict, navigation: dict,
               state: dict, complexity: str, dependencies: list[dict]) -> list[dict]:
    best = technology["scores"][0]
    runner = technology["scores"][1]
    if technology["override_reason"]:
        tech_decision = (f"Use {technology['label']} (chosen by the Factory team; the scoring recommended "
                         f"{TECH_LABELS[best['tech']]}). Reason: {technology['override_reason']}")
    else:
        tech_decision = f"Use {technology['label']}; it scored {best['score']} against {runner['score']} for {TECH_LABELS[runner['tech']]}."
    analytics_deps = [d["id"] for d in dependencies if d["need"] in {"analytics", "crash_reporting"}]
    return [
        {"id": "ADR-01", "title": "Technology",
         "context": "Scored every supported technology against this brief (see TECH_STACK.md).",
         "decision": tech_decision,
         "consequences": f"Toolchain: {technology['toolchain']}."},
        {"id": "ADR-02", "title": "Data strategy",
         "context": f"Connectivity: {brief.connectivity.replace('_', ' ')}; backend: {brief.backend.replace('_', ' ')}; {len(brief.entities)} entities.",
         "decision": data_strategy["summary"],
         "consequences": f"Source of truth: {data_strategy['source_of_truth']}. See DATA_AND_API.md."},
        {"id": "ADR-03", "title": "Navigation",
         "context": f"{sum(1 for _ in brief.features)} features, {len(brief.user_roles)} role(s).",
         "decision": f"{navigation['pattern'].replace('_', ' ')}: {navigation['reason']}.",
         "consequences": navigation["nested_reason"].capitalize() + "."},
        {"id": "ADR-04", "title": "State management",
         "context": f"Complexity rated {complexity}.",
         "decision": f"{state['approach']}.",
         "consequences": state["reason"].capitalize() + "."},
        {"id": "ADR-05", "title": "Authentication",
         "context": f"Brief asks for: {brief.authentication.replace('_', ' ')}.",
         "decision": (f"No sign-in; {brief.app_name} works without an account." if brief.authentication == "none"
                      else f"{brief.authentication.replace('_', ' ').capitalize()} sign-in; session token kept in encrypted storage."),
         "consequences": f"Storage and deletion for {brief.app_name}: SECURITY_PRIVACY.md."},
        {"id": "ADR-06", "title": "Analytics, ads and tracking",
         "context": f"Analytics: {brief.analytics.replace('_', ' ')}; crash reporting: {'yes' if brief.crash_reporting else 'no'}; monetization: {brief.monetization.replace('_', ' ')}.",
         "decision": (f"No analytics, advertising or tracking SDKs in {brief.app_name}." if not analytics_deps and brief.monetization != "ads"
                      else "Only the SDKs listed in " + (", ".join(analytics_deps) or "TECH_STACK.md") + ", after consent where required."),
         "consequences": f"Any SDK {brief.app_name} adds must appear in its Data Safety answers (SECURITY_PRIVACY.md)."},
        {"id": "ADR-07", "title": "Visual identity",
         "context": f"Brand primary {brief.brand.primary_color}, personality {brief.brand.personality}.",
         "decision": f"{brief.app_name}'s tokens come from {brief.client_name}'s brand (DESIGN_SYSTEM.md) and are generated into its theme files.",
         "consequences": f"Palette, type scale and shapes follow the {brief.brand.personality} personality and {brief.brand.primary_color}."},
    ]


def _data_section(brief: ClientBrief, entities: list[dict], data_strategy: dict) -> dict:
    api = []
    if brief.backend in {"existing_api", "new_backend"}:
        for e in entities:
            base = "/" + _slug(e["name"]).replace("_", "-") + "s"
            api.append({"entity": e["id"], "endpoints": [f"GET {base}", f"POST {base}", f"PATCH {base}/{{id}}", f"DELETE {base}/{{id}}"]})
    return {
        "backend": brief.backend,
        "integrations": list(brief.integrations),
        "authentication": brief.authentication,
        "strategy": data_strategy,
        "api": api,
        "api_status": ("Proposed contract; confirm every endpoint with the backend owner." if brief.backend == "existing_api"
                       else "To be built with the app." if brief.backend == "new_backend"
                       else "Third-party service: use its published API." if brief.backend == "third_party_service"
                       else "No backend."),
        "conflict_policy": ("Last write wins per field, with the server time as tie-breaker; conflicts are logged for review."
                            if data_strategy["name"] == "offline_first_sync" else "Not applicable."),
    }


def _security_section(brief: ClientBrief, entities: list[dict], permissions: list[dict],
                      dependencies: list[dict]) -> dict:
    data_safety = []
    for e in entities:
        data_safety.append({
            "entity": e["id"], "collected": True,
            "leaves_device": e["sent_to_server"],
            "shared_with_third_parties": bool(brief.integrations) and e["sent_to_server"],
            "encrypted_at_rest": e["sensitive"],
            "purpose": "App functionality: " + ", ".join(e["features"]) if e["features"] else "App functionality",
        })
    return {
        "sensitive_categories": list(brief.sensitive_data),
        "data_safety": data_safety,
        "encryption": ("Sensitive records and tokens are encrypted with keys held in the Android Keystore."
                       if any(d["need"] == "secure_storage" for d in dependencies) else
                       "No sensitive data is stored, so no app-level encryption is required beyond Android's file-based encryption."),
        "retention": "Records stay until the user deletes them or the account is closed; define server retention with the client.",
        "deletion": ("In-app account deletion and a web deletion request link (Google Play requirement for apps with accounts)."
                     if brief.authentication != "none" else "Clearing app data removes everything the app stored."),
        "children": "children" in brief.sensitive_data,
        "ads": brief.monetization == "ads",
    }


def _tests(spec: dict) -> list[dict]:
    tests: list[dict] = []

    def add(kind: str, title: str, covers: list[str]) -> None:
        tests.append({"id": f"T-{len(tests) + 1:02d}", "kind": kind, "title": title, "covers": covers})

    for f in spec["features"]:
        add("acceptance", f"{f['name']}: {f['description']}", [f["id"]] + f["entities"])
    for j in spec["journeys"]:
        add("journey", f"{j['name']}: {' → '.join(j['steps'])}", [j["id"]] + j["features"])
    for s in spec["screens"]:
        add("ui", f"{s['title']} renders in light{' and dark' if 'dark' in spec['design']['color'] else ''} theme with tokens from DESIGN_SYSTEM.md", [s["id"]])
    for p in spec["permissions"]:
        if p["runtime"]:
            add("privacy", f"Denying {p['name'].rsplit('.', 1)[-1]} keeps the app usable and explains why it is needed", [p["id"]] + p["features"])
    for e in spec["entities"]:
        if e["sensitive"]:
            add("security", f"{e['name']} is encrypted at rest and never written to logs", [e["id"]])
    if spec["architecture"]["data_strategy"]["name"] == "offline_first_sync":
        add("integration", "Changes made offline sync once, without duplicates, when the connection returns",
            [e["id"] for e in spec["entities"]])
    add("accessibility", f"Text contrast meets the ratios in DESIGN_SYSTEM.md; touch targets are at least {spec['design']['touch_target']} dp; screen reader labels on every control",
        [s["id"] for s in spec["screens"]])
    for d in spec["dependencies"]:
        if d["status"] == "auto":
            add("release", f"Dependency {d['id']} ({', '.join(p['name'] for p in d['packages'])}) is pinned, licence-checked and free of known vulnerabilities", [d["id"]])
    add("privacy", "Manifest permissions equal the permission register; Data Safety answers match SECURITY_PRIVACY.md",
        [p["id"] for p in spec["permissions"]])
    add("release", f"Signed release builds with minSdk {spec['release']['min_sdk']} / targetSdk {spec['release']['target_sdk']} and the app's own signing certificate",
        [])
    return tests
