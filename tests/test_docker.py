"""Tests with a real container. They are skipped when the Docker service does not answer."""

import pytest

from setupcheck import envcheck, runner
from setupcheck.plan import parse_plan, pin_command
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


def test_first_step_starts_at_home_and_a_folder_named_setupcheck_is_free(tmp_path):
    # The real case: "git clone .../setupcheck.git" failed because the tool kept its own files in
    # "/setupcheck", and every step started in "/".
    sandbox = DockerSandbox("ubuntu:24.04")
    sandbox.start()
    try:
        assert sandbox.run("pwd", 60, tmp_path / "1.log").exit_code == 0
        assert (tmp_path / "1.log").read_text(encoding="utf-8").strip() == "/root"
        assert sandbox.run("cd / && mkdir setupcheck && cd setupcheck", 60, tmp_path / "2.log").exit_code == 0
        assert sandbox.run("pwd", 60, tmp_path / "3.log").exit_code == 0
        assert (tmp_path / "3.log").read_text(encoding="utf-8").strip() == "/setupcheck"
    finally:
        sandbox.stop()


def test_pin_stays_on_the_cloned_branch(tmp_path):
    # The real case: a git-cliff test needs the upstream of the current branch, and failed after
    # a plain "git checkout <commit>" left git on no branch.
    sandbox = DockerSandbox("ubuntu:24.04")
    sandbox.start()

    def run(command, name):
        done = sandbox.run(command, 600, tmp_path / name)
        output = (tmp_path / name).read_text(encoding="utf-8").strip()
        assert done.exit_code == 0, output
        return output

    try:
        run("apt-get update -qq && apt-get install -y -qq --no-install-recommends git >/dev/null", "1.log")
        commit = run(
            "git config --global user.email t@example.com && git config --global user.name t "
            "&& git init -q -b main /src && cd /src "
            "&& git commit -q --allow-empty -m one && git commit -q --allow-empty -m two "
            "&& git clone -q /src /work && cd /work && git rev-parse HEAD~1",
            "2.log",
        ).splitlines()[-1]

        run(pin_command(commit), "3.log")
        branch, upstream, head = run("git symbolic-ref --short HEAD; git rev-parse --abbrev-ref @{u}; git rev-parse HEAD", "4.log").splitlines()
        assert (branch, upstream, head) == ("main", "origin/main", commit)

        # Already detached: the plain checkout is used, and git stays detached at the commit.
        run(f"git checkout -q --detach origin/main && {pin_command(commit)}", "5.log")
        assert run("git symbolic-ref -q HEAD || git rev-parse HEAD", "6.log") == commit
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
