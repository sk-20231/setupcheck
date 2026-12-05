"""Why did a step fail? Separate a wrong README from a failed environment.

This matters more than anything else in setupcheck. A tool that blames the README for a network
problem cannot be trusted. All rules here are plain code, and each one comes from a real false
failure in the study of ten repositories:

* the package server was not reachable from the test machine,
* large builds filled the disk,
* a build did not finish in the time limit,
* a test of a desktop program needed a graphical display,
* a passed test had a network error word in its name (quivr),
* a download failed once and then worked on the next attempt (copilotkit: pnpm printed
  "error (ECONNRESET). Will retry in 10 seconds." five times, and the real failure was a compile error).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .sandbox import CommandResult, Sandbox

# Causes. The first five mean "could not test". They are never counted against the README.
TIME_LIMIT = "time_limit"
ENV_DISK = "environment_disk"
ENV_NETWORK = "environment_network"
ENV_DISPLAY = "environment_display"
ENV_MEMORY = "environment_memory"
UNCLEAR = "unclear"
DOCUMENTATION = "documentation"
HARNESS = "harness"
FIX_FAILED = "fix_failed"

COULD_NOT_TEST = (TIME_LIMIT, ENV_DISK, ENV_NETWORK, ENV_DISPLAY, ENV_MEMORY)

_DISK = re.compile(r"No space left on device|ENOSPC", re.IGNORECASE)
_DISPLAY = re.compile(
    r"Failed to initialize GTK|cannot open display|no display name|Gtk-WARNING \*\*:.*display"
    r"|could not connect to display|\$DISPLAY (environment variable )?(is )?(not set|undefined)",
    re.IGNORECASE,
)
_NETWORK = re.compile(
    r"Could not resolve host|Temporary failure in name resolution|Network is unreachable"
    r"|Connection timed out|connection timed out|Could not connect to|Failed to connect to"
    r"|Connection reset by peer|TLS handshake timeout|503 Service Unavailable|EAI_AGAIN|ETIMEDOUT|ECONNRESET",
)

# Lines that only say "this test started", "this test passed" or "this test was skipped".
# The name of a test can contain an error word: the log of quivr has the passed Go test
# "TestProviderRetries.../ECONNRESET". Such a line is no evidence of an environment problem,
# so these lines are removed before the search for error words.
_TEST_PROGRESS_LINE = re.compile(
    r"^[ \t]*(?:"
    r"=== (?:RUN|PAUSE|CONT|NAME)\b.*"  # Go: a test starts or continues
    r"|--- (?:PASS|SKIP)\b.*"  # Go: a test passed or was skipped
    r"|ok[ \t].*"  # Go: all tests of a package passed
    r"|(?:PASSED|SKIPPED)\b.*"  # pytest: short summary
    r"|.*\.\.\. (?:ok|skipped\b.*)"  # unittest: "test_x (module.Class.test_x) ... ok"
    r"|.*[ \t](?:PASSED|SKIPPED)(?:[ \t]+\[[ \d]+%\])?"  # pytest -v: "tests/x.py::test_y PASSED [ 50%]"
    r")[ \t]*\r?$",
    re.MULTILINE,
)

# Lines that say "this download failed and will be tried again". They are warnings, not the end of
# the step: when every attempt fails, the tool prints a final error, and that line still counts.
# Examples: pnpm "WARN  GET <url> error (ECONNRESET). Will retry in 10 seconds. 2 retries left.",
# pip "WARNING: Retrying (Retry(total=4, ...)) after connection broken by ...",
# cargo "warning: spurious network error (2 tries remaining): ...".
# Only the pnpm form was seen in a real log of this project; the other two are written from memory.
# These lines are removed only before the search for network words.
_RETRY_LINE = re.compile(
    r"^.*\b(?:will retry|retrying|retries left|tries remaining)\b.*$",
    re.IGNORECASE | re.MULTILINE,
)

# A site that every setup needs. When it is not reachable from the container, the network is the problem.
_NETWORK_PROBE = "timeout 10 bash -c 'exec 3<>/dev/tcp/github.com/443'"
_LOG_LIMIT = 2_000_000  # read at most the last 2 MB of a log


@dataclass(frozen=True)
class Cause:
    code: str
    detail: str

    @property
    def could_not_test(self) -> bool:
        return self.code in COULD_NOT_TEST


def read_log(path) -> str:
    try:
        data = path.read_bytes()
    except OSError:
        return ""
    return data[-_LOG_LIMIT:].decode("utf-8", errors="replace")


def tail(text: str, lines: int = 30, width: int = 300) -> str:
    return "\n".join(line[:width] for line in text.splitlines()[-lines:])


def without_test_progress(log_text: str) -> str:
    """The log without the lines that only report a started, passed or skipped test."""
    return _TEST_PROGRESS_LINE.sub("", log_text)


def without_retry_warnings(log_text: str) -> str:
    """The log without the lines that only say "this download will be tried again"."""
    return _RETRY_LINE.sub("", log_text)


def classify(kind: str, result: CommandResult, log_text: str, sandbox: Sandbox) -> Cause:
    """Decide the cause of a failed step of the given kind."""
    if result.timed_out:
        return Cause(TIME_LIMIT, "the step did not finish in its time limit")

    if result.exit_code == 137:
        return Cause(ENV_MEMORY, "the step was killed before its time limit, probably because the test machine had too little memory")

    log_text = without_test_progress(log_text)

    match = _DISK.search(log_text)
    if match:
        return Cause(ENV_DISK, f"the test machine has no disk space left ('{match.group(0)}')")

    match = _DISPLAY.search(log_text)
    if match:
        return Cause(ENV_DISPLAY, f"the step needs a graphical display, and the container has none ('{match.group(0)}')")

    match = _NETWORK.search(without_retry_warnings(log_text))
    network_note = ""
    if match:
        code, _ = sandbox.quick(_NETWORK_PROBE)
        if code != 0:
            return Cause(ENV_NETWORK, f"the network of the test machine failed ('{match.group(0)}'; github.com is not reachable)")
        network_note = match.group(0)

    if kind in ("prereq", "implied"):
        return Cause(HARNESS, "a preparation step of setupcheck failed, not a README step")
    if kind == "fix":
        return Cause(FIX_FAILED, "the correction itself failed")
    if network_note:
        # The log shows a network error, but the network works now. It can be a wrong address in
        # the README, or a short network problem. Plain code cannot decide this.
        return Cause(UNCLEAR, f"the log shows a network error ('{network_note}'), but the network check passed")
    return Cause(DOCUMENTATION, "the command from the README failed in a clean environment")
