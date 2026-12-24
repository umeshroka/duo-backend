"""Checks on the automatic test setup itself.

1. Every Python requirements file pins each package to one exact version
   (==), as decided 21 Dec 2026.
2. The GitHub Actions workflow runs on every branch push and runs the api,
   worker, db and repo-check tests, the db and api tests on Postgres 16 +
   pgvector, all with the same Python version and with no secrets.
"""

import re
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
WORKFLOW = REPO / ".github" / "workflows" / "tests.yml"
SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__"}

# A package line: a name, optional [extras], then exactly "==" and a version.
PINNED = re.compile(r"^[A-Za-z0-9._-]+(\[[A-Za-z0-9,._-]+\])?==[A-Za-z0-9.+!-]+$")


def requirements_files():
    return sorted(
        path
        for path in REPO.rglob("requirements*.txt")
        if not SKIP_DIRS.intersection(path.relative_to(REPO).parts)
    )


def package_lines(path):
    for raw in path.read_text().splitlines():
        line = raw.split("#", 1)[0].strip()
        if line and not line.startswith("-r "):
            yield line


def load_workflow():
    data = yaml.safe_load(WORKFLOW.read_text())
    # YAML reads the bare word `on` as True, so look under both keys.
    data["on"] = data.get("on", data.get(True))
    return data


def test_every_suite_has_a_requirements_file():
    found = {str(p.relative_to(REPO)) for p in requirements_files()}
    for expected in (
        "services/api/requirements-dev.txt",
        "services/worker/requirements-dev.txt",
        "db/requirements-dev.txt",
        "ci/requirements-dev.txt",
    ):
        assert expected in found


@pytest.mark.parametrize(
    "path", requirements_files(), ids=lambda p: str(p.relative_to(REPO))
)
def test_requirements_pin_exact_versions(path):
    loose = [line for line in package_lines(path) if not PINNED.match(line)]
    assert loose == [], f"{path.relative_to(REPO)}: not pinned with ==: {loose}"


def test_pin_check_rejects_loose_versions():
    assert PINNED.match("fastapi==0.168.4")
    assert PINNED.match("uvicorn[standard]==0.58.0")
    for loose in ("fastapi", "pytest>=8", "fastapi>=0.115,<1", "httpx~=0.29"):
        assert not PINNED.match(loose)


def test_workflow_runs_on_every_branch_push():
    trigger = load_workflow()["on"]
    assert trigger["push"]["branches"] == ["**"]


def test_workflow_runs_every_suite_in_its_folder():
    jobs = load_workflow()["jobs"]
    folders = {
        name: job["defaults"]["run"]["working-directory"] for name, job in jobs.items()
    }
    assert folders == {
        "api": "services/api",
        "worker": "services/worker",
        "db": "db",
        "repo-checks": "ci",
    }
    for name, job in jobs.items():
        commands = [step["run"] for step in job["steps"] if "run" in step]
        assert commands == ["pip install -r requirements-dev.txt", "pytest"], name


def test_workflow_uses_one_python_version():
    data = load_workflow()
    assert data["env"]["PYTHON_VERSION"] == "3.13"
    for name, job in data["jobs"].items():
        setups = [s for s in job["steps"] if s.get("uses", "").startswith("actions/setup-python@")]
        assert len(setups) == 1, name
        assert setups[0]["with"]["python-version"] == "${{ env.PYTHON_VERSION }}"


@pytest.mark.parametrize("job_name", ["db", "api"])
def test_database_tests_use_throwaway_postgres_16_with_pgvector(job_name):
    job = load_workflow()["jobs"][job_name]
    postgres = job["services"]["postgres"]
    assert postgres["image"] == "pgvector/pgvector:pg16"
    assert job["env"]["TEST_DATABASE_URL"].endswith("@localhost:5432/postgres")


def test_workflow_uses_no_secrets_and_reads_only():
    text = WORKFLOW.read_text()
    assert "secrets." not in text
    assert load_workflow()["permissions"] == {"contents": "read"}
