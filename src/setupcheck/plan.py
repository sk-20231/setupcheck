"""The plan file: the setup steps of one repository, written as data.

A plan is a YAML file. A person writes it today; a later version of setupcheck will create it
from the README. Example::

    name: langextract
    repo: https://github.com/google/langextract
    commit: e086340b154a7f377946f6ca1679b518a588b15a
    steps:
      - use: python
      - run: git clone https://github.com/google/langextract.git
        source: "README.md > Installation > From Source"
      - run: cd langextract
      - pin: true
      - id: pip-basic
        run: pip install -e .
        source: "README.md > Installation > From Source"
      - run: pnpm dev
        skip: starts a server that never ends
    fixes:
      - for: pip-basic
        insert_before: python3 -m venv .venv && . .venv/bin/activate
        readme_change: Create and activate a virtual environment before the pip commands.

Kinds of step:

* ``readme``  : a command copied exactly from the README (the default for ``run:``).
* ``prereq``  : a tool that the README names as a requirement (every ``use:`` step).
* ``implied`` : a step that every reader must do but the README does not write, for example
  ``git clone`` before a build command (``pin: true`` is also implied).
* ``fix``     : a correction under test. Only :func:`apply_fixes` creates these.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import yaml

from .installers import resolve_use

KINDS = ("readme", "prereq", "implied")
DEFAULT_IMAGE = "ubuntu:24.04"
_ID = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_COMMIT = re.compile(r"^[0-9a-f]{7,40}$")
# The name becomes a folder name, and the image becomes an argument of "docker run".
# Both are limited to safe characters, so a plan cannot write outside the output folder
# and cannot pass an option to Docker.
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_IMAGE = re.compile(r"^[a-z0-9][a-z0-9._/:@-]*$")
# "git clone git@github.com:owner/repo.git" or "git clone ssh://...". Such an address needs the
# reader's own SSH key, and a clean machine has none. The step would fail for that reason only,
# and the report would blame the document (the real case: sqlite-utils, 2026-12-05).
_SSH_CLONE = re.compile(r"\bgit\s+clone\b[^\n;&|]*\s(?:ssh://|[A-Za-z0-9._-]+@[A-Za-z0-9.-]+:)")
_SSH_MESSAGE = (
    "'git clone' with an SSH address needs the reader's own SSH key, and the clean machine has none. "
    "Use the https address (for example https://github.com/owner/repo.git) and name the SSH address in 'source'"
)


def pin_command(commit: str) -> str:
    """The command of a ``pin: true`` step: check out the fixed commit.

    After ``git clone``, git is on a branch (for example ``main``) that tracks ``origin/main``.
    This command moves that branch to the fixed commit, so git stays on the branch, as it is for a
    real contributor. A plain ``git checkout <commit>`` leaves git "detached" (on no branch), and
    some test suites fail in that state (the real case: git-cliff, 2026-12-05). When git is already
    detached, for example after ``git clone --branch <tag>``, the plain checkout is used.
    """
    return (
        f'if b="$(git symbolic-ref -q --short HEAD)"; then git checkout -q -B "$b" {commit}; '
        f"else git checkout -q {commit}; fi"
    )


class PlanError(ValueError):
    """The plan file is not valid. The message says what to change."""


@dataclass(frozen=True)
class Step:
    id: str
    kind: str
    run: str
    source: str = ""
    skip: str = ""  # a reason; when it is not empty, the step is recorded but not run
    timeout: int | None = None  # seconds; None = the default of the run


@dataclass(frozen=True)
class Fix:
    for_step: str  # the step that fails without this correction
    action: str  # "insert_before" or "replace"
    target: str  # the step that is changed (for insert_before: the same as for_step)
    run: str
    readme_change: str


@dataclass(frozen=True)
class Plan:
    name: str
    repo: str
    commit: str
    image: str
    steps: tuple[Step, ...]
    fixes: tuple[Fix, ...]

    def fix_for(self, step_id: str, exclude: tuple[Fix, ...] = ()) -> Fix | None:
        """The first correction for this step that is not yet in ``exclude``."""
        for fix in self.fixes:
            if fix.for_step == step_id and fix not in exclude:
                return fix
        return None


def load_plan(path: str | Path) -> Plan:
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise PlanError(f"cannot read {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise PlanError(f"{path} is not valid YAML: {exc}") from exc
    return parse_plan(data, default_name=path.stem)


def parse_plan(data: Any, default_name: str = "plan") -> Plan:
    if not isinstance(data, dict):
        raise PlanError("the plan must be a mapping with the keys 'repo' and 'steps'")

    unknown = set(data) - {"name", "repo", "commit", "image", "steps", "fixes"}
    if unknown:
        raise PlanError(f"unknown key(s) at the top of the plan: {', '.join(sorted(unknown))}")

    name = _text(data, "name", "the plan") or default_name
    if not _NAME.match(name):
        raise PlanError(f"'name' may contain only letters, digits, '.', '-' and '_', not '{name}'")
    image = _text(data, "image", "the plan") or DEFAULT_IMAGE
    if not _IMAGE.match(image):
        raise PlanError(f"'image' must be the name of a Docker image, for example 'ubuntu:24.04', not '{image}'")
    repo = _text(data, "repo", "the plan")
    if not repo:
        raise PlanError("the plan needs 'repo': the address of the repository")
    commit = _text(data, "commit", "the plan")
    if commit and not _COMMIT.match(commit):
        raise PlanError(f"'commit' must be a git commit id (7 to 40 hex characters), not '{commit}'")

    raw_steps = data.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        raise PlanError("the plan needs 'steps': a list with at least one step")

    steps: list[Step] = []
    seen: set[str] = set()
    for number, raw in enumerate(raw_steps, start=1):
        step = _parse_step(raw, number, commit)
        if step.id in seen:
            raise PlanError(f"step {number}: the id '{step.id}' is used two times")
        seen.add(step.id)
        steps.append(step)

    if not any(s.kind == "readme" and not s.skip for s in steps):
        raise PlanError("the plan has no README step to run (a 'run:' step without 'kind' and without 'skip')")

    fixes = tuple(_parse_fix(raw, number, seen) for number, raw in enumerate(data.get("fixes") or [], start=1))
    return Plan(
        name=name,
        repo=repo,
        commit=commit,
        image=image,
        steps=tuple(steps),
        fixes=fixes,
    )


def apply_fixes(plan: Plan, fixes: tuple[Fix, ...]) -> tuple[Step, ...]:
    """The steps of the plan with the given corrections applied."""
    steps = list(plan.steps)
    for fix in fixes:
        index = next(i for i, s in enumerate(steps) if s.id == fix.target)
        if fix.action == "replace":
            steps[index] = replace(steps[index], kind="fix", run=fix.run, source="correction: " + fix.readme_change)
        else:
            steps.insert(
                index,
                Step(id=f"fix-before-{fix.target}", kind="fix", run=fix.run, source="correction: " + fix.readme_change),
            )
    return tuple(steps)


# ---- details ----


def _text(mapping: dict, key: str, where: str) -> str:
    value = mapping.get(key)
    if value is None:
        return ""
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        raise PlanError(f"{where}: '{key}' must be text")
    return str(value).strip()


def _parse_step(raw: Any, number: int, commit: str) -> Step:
    where = f"step {number}"
    if not isinstance(raw, dict):
        raise PlanError(f"{where}: a step must be a mapping, for example '- run: make build'")

    unknown = set(raw) - {"id", "run", "use", "pin", "kind", "source", "skip", "timeout"}
    if unknown:
        raise PlanError(f"{where}: unknown key(s): {', '.join(sorted(unknown))}")

    forms = [key for key in ("run", "use", "pin") if raw.get(key) not in (None, False, "")]
    if len(forms) != 1:
        raise PlanError(f"{where}: write exactly one of 'run', 'use' or 'pin: true'")

    step_id = _text(raw, "id", where) or f"s{number}"
    if not _ID.match(step_id):
        raise PlanError(f"{where}: the id '{step_id}' may contain only a-z, 0-9, '-' and '_'")

    timeout = raw.get("timeout")
    if timeout is not None and (isinstance(timeout, bool) or not isinstance(timeout, int) or timeout <= 0):
        raise PlanError(f"{where}: 'timeout' must be a number of seconds greater than 0")

    source = _text(raw, "source", where)
    skip = _text(raw, "skip", where)
    kind = _text(raw, "kind", where)

    if forms[0] == "pin":
        if not commit:
            raise PlanError(f"{where}: 'pin: true' needs 'commit' at the top of the plan")
        return Step(step_id, "implied", pin_command(commit), source or "fixed commit, so the run can be repeated")

    if forms[0] == "use":
        name = _text(raw, "use", where)
        try:
            command = resolve_use(name)
        except ValueError as exc:
            raise PlanError(f"{where}: {exc}") from exc
        if kind and kind != "prereq":
            raise PlanError(f"{where}: a 'use' step is always of kind 'prereq'")
        return Step(step_id, "prereq", command, source or f"requirement: {name}", skip, timeout)

    command = raw["run"]
    if not isinstance(command, str) or not command.strip():
        raise PlanError(f"{where}: 'run' must be a command as text")
    kind = kind or "readme"
    if kind not in KINDS:
        raise PlanError(f"{where}: 'kind' must be one of {', '.join(KINDS)}")
    if not skip and _SSH_CLONE.search(command):
        raise PlanError(f"{where}: {_SSH_MESSAGE}")
    return Step(step_id, kind, command.strip(), source, skip, timeout)


def _parse_fix(raw: Any, number: int, step_ids: set[str]) -> Fix:
    where = f"fix {number}"
    if not isinstance(raw, dict):
        raise PlanError(f"{where}: a fix must be a mapping")

    unknown = set(raw) - {"for", "insert_before", "replace", "run", "use", "readme_change"}
    if unknown:
        raise PlanError(f"{where}: unknown key(s): {', '.join(sorted(unknown))}")

    for_step = _text(raw, "for", where)
    if for_step not in step_ids:
        raise PlanError(f"{where}: 'for' must be the id of a step; '{for_step}' is not one")

    readme_change = _text(raw, "readme_change", where)
    if not readme_change:
        raise PlanError(f"{where}: 'readme_change' is needed: say in words what the README should change")

    has_insert = raw.get("insert_before") not in (None, "")
    has_replace = raw.get("replace") not in (None, "")
    if has_insert == has_replace:
        raise PlanError(f"{where}: write exactly one of 'insert_before' or 'replace'")

    if has_insert:
        if raw.get("run") or raw.get("use"):
            raise PlanError(f"{where}: with 'insert_before', write the command directly after 'insert_before:'")
        command = raw["insert_before"]
        if not isinstance(command, str) or not command.strip():
            raise PlanError(f"{where}: 'insert_before' must be a command as text")
        if _SSH_CLONE.search(command):
            raise PlanError(f"{where}: {_SSH_MESSAGE}")
        return Fix(for_step, "insert_before", for_step, command.strip(), readme_change)

    target = _text(raw, "replace", where)
    if target not in step_ids:
        raise PlanError(f"{where}: 'replace' must be the id of a step; '{target}' is not one")
    has_run = raw.get("run") not in (None, "")
    has_use = raw.get("use") not in (None, "")
    if has_run == has_use:
        raise PlanError(f"{where}: with 'replace', write exactly one of 'run' or 'use'")
    if has_use:
        try:
            command = resolve_use(_text(raw, "use", where))
        except ValueError as exc:
            raise PlanError(f"{where}: {exc}") from exc
    else:
        command = raw["run"]
        if not isinstance(command, str) or not command.strip():
            raise PlanError(f"{where}: 'run' must be a command as text")
        if _SSH_CLONE.search(command):
            raise PlanError(f"{where}: {_SSH_MESSAGE}")
    return Fix(for_step, "replace", target, command.strip(), readme_change)
