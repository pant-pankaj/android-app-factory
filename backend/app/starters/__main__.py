"""Write a generated project and its workflow to a folder (used by the template smoke test).

    python -m app.starters <technology> <package_id> "<App name>" <output_dir> [brief.json]

With a brief, the project is generated from that brief's specification (as the Factory
does for real apps) and the eight specification files are written at the project root, with the
specification itself in .factory/spec.json. Pass
`auto` as the technology to use the specification's own choice; any other technology
is recorded as an override. Without a brief, the old fixed starter is written.
"""

import json
import sys
from pathlib import Path

from app.starters import TECHNOLOGIES


def main(argv: list[str]) -> int:
    technology, package_id, app_name, output, *rest = argv
    root = Path(output)
    files: dict[str, str]
    if rest:
        from app.specs.brief import ClientBrief
        from app.specs.consistency import check_project, report
        from app.specs.decide import build_spec
        from app.specs.render import render_documents, render_readme

        brief = ClientBrief.model_validate_json(Path(rest[0]).read_text(encoding="utf-8"))
        override = None if technology == "auto" else technology
        spec = build_spec(brief, override, "Starter template smoke test of this technology" if override else None)
        technology = spec["technology"]["choice"]
        docs = render_documents(spec, {"package_id": package_id})
        result = report(spec, docs)
        files = TECHNOLOGIES[technology].files(package_id, app_name, spec=spec)
        problems = result["problems"] + check_project(spec, files)
        if problems:
            print("\n".join(problems), file=sys.stderr)
            return 1
        docs = {(".factory/spec.json" if n == "spec.json" else n): t for n, t in docs.items()}
        files = {**files, **docs, "README.md": render_readme(spec)}
        print(json.dumps({"technology": technology}))
    else:
        files = TECHNOLOGIES[technology].files(package_id, app_name)
    for relative, content in {**files, ".github/workflows/android-build.yml": TECHNOLOGIES[technology].workflow()}.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
