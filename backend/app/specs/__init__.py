"""Specification-first app generation.

Every new app starts from a client brief. The Factory turns the brief into one
app-specific specification (technology, architecture, design tokens, dependency
plan, permissions, data, tests, release), renders it as eight linked Markdown files,
checks that the files agree with each other, compares it with earlier apps, and only
then generates a project shaped by that specification.

    brief.py        what we ask the client
    tokens.py       design tokens from the client's brand
    catalog.py      per-technology options for each need (dependency or built-in)
    decide.py       brief -> specification (every choice carries its reason)
    render.py       specification -> APP_SPEC.md ... RELEASE.md (+ spec.json)
    consistency.py  the eight files must reference and agree with each other
    difference.py   flags close matches with earlier apps that have no stated reason
"""

from app.specs.brief import ClientBrief
from app.specs.decide import build_spec

__all__ = ["ClientBrief", "build_spec"]
