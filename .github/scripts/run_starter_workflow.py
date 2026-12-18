"""Run the `run:` steps of a generated starter workflow locally on a GitHub runner.

Used by .github/workflows/starter-templates.yml to prove each technology's starter
project really builds and signs. `uses:` steps are skipped (the calling job sets up the
same tools first); `${{ secrets.* }}`, `${{ vars.* }}` and `inputs.build_type` are filled
in from the arguments, and values written to $GITHUB_ENV carry over between steps.

    python run_starter_workflow.py <project_dir> <apk|aab> KEY=VALUE...
"""

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml


def main() -> int:
    project, build_type, *pairs = sys.argv[1:]
    values = dict(pair.split("=", 1) for pair in pairs)
    workflow = yaml.safe_load((Path(project) / ".github/workflows/android-build.yml").read_text())
    job = workflow["jobs"]["release"]

    def expand(text: str) -> str:
        def repl(match: re.Match) -> str:
            expr = match.group(1).strip()
            if expr == "inputs.build_type":
                return build_type
            kind, _, name = expr.partition(".")
            if kind in {"secrets", "vars"}:
                return values.get(name, "")
            return match.group(0)
        return re.sub(r"\$\{\{(.*?)\}\}", repl, str(text))

    env = {**os.environ, **{k: expand(v) for k, v in (job.get("env") or {}).items()}}
    github_env = Path(tempfile.mkstemp(prefix="github-env-")[1])
    for step in job["steps"]:
        name = step.get("name") or step.get("uses")
        condition = step.get("if")
        if condition and condition not in {"always()", f"inputs.build_type == '{build_type}'"}:
            print(f"--- skip (condition): {name}")
            continue
        if "uses" in step or "run" not in step:
            print(f"--- skip (uses): {name}")
            continue
        print(f"--- run: {name}", flush=True)
        step_env = {**env, **{k: expand(v) for k, v in (step.get("env") or {}).items()}, "GITHUB_ENV": str(github_env)}
        cwd = Path(project) / step.get("working-directory", ".")
        result = subprocess.run(["bash", "-e", "-c", expand(step["run"])], cwd=cwd, env=step_env)
        if result.returncode:
            print(f"::error::Step failed: {name}")
            return result.returncode
        for line in github_env.read_text().splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                env[key] = value
    return 0


if __name__ == "__main__":
    sys.exit(main())
