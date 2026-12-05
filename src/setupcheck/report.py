"""Turn the recorded facts of a run into a report. No judgment happens here."""

from __future__ import annotations

from . import envcheck, runner
from .runner import PassResult, RunResult, StepResult

_HEADLINE = {
    runner.PASS: "All setup steps work as written.",
    runner.PASS_WITH_FIXES: "The setup steps work only with corrections. Each correction is proven by a full replay in a new clean container.",
    runner.FAIL: "A setup step fails, and the run could not be completed.",
    runner.COULD_NOT_TEST: "The run could not be completed because of the test environment. This says nothing about the README.",
    runner.HARNESS_ERROR: "setupcheck itself failed. This says nothing about the README.",
}

_CAUSE = {
    envcheck.DOCUMENTATION: "the documented command fails in a clean environment",
    envcheck.TIME_LIMIT: "could not test: time limit",
    envcheck.ENV_DISK: "could not test: no disk space on the test machine",
    envcheck.ENV_NETWORK: "could not test: network of the test machine",
    envcheck.ENV_DISPLAY: "could not test: needs a graphical display",
    envcheck.ENV_MEMORY: "could not test: too little memory on the test machine",
    envcheck.UNCLEAR: "unclear: a person must read the log",
    envcheck.HARNESS: "a preparation step of setupcheck failed",
    envcheck.FIX_FAILED: "the correction itself failed",
}


def to_dict(result: RunResult) -> dict:
    return {
        "plan": result.plan.name,
        "repo": result.plan.repo,
        "commit": result.plan.commit,
        "image": result.plan.image,
        "outcome": result.outcome,
        "message": result.message,
        "seconds": round(result.seconds, 1),
        "first_failure": _step_dict(result.first_failure) if result.first_failure else None,
        "fixes": [
            {
                "for_step": item.fix.for_step,
                "action": item.fix.action,
                "target": item.fix.target,
                "command": item.fix.run,
                "readme_change": item.fix.readme_change,
                "step_passed": item.step_passed,
                "replay_passed": item.replay_passed,
            }
            for item in result.fixes
        ],
        "passes": [
            {"number": p.number, "fixes_applied": len(p.fixes), "steps": [_step_dict(s) for s in p.steps]}
            for p in result.passes
        ],
    }


def to_markdown(result: RunResult) -> str:
    plan = result.plan
    lines = [
        f"# setupcheck report: {plan.name}",
        "",
        f"**Outcome: `{result.outcome}`.** {_HEADLINE[result.outcome]}",
        "",
        f"- Repository: {plan.repo}" + (f" at commit `{plan.commit[:12]}`" if plan.commit else ""),
        f"- Clean machine: `{plan.image}`",
        f"- Passes: {len(result.passes)}, total time: {_duration(result.seconds)}",
    ]
    if result.message:
        lines.append(f"- Note: {result.message}")

    first = result.first_failure
    if first is not None:
        lines += ["", "## First step that fails as written", "", *_failure_lines(first)]

    if result.fixes:
        lines += ["", "## Corrections", "", "| For step | README change | Step passes with it | Full replay passes |", "|---|---|---|---|"]
        for item in result.fixes:
            lines.append(
                f"| `{item.fix.for_step}` | {_cell(item.fix.readme_change)} | {_yes(item.step_passed)} | {_yes(item.replay_passed)} |"
            )

    last = result.last_failure
    if last is not None and last is not first:
        lines += ["", "## Where the last pass stopped", "", *_failure_lines(last)]

    for one_pass in result.passes:
        lines += ["", *_pass_lines(one_pass)]
    return "\n".join(lines) + "\n"


# ---- details ----


def _step_dict(step: StepResult) -> dict:
    return {
        "id": step.step_id,
        "kind": step.kind,
        "status": step.status,
        "exit_code": step.exit_code,
        "seconds": round(step.seconds, 1),
        "cause": step.cause,
        "detail": step.detail,
        "source": step.source,
        "command": step.command,
        "log_file": step.log_file,
    }


def _cause_text(step: StepResult) -> str:
    """The short label of the cause, and the detail only when it adds something to the label."""
    label = _CAUSE.get(step.cause, step.cause)
    detail = step.detail.strip()
    if not detail or detail in label:
        return f"{label}."
    if label in detail:
        return f"{detail}."
    return f"{label}. {detail}"


def _failure_lines(step: StepResult) -> list[str]:
    lines = [
        f"- Step: `{step.step_id}` ({step.kind})",
        f"- Written in: {step.source or 'not recorded'}",
        f"- Command: `{_one_line(step.command)}`",
        f"- Exit code: {step.exit_code}",
        f"- Cause: {_cause_text(step)}",
    ]
    if step.log_tail:
        lines += ["", "Last lines of the output:", "", "```", step.log_tail, "```"]
    return lines


def _pass_lines(one_pass: PassResult) -> list[str]:
    title = f"## Pass {one_pass.number}: " + (
        f"with {len(one_pass.fixes)} correction(s)" if one_pass.fixes else "the steps as written"
    )
    lines = [title, "", "| # | Kind | Step | Result | Time | Command |", "|---|---|---|---|---|---|"]
    for number, step in enumerate(one_pass.steps, start=1):
        if step.status == "skipped":
            outcome = f"skipped: {_cell(step.detail)}"
        elif step.status == "passed":
            outcome = "ok"
        else:
            outcome = f"**FAILED** ({_CAUSE.get(step.cause, step.cause)})"
        lines.append(
            f"| {number} | {step.kind} | `{step.step_id}` | {outcome} | {_duration(step.seconds)} | `{_one_line(step.command)}` |"
        )
    return lines


def _one_line(command: str, width: int = 110) -> str:
    text = " ".join(command.split()).replace("|", "\\|").replace("`", "'")
    return text if len(text) <= width else text[: width - 3] + "..."


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def _yes(value: bool) -> str:
    return "yes" if value else "no"


def _duration(seconds: float) -> str:
    return f"{seconds:.0f} s" if seconds < 120 else f"{seconds / 60:.1f} min"
