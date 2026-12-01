"""Run a plan, and prove each correction by a replay in a new clean container.

One *pass* = one new container, the baseline, then every step in order until the first failure.

1. Pass 1 runs the steps exactly as written.
2. When a README step fails and the plan has a correction for that step, the next pass starts
   from zero in a new container, with the correction applied.
3. This repeats until a pass finishes without a failure, or a failure has no correction.

So a correction is never tested on a machine that an earlier failure already changed. The proof rule:
a correction is *confirmed* when the step failed without it and passed with it; it is
*confirmed by a full replay* when the whole final pass finished without any failure.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import envcheck
from .installers import BASELINE
from .plan import Fix, Plan, Step, apply_fixes
from .sandbox import Sandbox, SandboxError

# Outcomes of a whole run.
PASS = "pass"  # every step works as written
PASS_WITH_FIXES = "pass_with_fixes"  # works only with the corrections; all proven by a full replay
FAIL = "fail"  # a README step fails, and no correction makes the run complete
COULD_NOT_TEST = "could_not_test"  # the environment stopped the run (network, disk, time, display)
HARNESS_ERROR = "harness_error"  # setupcheck itself failed

_BASELINE_STEP = Step(id="baseline", kind="prereq", run=BASELINE, source="setupcheck: a fresh developer machine")


@dataclass(frozen=True)
class Limits:
    step_seconds: int = 1800
    total_seconds: int = 3600
    max_passes: int = 5


@dataclass
class StepResult:
    step_id: str
    kind: str
    command: str
    source: str
    status: str  # "passed", "failed", "skipped"
    exit_code: int | None = None
    seconds: float = 0.0
    cause: str = ""
    detail: str = ""
    log_file: str = ""
    log_tail: str = ""


@dataclass
class PassResult:
    number: int
    fixes: tuple[Fix, ...]
    steps: list[StepResult] = field(default_factory=list)

    @property
    def failure(self) -> StepResult | None:
        return next((s for s in self.steps if s.status == "failed"), None)

    def status_of(self, step_id: str) -> str:
        return next((s.status for s in self.steps if s.step_id == step_id), "not_run")


@dataclass
class FixResult:
    fix: Fix
    step_passed: bool  # the step that failed before now passes
    replay_passed: bool  # the whole final pass finished without a failure


@dataclass
class RunResult:
    plan: Plan
    outcome: str
    passes: list[PassResult]
    fixes: list[FixResult]
    seconds: float
    message: str = ""

    @property
    def first_failure(self) -> StepResult | None:
        """The first failure of the steps as written (pass 1)."""
        return self.passes[0].failure if self.passes else None

    @property
    def last_failure(self) -> StepResult | None:
        return self.passes[-1].failure if self.passes else None


def run_plan(
    plan: Plan,
    make_sandbox: Callable[[str], Sandbox],
    out_dir: Path,
    limits: Limits = Limits(),
    progress: Callable[[str], None] = lambda text: None,
) -> RunResult:
    started = time.monotonic()
    deadline = started + limits.total_seconds
    passes: list[PassResult] = []
    active: tuple[Fix, ...] = ()
    message = ""

    while True:
        number = len(passes) + 1
        progress(f"pass {number}" + (f" with {len(active)} correction(s)" if active else " (steps as written)"))
        try:
            current = _run_pass(plan, active, number, make_sandbox, out_dir, limits, deadline, progress)
        except SandboxError as exc:
            message = str(exc)
            passes.append(PassResult(number, active))
            break
        passes.append(current)

        failure = current.failure
        if failure is None or failure.kind != "readme" or failure.cause != envcheck.DOCUMENTATION:
            break
        fix = plan.fix_for(failure.step_id, exclude=active)
        if fix is None:
            break
        if number >= limits.max_passes:
            message = f"stopped after {limits.max_passes} passes"
            break
        active = (*active, fix)

    last = passes[-1]
    fix_results = [
        FixResult(fix, last.status_of(fix.for_step) == "passed", last.failure is None and not message)
        for fix in last.fixes
    ]
    return RunResult(plan, _outcome(passes, message), passes, fix_results, time.monotonic() - started, message)


def _run_pass(plan, fixes, number, make_sandbox, out_dir, limits, deadline, progress) -> PassResult:
    result = PassResult(number, fixes)
    steps = (_BASELINE_STEP, *apply_fixes(plan, fixes))
    sandbox = make_sandbox(plan.image)
    sandbox.start()
    try:
        for index, step in enumerate(steps):
            record = StepResult(step.id, step.kind, step.run, step.source, "skipped")
            result.steps.append(record)
            if step.skip:
                record.detail = step.skip
                continue

            remaining = int(deadline - time.monotonic())
            if remaining <= 0:
                record.status, record.cause = "failed", envcheck.TIME_LIMIT
                record.detail = f"the time limit of the whole run ({limits.total_seconds} seconds) ended before this step"
                break

            progress(f"  [{step.kind}] {step.id}: {_first_line(step.run)}")
            log_path = out_dir / f"pass-{number}" / f"{index:02d}-{step.id}.log"
            done = sandbox.run(step.run, min(step.timeout or limits.step_seconds, remaining), log_path)
            record.exit_code, record.seconds, record.log_file = done.exit_code, done.seconds, str(log_path)

            if done.exit_code == 0 and not done.timed_out:
                record.status = "passed"
                continue

            log_text = envcheck.read_log(log_path)
            cause = envcheck.classify(step.kind, done, log_text, sandbox)
            record.status, record.cause, record.detail = "failed", cause.code, cause.detail
            record.log_tail = envcheck.tail(log_text)
            progress(f"  FAILED (exit code {done.exit_code}): {cause.detail}")
            break
    finally:
        sandbox.stop()
    return result


def _outcome(passes: list[PassResult], message: str) -> str:
    last = passes[-1]
    failure = last.failure
    if failure is None:
        if not last.steps:  # the container could not be started
            return HARNESS_ERROR
        return PASS if not last.fixes else PASS_WITH_FIXES
    if failure.cause in envcheck.COULD_NOT_TEST or failure.cause == envcheck.UNCLEAR:
        return COULD_NOT_TEST
    if failure.cause == envcheck.HARNESS:
        return HARNESS_ERROR
    return FAIL


def _first_line(command: str) -> str:
    lines = command.strip().splitlines()
    return lines[0][:100] + (" ..." if len(lines) > 1 or len(lines[0]) > 100 else "")
