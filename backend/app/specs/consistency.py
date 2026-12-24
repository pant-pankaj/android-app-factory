"""Check that one app's eight specification files agree with each other.

Two layers:
- the specification itself: every feature has a screen and a test, every dependency
  and permission is tied to a feature, every entity is classified for privacy, the
  technology and SDK levels match across sections, and all contrast pairs pass;
- the rendered Markdown: all eight files exist, each ID is defined once in its home
  file, every ID link resolves, and each file mentions the IDs it is responsible for.

A third check compares a generated project against the specification (permissions in
the manifest and packages in the dependency manifest).
"""

from __future__ import annotations

import json
import re

from app.specs.render import FILENAMES, HOME

LINK = re.compile(r"\[([A-Z]{1,3}-\d{2})\]\(([A-Z_]+\.md)#([a-z]{1,3}-\d{2})\)")
ANCHOR = re.compile(r'<a id="([a-z]{1,3}-\d{2})"></a>')


def check_spec(spec: dict) -> list[str]:
    problems: list[str] = []
    ids = {
        "F": {f["id"] for f in spec["features"]}, "R": {r["id"] for r in spec["roles"]},
        "J": {j["id"] for j in spec["journeys"]}, "S": {s["id"] for s in spec["screens"]},
        "E": {e["id"] for e in spec["entities"]}, "D": {d["id"] for d in spec["dependencies"]},
        "P": {p["id"] for p in spec["permissions"]}, "T": {t["id"] for t in spec["tests"]},
        "ADR": {a["id"] for a in spec["architecture"]["decisions"]},
    }
    known = set().union(*ids.values())

    def covered_by_tests(item: str) -> bool:
        return any(item in t["covers"] for t in spec["tests"])

    for t in spec["tests"]:
        for c in t["covers"]:
            if c not in known:
                problems.append(f"{t['id']} covers {c}, which does not exist")
    for f in spec["features"]:
        if not any(f["id"] in s["features"] for s in spec["screens"]):
            problems.append(f"{f['id']} {f['name']} is not shown on any screen (APP_SPEC.md)")
        if not covered_by_tests(f["id"]):
            problems.append(f"{f['id']} {f['name']} has no test (TEST_PLAN.md)")
        for e in f["entities"]:
            if e not in ids["E"]:
                problems.append(f"{f['id']} uses {e}, which is not in DATA_AND_API.md")
    for j in spec["journeys"]:
        if not covered_by_tests(j["id"]):
            problems.append(f"{j['id']} {j['name']} has no journey test")
    for s in spec["screens"]:
        if not covered_by_tests(s["id"]):
            problems.append(f"{s['id']} {s['title']} has no UI test")
    for d in spec["dependencies"]:
        if not d["reasons"]:
            problems.append(f"{d['id']} has no reason in TECH_STACK.md")
        for f in d["features"]:
            if f not in ids["F"]:
                problems.append(f"{d['id']} names {f}, which is not a feature")
        if d["status"] == "auto" and not covered_by_tests(d["id"]):
            problems.append(f"{d['id']} is added to the project but no release test checks it")
    for p in spec["permissions"]:
        if not p["features"]:
            problems.append(f"{p['id']} {p['name']} is not tied to a feature")
        if not p["dependencies"] or any(d not in ids["D"] for d in p["dependencies"]):
            problems.append(f"{p['id']} {p['name']} is not tied to a need in TECH_STACK.md")
        if p["runtime"] and not covered_by_tests(p["id"]):
            problems.append(f"{p['id']} {p['name']} is asked at runtime but has no denial test")
    names = [p["name"] for p in spec["permissions"]]
    if len(names) != len(set(names)):
        problems.append("A permission appears twice in the register")
    safety = {r["entity"] for r in spec["security"]["data_safety"]}
    has_secure = any(d["need"] == "secure_storage" for d in spec["dependencies"])
    for e in spec["entities"]:
        if not e["features"]:
            problems.append(f"{e['id']} {e['name']} is not used by any feature")
        if e["id"] not in safety:
            problems.append(f"{e['id']} {e['name']} is missing from the data inventory in SECURITY_PRIVACY.md")
        if e["sensitive"]:
            if not has_secure and spec["technology"]["choice"] != "maui":
                problems.append(f"{e['id']} {e['name']} is sensitive but TECH_STACK.md has no secure storage")
            if not covered_by_tests(e["id"]):
                problems.append(f"{e['id']} {e['name']} is sensitive but has no security test")
    tech = spec["technology"]
    adr1 = next((a for a in spec["architecture"]["decisions"] if a["id"] == "ADR-01"), None)
    if not adr1 or tech["label"] not in adr1["decision"]:
        problems.append("ADR-01 in ARCHITECTURE.md does not name the technology in TECH_STACK.md")
    if tech["label"] not in spec["release"]["build_pipeline"]:
        problems.append("RELEASE.md builds with a different technology than TECH_STACK.md")
    rel = spec["release"]
    if not (24 <= rel["min_sdk"] <= rel["target_sdk"] <= rel["compile_sdk"]):
        problems.append("SDK levels in RELEASE.md are out of order (min ≤ target ≤ compile)")
    for g in rel.get("gates", []):
        if g not in ids["T"]:
            problems.append(f"Release gate {g} is not in TEST_PLAN.md")
    for row in spec["design"]["contrast"]:
        if not row["passes"]:
            problems.append(f"DESIGN_SYSTEM.md: {row['foreground']} on {row['background']} ({row['mode']}) is {row['ratio']}:1, below {row['minimum']}:1")
    needs = {d["need"] for d in spec["dependencies"]}
    adr6 = next((a for a in spec["architecture"]["decisions"] if a["id"] == "ADR-06"), {"decision": ""})
    if not ({"analytics", "crash_reporting"} & needs) and spec["app"]["monetization"] != "ads" and "No analytics" not in adr6["decision"]:
        problems.append("ADR-06 allows tracking SDKs that TECH_STACK.md does not list")
    if spec["app"]["monetization"] == "ads" and not spec["security"]["ads"]:
        problems.append("Ads are planned but SECURITY_PRIVACY.md has no ads disclosure")
    return problems


