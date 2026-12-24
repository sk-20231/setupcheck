import json
from pathlib import Path

import pytest
from conftest import FakeWorld

from setupcheck import cli, envcheck, report, runner
from setupcheck.plan import load_plan
from setupcheck.runner import run_plan
from setupcheck.sandbox import CommandResult

CASES = Path(__file__).parent.parent / "cases"


def _run_with_one_fix(plan_of, tmp_path):
    plan = plan_of(
        [{"run": "git clone x && cd x"}, {"id": "pip", "run": "pip install -e .", "source": "README.md > From Source"}],
        fixes=[{"for": "pip", "insert_before": "python3 -m venv .venv", "readme_change": "Create a virtual | environment first."}],
        commit="abc1234def",
    )

    def behaviour(command, number):
        if command == "pip install -e ." and "python3 -m venv .venv" not in world.passes[number - 1]:
            return 1, "error: externally-managed-environment\n"
        return 0

    world = FakeWorld(behaviour)
    return run_plan(plan, world.make, tmp_path)


def test_markdown_report_contains_the_facts(plan_of, tmp_path):
    text = report.to_markdown(_run_with_one_fix(plan_of, tmp_path))

    assert "**Outcome: `pass_with_fixes`.**" in text
    assert "## First step that fails as written" in text
    assert "README.md > From Source" in text
    assert "externally-managed-environment" in text
    assert "| `pip` | Create a virtual \\| environment first. | yes | yes |" in text
    assert "## Pass 1: the steps as written" in text
    assert "## Pass 2: with 1 correction(s)" in text
    # The cause is written once, not as a label followed by a detail that says the same thing.
    cause_line = next(line for line in text.splitlines() if line.startswith("- Cause:"))
    assert cause_line == "- Cause: the documented command fails in a clean environment."


def test_json_report_can_be_read_back(plan_of, tmp_path):
    data = json.loads(json.dumps(report.to_dict(_run_with_one_fix(plan_of, tmp_path))))

    assert data["outcome"] == runner.PASS_WITH_FIXES
    assert data["first_failure"]["id"] == "pip"
    assert data["first_failure"]["cause"] == envcheck.DOCUMENTATION
    assert data["fixes"][0]["replay_passed"] is True
    assert [p["fixes_applied"] for p in data["passes"]] == [0, 1]


@pytest.mark.parametrize(
    "code, output, timed_out, kind, network_ok, expected",
    [
        (1, "anything", True, "readme", True, envcheck.TIME_LIMIT),
        (137, "Killed", False, "readme", True, envcheck.ENV_MEMORY),
        (101, "failed to write: No space left on device (os error 28)", False, "readme", True, envcheck.ENV_DISK),
        (101, "Failed to initialize GTK backend!", False, "readme", True, envcheck.ENV_DISPLAY),
        (1, "Error: cannot open display: :0", False, "readme", True, envcheck.ENV_DISPLAY),
        (100, "Could not connect to archive.ubuntu.com:80, connection timed out", False, "prereq", False, envcheck.ENV_NETWORK),
        (100, "Could not connect to archive.ubuntu.com:80", False, "prereq", True, envcheck.HARNESS),
        (6, "curl: (6) Could not resolve host: x.invalid", False, "readme", True, envcheck.UNCLEAR),
        (1, "error: externally-managed-environment", False, "readme", True, envcheck.DOCUMENTATION),
        (127, "bash: build.sh: No such file or directory", False, "readme", True, envcheck.DOCUMENTATION),
        (1, "E: Unable to locate package", False, "fix", True, envcheck.FIX_FAILED),
        (1, "git: not found", False, "implied", True, envcheck.HARNESS),
    ],
)
def test_classification_of_failures(code, output, timed_out, kind, network_ok, expected):
    sandbox = FakeWorld(lambda command, number: 0, network_ok=network_ok).make("image")
    cause = envcheck.classify(kind, CommandResult(code, timed_out, 1.0), output, sandbox)
    assert cause.code == expected
    assert cause.could_not_test == (expected in envcheck.COULD_NOT_TEST)


@pytest.mark.parametrize(
    "line",
    [
        "=== RUN   TestProviderRetries/retries_transient_errors/ECONNRESET",
        "--- PASS: TestProviderRetries/retries_transient_errors/ECONNRESET (0.00s)",
        "    --- SKIP: TestDial/Connection_reset_by_peer (0.00s)",
        "ok  \tgithub.com/owner/project/ETIMEDOUT\t1.349s",
        "test_enospc_is_reported (test_disk.Disk.test_enospc_is_reported) ... ok",
        "test_no_display (test_gui.Gui.test_cannot_open_display) ... skipped 'cannot open display'",
        "tests/test_net.py::test_connection_timed_out PASSED                     [ 50%]",
        "SKIPPED [1] tests/test_net.py:33: Could not resolve host in this sandbox",
    ],
)
def test_error_word_in_a_passed_or_skipped_test_line_is_not_an_environment_failure(line):
    # The real case: the quivr log had "ECONNRESET" only in the name of a Go test that passed,
    # and the missing Python module was reported as "unclear".
    output = f"ModuleNotFoundError: No module named 'yaml'\n{line}\r\nmake: *** [Makefile:28: check] Error 2\n"
    sandbox = FakeWorld(lambda command, number: 0, network_ok=False).make("image")
    cause = envcheck.classify("readme", CommandResult(2, False, 1.0), output, sandbox)
    assert cause.code == envcheck.DOCUMENTATION


