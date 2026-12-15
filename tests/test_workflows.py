"""Checks the GitHub Actions workflows against `.claude/rules/github-actions.md`.

Workflows can't run locally, so these tests read the YAML and check the rules that
matter most: least-privilege permissions, timeouts, pinned official actions, the
schedule, and that only `site/data/` is ever committed.
"""

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

WORKFLOWS_DIR = Path(__file__).parents[1] / ".github" / "workflows"
WORKFLOW_FILES = sorted(WORKFLOWS_DIR.glob("*.yml"))
WORKFLOW_IDS = [path.name for path in WORKFLOW_FILES]
UPDATE_NAME = "Update immigration dashboard"
PYTHON_VERSION = "3.12"
CI_COMMANDS = ["ruff check .", "ruff format --check .", "mypy src/", "pytest"]
# An official action pinned to a major version, such as actions/checkout@v7.
OFFICIAL_ACTION = re.compile(r"actions/[\w-]+@v\d+")
# Five cron fields: a minute other than 0, one hour, and every day.
DAILY_OFF_THE_HOUR = re.compile(r"([1-5]?[1-9]|[1-5]0) ([01]?\d|2[0-3]) \* \* \*")

# Any: parsed YAML is nested dicts, lists, and scalars of mixed types.
Workflow = dict[Any, Any]


def _load(path: Path) -> Workflow:
    """Parse a workflow file."""
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _triggers(workflow: Workflow) -> dict[str, Any]:
    """Return the `on:` block. YAML 1.1 reads the bare key `on` as the boolean True."""
    triggers = workflow.get("on", workflow.get(True))
    assert isinstance(triggers, dict)
    return triggers


def _steps(workflow: Workflow) -> list[dict[str, Any]]:
    """Return every step of every job."""
    return [step for job in workflow["jobs"].values() for step in job.get("steps", [])]


def _job_running(workflow: Workflow, command: str) -> dict[str, Any]:
    """Return the only job with a `run:` step that contains `command`."""
    jobs = [
        job
        for job in workflow["jobs"].values()
        if any(command in step.get("run", "") for step in job.get("steps", []))
    ]
    assert len(jobs) == 1, f"expected one job running {command!r}"
    return jobs[0]


@pytest.fixture(scope="module")
def update() -> Workflow:
    """Parse update.yml once."""
    return _load(WORKFLOWS_DIR / "update.yml")


def test_both_workflows_exist() -> None:
    """CI and the update workflow are both present (SPEC A1, A2)."""
    assert WORKFLOW_IDS == ["ci.yml", "update.yml"]


@pytest.mark.parametrize("path", WORKFLOW_FILES, ids=WORKFLOW_IDS)
def test_workflow_starts_with_a_comment(path: Path) -> None:
    """Every workflow opens with a comment that explains it."""
    assert path.read_text(encoding="utf-8").startswith("# ")


@pytest.mark.parametrize("path", WORKFLOW_FILES, ids=WORKFLOW_IDS)
def test_workflow_defaults_to_read_only(path: Path) -> None:
    """The top-level token can only read; jobs ask for more only when they need it."""
    assert _load(path)["permissions"] == {"contents": "read"}


@pytest.mark.parametrize("path", WORKFLOW_FILES, ids=WORKFLOW_IDS)
def test_every_job_has_a_timeout(path: Path) -> None:
    """A stuck job stops instead of running for GitHub's six-hour maximum."""
    for name, job in _load(path)["jobs"].items():
        assert isinstance(job.get("timeout-minutes"), int), name


@pytest.mark.parametrize("path", WORKFLOW_FILES, ids=WORKFLOW_IDS)
def test_only_official_actions_pinned_to_a_major_version(path: Path) -> None:
    """Every action comes from `actions/` and is pinned to a major version."""
    uses = [step["uses"] for step in _steps(_load(path)) if "uses" in step]
    assert uses
    assert [action for action in uses if not OFFICIAL_ACTION.fullmatch(action)] == []


