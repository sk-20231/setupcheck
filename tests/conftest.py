"""A simulated container, so that the logic can be tested without Docker."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import pytest

from setupcheck.plan import parse_plan
from setupcheck.sandbox import CommandResult

# (command, number of the pass) -> exit code, or (exit code, output), or (exit code, output, timed out)
Behaviour = Callable[[str, int], object]


class FakeWorld:
    """Creates one fake container per pass and records everything that was run."""

    def __init__(self, behaviour: Behaviour, network_ok: bool = True) -> None:
        self.behaviour = behaviour
        self.network_ok = network_ok
        self.passes: list[list[str]] = []
        self.stopped = 0

    def make(self, image: str) -> "FakeSandbox":
        self.passes.append([])
        return FakeSandbox(self, len(self.passes))

    def commands(self, number: int) -> list[str]:
        """The commands of one pass, without the baseline."""
        return self.passes[number - 1][1:]


class FakeSandbox:
    def __init__(self, world: FakeWorld, number: int) -> None:
        self.world, self.number = world, number

    def start(self) -> None:
        pass

    def run(self, command: str, timeout: int, log_path: Path) -> CommandResult:
        self.world.passes[self.number - 1].append(command)
        answer = self.world.behaviour(command, self.number)
        if not isinstance(answer, tuple):
            answer = (answer,)
        code = answer[0] or 0
        output = answer[1] if len(answer) > 1 else ""
        timed_out = answer[2] if len(answer) > 2 else False
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(output, encoding="utf-8")
        return CommandResult(code, timed_out, 0.01)

    def quick(self, command: str, timeout: int = 20) -> tuple[int, str]:
        return (0 if self.world.network_ok else 1), ""

    def stop(self) -> None:
        self.world.stopped += 1


@pytest.fixture
def plan_of():
    """Build a plan from a short description."""

    def build(steps: list[dict], fixes: list[dict] | None = None, **top):
        data = {"repo": "https://example.com/owner/project", "steps": steps, **top}
        if fixes:
            data["fixes"] = fixes
        return parse_plan(data, default_name="demo")

    return build
