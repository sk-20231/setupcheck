"""Tests with a real container. They are skipped when the Docker service does not answer."""

import pytest

from setupcheck import envcheck, runner
from setupcheck.plan import parse_plan
from setupcheck.runner import Limits, run_plan
from setupcheck.sandbox import DockerSandbox, docker_available

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(not docker_available(), reason="the Docker service does not answer"),
]


def test_state_is_kept_between_steps(tmp_path):
    sandbox = DockerSandbox("ubuntu:24.04")
    sandbox.start()
    try:
        assert sandbox.run("mkdir -p /work/project && cd /work/project", 60, tmp_path / "1.log").exit_code == 0
        assert sandbox.run("export GREETING=hello", 60, tmp_path / "2.log").exit_code == 0
        done = sandbox.run('echo "$GREETING from $(pwd)"', 60, tmp_path / "3.log")
        assert done.exit_code == 0
        assert (tmp_path / "3.log").read_text(encoding="utf-8").strip() == "hello from /work/project"

        failed = sandbox.run("ls /does-not-exist", 60, tmp_path / "4.log")
        assert failed.exit_code != 0 and not failed.timed_out

        slow = sandbox.run("sleep 30", 2, tmp_path / "5.log")
        assert slow.timed_out
    finally:
        sandbox.stop()


def test_a_whole_run_with_a_correction(tmp_path):
    plan = parse_plan(
        {
            "repo": "https://example.com/owner/project",
            "steps": [
                {"run": "mkdir project && cd project", "kind": "implied"},
                {"id": "build", "run": "test -f ready.txt && echo built", "source": "README.md > Build"},
            ],
            "fixes": [{"for": "build", "insert_before": "touch ready.txt", "readme_change": "create ready.txt first"}],
        }
    )

    result = run_plan(plan, DockerSandbox, tmp_path, Limits(step_seconds=600, total_seconds=1200))

    assert result.outcome == runner.PASS_WITH_FIXES, result.message or result.last_failure
    assert result.first_failure.cause == envcheck.DOCUMENTATION
    assert result.fixes[0].step_passed and result.fixes[0].replay_passed
