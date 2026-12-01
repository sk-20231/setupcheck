"""The run logic, tested with a simulated container. Each test is one situation from the study."""

from conftest import FakeWorld

from setupcheck import envcheck, runner
from setupcheck.runner import Limits, run_plan
from setupcheck.sandbox import SandboxError


def ok(command, number):
    return 0


def test_all_steps_pass_as_written(plan_of, tmp_path):
    plan = plan_of([{"use": "python"}, {"run": "make build"}, {"run": "make test"}])
    world = FakeWorld(ok)

    result = run_plan(plan, world.make, tmp_path)

    assert result.outcome == runner.PASS
    assert len(result.passes) == 1 and world.stopped == 1
    assert world.commands(1)[1:] == ["make build", "make test"]
    assert [s.status for s in result.passes[0].steps] == ["passed"] * 4  # baseline + 3 steps
    assert result.first_failure is None and result.fixes == []


def test_a_readme_step_fails_and_no_correction_exists(plan_of, tmp_path):
    plan = plan_of([{"id": "build", "run": "bash build.sh", "source": "CONTRIBUTING.md"}, {"run": "make test"}])
    world = FakeWorld(lambda command, number: (127, "bash: build.sh: No such file or directory") if "build.sh" in command else 0)

    result = run_plan(plan, world.make, tmp_path)

    assert result.outcome == runner.FAIL
    assert len(result.passes) == 1
    failure = result.first_failure
    assert (failure.step_id, failure.exit_code, failure.cause) == ("build", 127, envcheck.DOCUMENTATION)
    assert "No such file" in failure.log_tail
    assert "make test" not in world.commands(1), "the run stops at the first failure"


def test_a_correction_is_proven_by_a_full_replay_in_a_new_container(plan_of, tmp_path):
    # langextract in the study: pip is refused until a virtual environment exists.
    plan = plan_of(
        [{"run": "git clone x && cd x"}, {"id": "pip", "run": "pip install -e ."}, {"run": "pytest tests"}],
        fixes=[{"for": "pip", "insert_before": "python3 -m venv .venv", "readme_change": "create a virtual environment"}],
    )

    def behaviour(command, number):
        venv_exists = "python3 -m venv .venv" in world.passes[number - 1]
        if command == "pip install -e ." and not venv_exists:
            return 1, "error: externally-managed-environment"
        return 0

    world = FakeWorld(behaviour)
    result = run_plan(plan, world.make, tmp_path)

    assert result.outcome == runner.PASS_WITH_FIXES
    assert len(result.passes) == 2 and world.stopped == 2, "the correction runs in a second, new container"
    assert world.commands(2) == ["git clone x && cd x", "python3 -m venv .venv", "pip install -e .", "pytest tests"]
    assert result.first_failure.step_id == "pip"
    (fix,) = result.fixes
    assert fix.step_passed and fix.replay_passed


def test_a_second_wrong_step_behind_the_first_one(plan_of, tmp_path):
    # CopilotKit in the study: the Node version first, then a "cd" into a folder that does not exist.
    plan = plan_of(
        [
            {"id": "node", "use": "node-lts"},
            {"id": "install", "run": "pnpm install"},
            {"id": "cd-again", "run": "cd CopilotKit"},
            {"id": "build", "run": "pnpm build"},
        ],
        fixes=[
            {"for": "install", "replace": "node", "use": "node@22", "readme_change": "say Node 22"},
            {"for": "cd-again", "replace": "cd-again", "run": "true", "readme_change": "remove the second cd"},
        ],
    )

    def behaviour(command, number):
        node_22 = any("setup_22.x" in c for c in world.passes[number - 1])
        if command == "pnpm install" and not node_22:
            return 1, "gyp ERR! build error"
        if command == "cd CopilotKit":
            return 1, "bash: cd: CopilotKit: No such file or directory"
        return 0

    world = FakeWorld(behaviour)
    result = run_plan(plan, world.make, tmp_path)

    assert result.outcome == runner.PASS_WITH_FIXES
    assert len(result.passes) == 3
    assert [p.failure.step_id if p.failure else None for p in result.passes] == ["install", "cd-again", None]
    assert [(f.fix.for_step, f.step_passed, f.replay_passed) for f in result.fixes] == [
        ("install", True, True),
        ("cd-again", True, True),
    ]


