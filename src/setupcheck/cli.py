"""The command line of setupcheck.

Exit codes of ``setupcheck run``:

* 0: every step works as written
* 1: the README needs a change (a step fails, or the steps work only with corrections)
* 2: could not test, or setupcheck itself failed
* 3: the plan file is not valid
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, report, runner
from .plan import PlanError, load_plan
from .sandbox import DockerSandbox, docker_available

_EXIT = {
    runner.PASS: 0,
    runner.PASS_WITH_FIXES: 1,
    runner.FAIL: 1,
    runner.COULD_NOT_TEST: 2,
    runner.HARNESS_ERROR: 2,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="setupcheck",
        description="Check whether the setup steps in your README still work on a clean machine, and get a tested fix for each step that does not.",
    )
    parser.add_argument("--version", action="version", version=f"setupcheck {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    check = commands.add_parser("check", help="read a plan file and show its steps, without running anything")
    check.add_argument("plan", help="path of the plan file (YAML)")

    run = commands.add_parser("run", help="run a plan in a clean Docker container")
    run.add_argument("plan", help="path of the plan file (YAML)")
    run.add_argument("--out", default="out", help="folder for logs and reports (default: out)")
    run.add_argument("--step-timeout", type=int, default=1800, help="time limit of one step, in seconds (default: 1800)")
    run.add_argument("--total-timeout", type=int, default=3600, help="time limit of the whole run, in seconds (default: 3600)")
    run.add_argument("--max-passes", type=int, default=5, help="largest number of passes (default: 5)")
    run.add_argument("--quiet", action="store_true", help="do not print progress")

    args = parser.parse_args(argv)
    try:
        plan = load_plan(args.plan)
    except PlanError as exc:
        print(f"setupcheck: invalid plan: {exc}", file=sys.stderr)
        return 3

    if args.command == "check":
        print(f"{plan.name}: {plan.repo}" + (f" at {plan.commit[:12]}" if plan.commit else ""))
        for number, step in enumerate(plan.steps, start=1):
            note = f"   (skipped: {step.skip})" if step.skip else ""
            print(f"  {number:2d}. [{step.kind:7s}] {step.id}: {step.run.splitlines()[0][:90]}{note}")
        for fix in plan.fixes:
            print(f"  correction for '{fix.for_step}' ({fix.action} {fix.target}): {fix.readme_change}")
        return 0

    if min(args.step_timeout, args.total_timeout, args.max_passes) <= 0:
        print("setupcheck: the time limits and --max-passes must be greater than 0", file=sys.stderr)
        return 3
    if not docker_available():
        print("setupcheck: the Docker service does not answer. Start Docker, then run this command again.", file=sys.stderr)
        return 2

    out_dir = Path(args.out) / plan.name
    out_dir.mkdir(parents=True, exist_ok=True)
    limits = runner.Limits(args.step_timeout, args.total_timeout, args.max_passes)
    progress = (lambda text: None) if args.quiet else (lambda text: print(text, flush=True))

    result = runner.run_plan(plan, DockerSandbox, out_dir, limits, progress)

    (out_dir / "result.json").write_text(json.dumps(report.to_dict(result), indent=2) + "\n", encoding="utf-8")
    (out_dir / "report.md").write_text(report.to_markdown(result), encoding="utf-8")
    print(f"\nOutcome: {result.outcome}. Report: {out_dir / 'report.md'}")
    return _EXIT[result.outcome]


if __name__ == "__main__":
    sys.exit(main())
