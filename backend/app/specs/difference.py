"""Difference check: does a new app closely match an earlier one without a stated reason?

Sharing a technology or a mature library is normal when both briefs call for it, so a
single shared trait is never flagged. A finding is raised when an app matches an earlier
app on several traits at once (stack, dependency set, look, structure, permissions) or
has nearly the same name or purpose. Each finding must be answered with a reason before
the specification can be approved, or the brief changed. The point is that every app is
designed for its own client, not to hide who built it.
"""

from __future__ import annotations

from difflib import SequenceMatcher

from app.specs.tokens import distance


def _packages(spec: dict) -> set[str]:
    return {p["name"] for d in spec["dependencies"] if d["status"] == "auto" for p in d["packages"]}


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def _ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()


def compare(spec: dict, other: dict) -> list[str]:
    """Traits the two specifications share, in plain words."""
    shared: list[str] = []
    if spec["technology"]["choice"] == other["technology"]["choice"]:
        shared.append(f"same technology ({spec['technology']['choice']})")
    mine, theirs = _packages(spec), _packages(other)
    if len(mine | theirs) >= 2 and _jaccard(mine, theirs) >= 0.75:
        shared.append(f"nearly the same dependency set ({len(mine & theirs)} of {len(mine | theirs)} packages)")
    d1, d2 = spec["design"], other["design"]
    if distance(d1["brand_primary"], d2["brand_primary"]) < 12 and d1["personality"] == d2["personality"]:
        shared.append(f"same look (primary {d1['brand_primary']} vs {d2['brand_primary']}, both {d1['personality']})")
    titles1 = {s["key"] for s in spec["screens"]}
    titles2 = {s["key"] for s in other["screens"]}
    if (spec["architecture"]["navigation"]["pattern"] == other["architecture"]["navigation"]["pattern"]
            and _jaccard(titles1, titles2) >= 0.6):
        shared.append("same navigation and screens")
    p1 = {p["name"] for p in spec["permissions"]}
    p2 = {p["name"] for p in other["permissions"]}
    if p1 and p1 == p2:
        shared.append("identical permission list")
    if _ratio(spec["app"]["name"], other["app"]["name"]) >= 0.8:
        shared.append(f"similar name ('{spec['app']['name']}' vs '{other['app']['name']}')")
    if _ratio(spec["app"]["purpose"], other["app"]["purpose"]) >= 0.6:
        shared.append("similar purpose text")
    return shared


def findings(spec: dict, earlier: list[dict]) -> list[dict]:
    """`earlier` items: {"id", "app_name", "client", "same_client", "spec"}."""
    out = []
    for item in earlier:
        shared = compare(spec, item["spec"])
        strong = [s for s in shared if s.startswith(("similar name", "similar purpose"))]
        if len(shared) < 3 and not strong:
            continue
        who = "the same client" if item.get("same_client") else (item.get("client") or "another client")
        out.append({
            "id": item["id"],
            "app_name": item["app_name"],
            "client": item.get("client"),
            "same_client": bool(item.get("same_client")),
            "shared": shared,
            "message": (f"Looks a lot like {item['app_name']} ({who}): " + "; ".join(shared) + ". "
                        "If both clients really need this, say why. Otherwise change the brief so this app fits its own client."),
        })
    return out
