"""Run the steps of a generated project's GitHub Actions workflow, in order, on this machine.

    python scripts/run_generated_ci.py <project>

A workflow file can't be run outside GitHub, but its steps can: each `run:` command is executed in
the project folder with the environment the workflow gives it. That checks the commands and the
variables fastkiln generates. The job that calls this provides the Postgres service the workflow
declares, at the same address.
"""

import os
import subprocess
import sys
from pathlib import Path

import yaml


def main(project: Path) -> int:
    workflow = yaml.safe_load((project / ".github" / "workflows" / "ci.yml").read_text())
    for job_name, job in workflow["jobs"].items():
        job_env = {key: str(value) for key, value in job.get("env", {}).items()}
        for step in job["steps"]:
            if "run" not in step:
                continue  # `uses:` steps set up the runner; the calling job has done the same
            step_env = {key: str(value) for key, value in step.get("env", {}).items()}
            print(f"\n[{job_name}] {step.get('name', step['run'])}", flush=True)
            env = {key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"}
            done = subprocess.run(
                ["bash", "-euo", "pipefail", "-c", step["run"]],
                cwd=project,
                env=env | job_env | step_env,
                check=False,
            )
            if done.returncode != 0:
                print(f"\nstep failed with exit code {done.returncode}: {step['run']}")
                return done.returncode
    print("\nevery step of the generated workflow passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve()))