def check_documents(spec: dict, docs: dict[str, str]) -> list[str]:
    problems: list[str] = []
    for name in FILENAMES:
        if not docs.get(name, "").strip():
            problems.append(f"{name} is missing or empty")
    if problems:
        return problems
    anchors: dict[str, dict[str, int]] = {}
    for name in FILENAMES:
        found: dict[str, int] = {}
        for a in ANCHOR.findall(docs[name]):
            found[a] = found.get(a, 0) + 1
        anchors[name] = found
        others = [n for n in FILENAMES if n != name]
        for other in others:
            if f"]({other})" not in docs[name] and f"]({other}#" not in docs[name]:
                problems.append(f"{name} does not link to {other}")
    for name in FILENAMES:
        for a, count in anchors[name].items():
            prefix = a.split("-")[0].upper()
            if HOME.get(prefix) != name:
                problems.append(f"{a.upper()} is defined in {name} but belongs in {HOME.get(prefix)}")
            if count > 1:
                problems.append(f"{a.upper()} is defined {count} times in {name}")
        for label, target, frag in LINK.findall(docs[name]):
            if label.lower() != frag:
                problems.append(f"{name}: link text {label} points at #{frag}")
            elif frag not in anchors.get(target, {}):
                problems.append(f"{name}: link to {label} in {target} has no target")

    def require(doc: str, items: list[str], what: str) -> None:
        for item in items:
            if f"[{item}](" not in docs[doc] and f'id="{item.lower()}"' not in docs[doc]:
                problems.append(f"{doc} does not mention {item} ({what})")

    require("APP_SPEC.md", [f["id"] for f in spec["features"]] + [s["id"] for s in spec["screens"]], "features and screens")
    require("TEST_PLAN.md", [f["id"] for f in spec["features"]], "traceability")
    require("TECH_STACK.md", [d["id"] for d in spec["dependencies"]], "dependency plan")
    require("SECURITY_PRIVACY.md", [p["id"] for p in spec["permissions"]] + [e["id"] for e in spec["entities"]], "permissions and data")
    require("DATA_AND_API.md", [e["id"] for e in spec["entities"]], "entities")
    require("ARCHITECTURE.md", [a["id"] for a in spec["architecture"]["decisions"]], "decisions")
    require("RELEASE.md", spec["release"].get("gates", []), "release gates")
    require("DESIGN_SYSTEM.md", [s["id"] for s in spec["screens"]], "screen inventory")
    if f"| minSdk | {spec['release']['min_sdk']} |" not in docs["RELEASE.md"]:
        problems.append("RELEASE.md minSdk does not match the specification")
    if spec["technology"]["label"] not in docs["TECH_STACK.md"] or spec["technology"]["label"] not in docs["ARCHITECTURE.md"]:
        problems.append("TECH_STACK.md and ARCHITECTURE.md name different technologies")
    try:
        if json.loads(docs.get("spec.json", "{}")).get("technology", {}).get("choice") != spec["technology"]["choice"]:
            problems.append("spec.json does not match the documents")
    except ValueError:
        problems.append("spec.json is not valid JSON")
    return problems


def check_project(spec: dict, files: dict[str, str]) -> list[str]:
    """The generated project must declare exactly the planned permissions and packages."""
    problems: list[str] = []
    text = "\n".join(files.values())
    for d in spec["dependencies"]:
        if d["status"] != "auto":
            continue
        for p in d["packages"]:
            if p["name"] not in text:
                problems.append(f"Project is missing {p['name']} planned in {d['id']}")
    planned = {p["name"] for p in spec["permissions"]}
    declared = set(re.findall(r"android\.permission\.[A-Z_]+", text))
    for name in sorted(planned - declared):
        problems.append(f"Project does not declare {name} from the permission register")
    for name in sorted(declared - planned):
        problems.append(f"Project declares {name}, which is not in the permission register")
    return problems


def report(spec: dict, docs: dict[str, str]) -> dict:
    problems = check_spec(spec) + check_documents(spec, docs)
    return {"ok": not problems, "problems": problems}