def test_a_correction_that_does_not_help_is_not_confirmed(plan_of, tmp_path):
    plan = plan_of(
        [{"id": "build", "run": "make build"}],
        fixes=[{"for": "build", "insert_before": "export X=1", "readme_change": "set X"}],
    )
    world = FakeWorld(lambda command, number: 2 if command == "make build" else 0)

    result = run_plan(plan, world.make, tmp_path)

    assert result.outcome == runner.FAIL
    assert len(result.passes) == 2, "the same correction is not tried a second time"
    (fix,) = result.fixes
    assert not fix.step_passed and not fix.replay_passed


def test_a_correction_that_fails_itself(plan_of, tmp_path):
    plan = plan_of(
        [{"id": "check", "run": "cargo check"}],
        fixes=[{"for": "check", "insert_before": "sudo apt install no-such-package", "readme_change": "add a package"}],
    )
    world = FakeWorld(lambda command, number: 0 if command.startswith(("export", "reachable")) or "apt-get update" in command else 100)

    result = run_plan(plan, world.make, tmp_path)

    assert result.outcome == runner.FAIL
    assert result.last_failure.kind == "fix" and result.last_failure.cause == envcheck.FIX_FAILED
    assert not result.fixes[0].step_passed


def test_a_correction_fixes_its_step_but_a_later_step_fails(plan_of, tmp_path):
    # dioxus in the study: libssl-dev repairs "cargo check", then a test needs a display.
    plan = plan_of(
        [{"id": "check", "run": "cargo check"}, {"id": "tests", "run": "cargo test"}],
        fixes=[{"for": "check", "insert_before": "sudo apt install libssl-dev", "readme_change": "add libssl-dev"}],
    )

    def behaviour(command, number):
        if command == "cargo check" and number == 1:
            return 101, "Could not find directory of OpenSSL installation"
        if command == "cargo test":
            return 101, "thread 'main' panicked: Failed to initialize GTK"
        return 0

    world = FakeWorld(behaviour)
    result = run_plan(plan, world.make, tmp_path)

    assert result.outcome == runner.COULD_NOT_TEST
    assert result.last_failure.cause == envcheck.ENV_DISPLAY
    (fix,) = result.fixes
    assert fix.step_passed, "the step that failed before passes now"
    assert not fix.replay_passed, "but the full replay did not finish"


def test_an_environment_failure_is_not_blamed_on_the_readme(plan_of, tmp_path):
    plan = plan_of(
        [{"id": "build", "run": "cargo build"}],
        fixes=[{"for": "build", "insert_before": "true", "readme_change": "must not be tried"}],
    )
    world = FakeWorld(lambda command, number: (101, "error: No space left on device (os error 28)") if command == "cargo build" else 0)

    result = run_plan(plan, world.make, tmp_path)

    assert result.outcome == runner.COULD_NOT_TEST
    assert result.first_failure.cause == envcheck.ENV_DISK
    assert len(result.passes) == 1 and result.fixes == [], "no correction is tried for an environment failure"


def test_a_step_that_reaches_its_time_limit(plan_of, tmp_path):
    plan = plan_of([{"id": "build", "run": "bash build.sh", "timeout": 5}])
    world = FakeWorld(lambda command, number: (124, "still building", True) if "build.sh" in command else 0)

    result = run_plan(plan, world.make, tmp_path)

    assert result.outcome == runner.COULD_NOT_TEST
    assert result.first_failure.cause == envcheck.TIME_LIMIT


def test_the_time_limit_of_the_whole_run(plan_of, tmp_path):
    plan = plan_of([{"run": "make build"}])
    world = FakeWorld(ok)

    result = run_plan(plan, world.make, tmp_path, Limits(total_seconds=0))

    assert result.outcome == runner.COULD_NOT_TEST
    assert result.first_failure.cause == envcheck.TIME_LIMIT
    assert world.passes == [[]], "nothing is run after the limit"


def test_a_failed_preparation_step_is_an_error_of_setupcheck(plan_of, tmp_path):
    plan = plan_of([{"use": "rust"}, {"run": "cargo build"}])
    world = FakeWorld(lambda command, number: 1 if "rustup" in command else 0)

    result = run_plan(plan, world.make, tmp_path)

    assert result.outcome == runner.HARNESS_ERROR
    assert result.first_failure.kind == "prereq" and result.first_failure.cause == envcheck.HARNESS
    assert "cargo build" not in world.commands(1)


