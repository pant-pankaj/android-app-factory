"""What every technology's generator reads from an approved specification.

The generators share this reading step only. What they produce (theme files, layout,
navigation, dependency manifest, permissions) is written from the values below, so two
apps with different specifications get different projects.
"""

from __future__ import annotations

import json
import re


def plan(spec: dict, technology: str) -> dict:
    colors = spec["design"]["color"]
    light = colors.get("light")
    dark = colors.get("dark")
    features = {f["id"]: f for f in spec["features"]}
    screens = []
    for s in spec["screens"]:
        screens.append({
            "id": s["id"], "key": s["key"], "title": s["title"], "purpose": s["purpose"], "top_level": s["top_level"],
            "features": [{"id": fid, "name": features[fid]["name"]} for fid in s["features"]],
        })
    packages: list[dict] = []
    seen: set[str] = set()
    for d in spec["dependencies"]:
        if d["status"] != "auto":
            continue
        for p in d["packages"]:
            if p["name"] not in seen:
                seen.add(p["name"])
                packages.append({**p, "dependency": d["id"]})
    return {
        "technology": technology,
        "label": spec["app"]["name"],
        "screens": screens,
        "top": [s for s in screens if s["top_level"]] or screens[:1],
        "navigation": spec["architecture"]["navigation"]["pattern"],
        "light": light,
        "dark": dark,
        "theme_mode": spec["design"]["dark_mode"],
        "typography": spec["design"]["typography"],
        "shape": spec["design"]["shape"],
        "spacing": spec["design"]["spacing"],
        "touch": spec["design"]["touch_target"],
        "packages": packages,
        "permissions": [p["name"] for p in spec["permissions"]],
        "needs": {d["need"] for d in spec["dependencies"]},
        "min_sdk": spec["release"]["min_sdk"],
        "target_sdk": spec["release"]["target_sdk"],
        "languages": spec["app"]["languages"],
    }


def factory_android_json(p: dict, **extra: object) -> str:
    """Build settings the release workflow applies when it generates the Android folder."""
    body = {"min_sdk": p["min_sdk"], "permissions": p["permissions"], **extra}
    return json.dumps(body, indent=2) + "\n"


def screen_note(screen: dict) -> str:
    feats = ", ".join(f"{f['id']} {f['name']}" for f in screen["features"]) or "app settings"
    return f"Placeholder for {screen['id']} ({feats}). Build it from spec/APP_SPEC.md."


def android_string(text: str) -> str:
    text = text.replace("\\", "\\\\").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = text.replace("'", "\\'").replace('"', '\\"').replace("@", "\\@").replace("?", "\\?")
    return text


def java_string(text: str) -> str:
    return json.dumps(text)


def ident(text: str) -> str:
    words = [w for w in re.split(r"[^A-Za-z0-9]+", text) if w]
    name = "".join(w[:1].upper() + w[1:] for w in words) or "App"
    return name if name[0].isalpha() else "App" + name