@pytest.mark.parametrize(
    "line, expected",
    [
        ("--- FAIL: TestFetch (0.00s)\n    fetch_test.go:12: read tcp: Connection reset by peer", envcheck.ENV_NETWORK),
        ("test_fetch (test_net.Net.test_fetch) ... ERROR\nOSError: [Errno 28] No space left on device", envcheck.ENV_DISK),
        ("tests/test_gui.py::test_window FAILED\nError: cannot open display: :0", envcheck.ENV_DISPLAY),
    ],
)
def test_error_word_in_the_output_of_a_failed_test_still_counts(line, expected):
    sandbox = FakeWorld(lambda command, number: 0, network_ok=False).make("image")
    cause = envcheck.classify("readme", CommandResult(1, False, 1.0), line + "\n", sandbox)
    assert cause.code == expected


# The real case: lines from the copilotkit log of 2026-12-05. pnpm retried these downloads with
# success; the step failed because better-sqlite3 does not compile with Node.js 26.
_PNPM_RETRIES = (
    " WARN  GET https://registry.npmjs.org/cliui/-/cliui-9.0.1.tgz error (ECONNRESET). Will retry in 10 seconds. 2 retries left.\n"
    " WARN  GET https://registry.npmjs.org/listr2/-/listr2-10.2.1.tgz error (ECONNRESET). Will retry in 10 seconds. 2 retries left.\n"
)
_COMPILE_ERROR = (
    "./src/util/binder.lzz:40:37: error: 'class v8::Object' has no member named 'GetPrototype'; did you mean 'GetPrototypeV2'?\n"
    " ELIFECYCLE  Command failed with exit code 1.\n"
)


@pytest.mark.parametrize(
    "retry_lines",
    [
        _PNPM_RETRIES,
        "WARNING: Retrying (Retry(total=4, connect=None, read=None, redirect=None, status=None)) after connection broken by "
        "'ProtocolError('Connection aborted.', ConnectionResetError(104, 'Connection reset by peer'))': /simple/requests/\n",
        "warning: spurious network error (2 tries remaining): [7] Could not connect to server (Failed to connect to index.crates.io)\n",
    ],
)
@pytest.mark.parametrize("network_ok", [True, False])
def test_a_download_that_is_retried_is_not_an_environment_failure(retry_lines, network_ok):
    sandbox = FakeWorld(lambda command, number: 0, network_ok=network_ok).make("image")
    cause = envcheck.classify("readme", CommandResult(1, False, 1.0), retry_lines + _COMPILE_ERROR, sandbox)
    assert cause.code == envcheck.DOCUMENTATION


@pytest.mark.parametrize("network_ok, expected", [(True, envcheck.UNCLEAR), (False, envcheck.ENV_NETWORK)])
def test_a_final_network_error_after_retries_still_counts(network_ok, expected):
    # When every attempt fails, the final error line has the network word and no retry phrase.
    final = " ERR_PNPM_META_FETCH_FAIL  GET https://registry.npmjs.org/cliui: request failed, reason: read ECONNRESET\n"
    sandbox = FakeWorld(lambda command, number: 0, network_ok=network_ok).make("image")
    cause = envcheck.classify("readme", CommandResult(1, False, 1.0), _PNPM_RETRIES + final, sandbox)
    assert cause.code == expected


def test_cli_check_shows_the_steps(capsys):
    assert cli.main(["check", str(CASES / "copilotkit.yml")]) == 0
    out = capsys.readouterr().out
    # The commit id is read from the plan file, so that a new commit in the plan does not break this test.
    commit = load_plan(CASES / "copilotkit.yml").commit
    assert f"copilotkit: https://github.com/CopilotKit/CopilotKit at {commit[:12]}" in out
    assert "[readme ] install: pnpm install" in out
    assert "correction for 'install' (replace node)" in out


def test_cli_reports_an_invalid_plan(tmp_path, capsys):
    path = tmp_path / "bad.yml"
    path.write_text("repo: https://example.com/a/b\nsteps:\n  - use: cobol\n", encoding="utf-8")
    assert cli.main(["check", str(path)]) == 3
    assert "not a known tool" in capsys.readouterr().err


def test_cli_run_without_docker_says_what_to_do(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "docker_available", lambda: False)
    assert cli.main(["run", str(CASES / "llmfit.yml"), "--out", str(tmp_path)]) == 2
    assert "Start Docker" in capsys.readouterr().err


def test_cli_run_writes_the_report_files(monkeypatch, tmp_path, capsys):
    def behaviour(command, number):
        # build.sh exists only in the folder "dotnet"
        if command == "bash build.sh" and "cd dotnet" not in world.passes[number - 1]:
            return 127, "bash: build.sh: No such file or directory"
        return 0

    world = FakeWorld(behaviour)
    monkeypatch.setattr(cli, "docker_available", lambda: True)
    monkeypatch.setattr(cli, "DockerSandbox", world.make)

    code = cli.main(["run", str(CASES / "semantic-kernel.yml"), "--out", str(tmp_path), "--quiet"])

    assert code == 1, "the README needs a change"
    result = json.loads((tmp_path / "semantic-kernel" / "result.json").read_text(encoding="utf-8"))
    assert result["outcome"] == runner.PASS_WITH_FIXES
    assert result["fixes"][0]["command"] == "cd dotnet"
    assert "cd dotnet" in world.commands(2)
    assert "Outcome: `pass_with_fixes`" in (tmp_path / "semantic-kernel" / "report.md").read_text(encoding="utf-8")