def test_a_failed_baseline_is_an_error_of_setupcheck(plan_of, tmp_path):
    plan = plan_of([{"run": "make"}])
    world = FakeWorld(lambda command, number: (100, "E: Unable to locate package git") if "apt-get update" in command else 0)

    result = run_plan(plan, world.make, tmp_path)

    assert result.outcome == runner.HARNESS_ERROR
    assert result.first_failure.step_id == "baseline"


def test_a_network_failure_of_the_test_machine(plan_of, tmp_path):
    plan = plan_of([{"id": "clone", "run": "git clone https://github.com/a/b"}])
    world = FakeWorld(lambda command, number: (128, "fatal: Could not resolve host: github.com") if "clone" in command else 0, network_ok=False)

    result = run_plan(plan, world.make, tmp_path)

    assert result.outcome == runner.COULD_NOT_TEST
    assert result.first_failure.cause == envcheck.ENV_NETWORK


def test_a_network_message_while_the_network_works_is_unclear(plan_of, tmp_path):
    # It can be a wrong address in the README, or a short network problem. Plain code cannot decide.
    plan = plan_of(
        [{"id": "get", "run": "curl https://wrong.example.invalid/install.sh | sh"}],
        fixes=[{"for": "get", "insert_before": "true", "readme_change": "must not be tried"}],
    )
    world = FakeWorld(lambda command, number: (6, "curl: (6) Could not resolve host: wrong.example.invalid") if "curl https://wrong" in command else 0)

    result = run_plan(plan, world.make, tmp_path)

    assert result.outcome == runner.COULD_NOT_TEST
    assert result.first_failure.cause == envcheck.UNCLEAR
    assert len(result.passes) == 1


def test_skipped_steps_are_recorded_and_not_run(plan_of, tmp_path):
    plan = plan_of([{"run": "pnpm install"}, {"run": "pnpm dev", "skip": "starts a server that never ends"}, {"run": "pnpm test"}])
    world = FakeWorld(ok)

    result = run_plan(plan, world.make, tmp_path)

    assert result.outcome == runner.PASS
    assert world.commands(1) == ["pnpm install", "pnpm test"]
    skipped = result.passes[0].steps[2]
    assert (skipped.status, skipped.detail) == ("skipped", "starts a server that never ends")


def test_the_number_of_passes_is_limited(plan_of, tmp_path):
    plan = plan_of(
        [{"id": "a", "run": "step-a"}, {"id": "b", "run": "step-b"}],
        fixes=[
            {"for": "a", "insert_before": "fix-a", "readme_change": "change a"},
            {"for": "b", "insert_before": "fix-b", "readme_change": "change b"},
        ],
    )

    def behaviour(command, number):
        seen = world.passes[number - 1]
        if command == "step-a" and "fix-a" not in seen:
            return 1
        if command == "step-b" and "fix-b" not in seen:
            return 1
        return 0

    world = FakeWorld(behaviour)
    result = run_plan(plan, world.make, tmp_path, Limits(max_passes=2))

    assert len(result.passes) == 2
    assert result.outcome == runner.FAIL
    assert "2 passes" in result.message
    assert [f.replay_passed for f in result.fixes] == [False]


def test_docker_problems_are_reported_and_do_not_crash(plan_of, tmp_path):
    plan = plan_of([{"run": "make"}])

    class Broken:
        def start(self):
            raise SandboxError("cannot start a container from 'ubuntu:24.04': no such image")

        def stop(self):
            pass

    result = run_plan(plan, lambda image: Broken(), tmp_path)

    assert result.outcome == runner.HARNESS_ERROR
    assert "cannot start a container" in result.message


def test_each_step_gets_its_own_log_file(plan_of, tmp_path):
    plan = plan_of([{"id": "build", "run": "make build"}])
    world = FakeWorld(lambda command, number: (0, "built\n"))

    result = run_plan(plan, world.make, tmp_path)

    log = tmp_path / "pass-1" / "01-build.log"
    assert log.read_text(encoding="utf-8") == "built\n"
    assert result.passes[0].steps[1].log_file == str(log)
