"""Write a starter project and its workflow to a folder (used by the template smoke test).

    python -m app.starters <native|flutter|maui> <package_id> "<App name>" <output_dir>
"""

import sys
from pathlib import Path

from app.starters import TECHNOLOGIES


def main(argv: list[str]) -> int:
    technology, package_id, app_name, output = argv
    module = TECHNOLOGIES[technology]
    root = Path(output)
    for relative, content in {
        **module.files(package_id, app_name),
        ".github/workflows/android-build.yml": module.workflow(),
    }.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
