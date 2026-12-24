"""Specification-first app generation.

Every new app starts from its own eight specification files (SPEC_FILES). There are two ways
to write them:

- from an approved specification (recommended): the Factory turns a structured client brief
  into that app's specification, with every choice tied to the brief (technology, architecture,
  design tokens, dependency plan, permissions, data, tests, release), renders it as eight
  linked files, checks that they agree, compares it with earlier apps, and generates a project
  shaped by it;
- from a hand-written product brief (handwritten.py): the admin's answers are copied into the
  eight files as written.

    brief.py        what we ask the client
    tokens.py       design tokens from the client's brand
    catalog.py      per-technology options for each need (dependency or built-in)
    decide.py       brief -> specification (every choice carries its reason)
    render.py       specification -> APP_SPEC.md ... RELEASE.md (+ spec.json)
    consistency.py  the eight files must reference and agree with each other
    difference.py   flags close matches with earlier apps that have no stated reason
    handwritten.py  the eight files from a hand-written product brief
"""

from app.specs.handwritten import SPEC_FILES, spec_files

__all__ = ["SPEC_FILES", "spec_files"]