@pytest.mark.parametrize("path", WORKFLOW_FILES, ids=WORKFLOW_IDS)
def test_scripts_never_use_event_data_directly(path: Path) -> None:
    """Event fields can carry attacker-controlled text, so scripts must not inline them."""
    for step in _steps(_load(path)):
        assert "github.event" not in step.get("run", "")


@pytest.mark.parametrize("path", WORKFLOW_FILES, ids=WORKFLOW_IDS)
def test_python_version(path: Path) -> None:
    """Every workflow uses the project's Python version."""
    versions = [
        step["with"]["python-version"]
        for step in _steps(_load(path))
        if step.get("uses", "").startswith("actions/setup-python@")
    ]
    assert versions == [PYTHON_VERSION]


def test_ci_runs_the_project_checks() -> None:
    """CI runs on every push and pull request, with the same checks as CLAUDE.md (A2)."""
    ci = _load(WORKFLOWS_DIR / "ci.yml")
    assert set(_triggers(ci)) == {"push", "pull_request"}
    runs = [step.get("run", "") for step in _steps(ci)]
    for command in CI_COMMANDS:
        assert command in runs
    assert all("python -m tracker" not in run for run in runs), "CI must not hit real sites"


def test_update_name_and_triggers(update: Workflow) -> None:
    """The update workflow has the name the README uses, and runs daily and by hand (A1)."""
    assert update["name"] == UPDATE_NAME
    triggers = _triggers(update)
    assert set(triggers) == {"schedule", "workflow_dispatch"}
    crons = [entry["cron"] for entry in triggers["schedule"]]
    assert len(crons) == 1
    assert DAILY_OFF_THE_HOUR.fullmatch(crons[0]), crons[0]


def test_update_never_runs_twice_at_once(update: Workflow) -> None:
    """Two runs would both push, so a second run waits instead of cancelling the first."""
    assert update["concurrency"]["cancel-in-progress"] is False


def test_update_commits_only_site_data(update: Workflow) -> None:
    """The commit step stages only site/data/, and commits only when something changed."""
    job = _job_running(update, "git commit")
    script = next(step["run"] for step in job["steps"] if "git commit" in step.get("run", ""))
    assert re.findall(r"git add .*", script) == ["git add site/data/"]
    assert "git diff --cached --quiet" in script
    steps = [step.get("run", "") for step in job["steps"]]
    pipeline = steps.index("python -m tracker")
    commit = next(i for i, run in enumerate(steps) if "git commit" in run)
    assert pipeline < commit, "the pipeline must run, and succeed, before the commit"


def test_update_permissions_are_least_privilege(update: Workflow) -> None:
    """Only the committing job can write code, and only the deploying job can deploy."""
    committer = _job_running(update, "git push")
    assert committer["permissions"] == {"contents": "write"}
    deployers = [
        job
        for job in update["jobs"].values()
        if any(step.get("uses", "").startswith("actions/deploy-pages@") for step in job["steps"])
    ]
    assert len(deployers) == 1
    assert deployers[0]["permissions"] == {"pages": "write", "id-token": "write"}
    assert deployers[0]["environment"]["name"] == "github-pages"
    assert deployers[0]["needs"] == "update"


def test_update_installs_without_dev_tools(update: Workflow) -> None:
    """The update job installs only the runtime package, as the rules say."""
    runs = [step.get("run", "") for step in _steps(update)]
    assert "pip install -e ." in runs


def test_update_deploys_the_site_folder(update: Workflow) -> None:
    """The Pages artifact is site/, packaged after the data commit."""
    job = _job_running(update, "git commit")
    names = [step.get("uses", step.get("run", "")) for step in job["steps"]]
    upload = next(i for i, name in enumerate(names) if name.startswith("actions/upload-pages"))
    commit = next(i for i, name in enumerate(names) if "git commit" in name)
    assert commit < upload
    assert job["steps"][upload]["with"]["path"] == "site"
