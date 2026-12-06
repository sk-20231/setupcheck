"""The clean machine: one Docker container per pass.

Each step runs as its own command, with a time limit. The working folder and the exported
variables are kept between steps, so ``cd project`` or ``source .venv/bin/activate`` in one step
still holds in the next step, as in the terminal of a newcomer.

Limit: a variable that a step sets without ``export`` is not kept for the next step.
"""

from __future__ import annotations

import subprocess
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

# The folder for the files of setupcheck inside the container. A hidden name that no project
# uses: with the old name "/setupcheck", "git clone .../setupcheck.git" failed (2026-12-06).
STATE = "/.setupcheck-state"

# Runs inside the container. It loads the state of the earlier steps, runs the command of this
# step in the same shell, and saves the state again. The first step starts in the home folder,
# as a new terminal does.
_STEP_SCRIPT = r"""
[ -f {state}/env.sh ] && . {state}/env.sh
if [ -f {state}/cwd ]; then cd "$(cat {state}/cwd)"; else cd "$HOME"; fi
. {state}/cmd.sh
__setupcheck_rc=$?
export -p > {state}/env.sh
pwd > {state}/cwd
exit $__setupcheck_rc
""".lstrip().replace("{state}", STATE)


@dataclass(frozen=True)
class CommandResult:
    exit_code: int
    timed_out: bool
    seconds: float


class SandboxError(RuntimeError):
    """The container itself could not be used (Docker is not running, the image is missing, ...)."""


class Sandbox(Protocol):
    def start(self) -> None: ...

    def run(self, command: str, timeout: int, log_path: Path) -> CommandResult:
        """Run one step. All output goes to ``log_path``."""
        ...

    def quick(self, command: str, timeout: int = 20) -> tuple[int, str]:
        """Run a short check that does not change the state of the steps. Returns (exit code, output)."""
        ...

    def stop(self) -> None: ...


class DockerSandbox:
    def __init__(self, image: str) -> None:
        self.image = image
        self.name = f"setupcheck-{uuid.uuid4().hex[:12]}"
        self._started = False

    def start(self) -> None:
        # No folder of this computer is shared with the container, and no secret is passed to it.
        done = self._docker(
            ["run", "-d", "--name", self.name, "-e", "DEBIAN_FRONTEND=noninteractive", self.image, "sleep", "infinity"]
        )
        if done.returncode != 0:
            raise SandboxError(f"cannot start a container from '{self.image}': {_last_line(done.stdout)}")
        self._started = True
        self._write_file(f"{STATE}/step.sh", _STEP_SCRIPT)

    def run(self, command: str, timeout: int, log_path: Path) -> CommandResult:
        self._write_file(f"{STATE}/cmd.sh", command + "\n")
        log_path.parent.mkdir(parents=True, exist_ok=True)
        args = ["docker", "exec", self.name, "timeout", "--signal=TERM", "--kill-after=15", str(timeout)]
        args += ["bash", f"{STATE}/step.sh"]
        started = time.monotonic()
        timed_out = False
        with log_path.open("wb") as log:
            try:
                process = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
            except OSError as exc:
                raise SandboxError(f"cannot run docker: {exc}") from exc
            try:
                # The "timeout" program inside the container ends the step. This second limit is
                # only a safety net for the case that the docker command itself does not return.
                exit_code = process.wait(timeout=timeout + 90)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                exit_code, timed_out = 124, True
        seconds = time.monotonic() - started
        # 124 = the "timeout" program ended the step. 137 = the step was killed: this is the time
        # limit only when the time is really over. Otherwise the machine killed it (too little memory).
        if exit_code == 124 or (exit_code == 137 and seconds >= timeout):
            timed_out = True
        return CommandResult(exit_code, timed_out, seconds)

    def quick(self, command: str, timeout: int = 20) -> tuple[int, str]:
        try:
            done = self._docker(["exec", self.name, "bash", "-c", command], timeout=timeout)
        except subprocess.TimeoutExpired:
            return 124, ""
        return done.returncode, done.stdout

    def stop(self) -> None:
        if self._started:
            self._docker(["rm", "-f", self.name])
            self._started = False

    # ---- details ----

    def _docker(self, args: list[str], data: str | None = None, timeout: int | None = None) -> "_Done":
        options: dict = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "timeout": timeout, "check": False}
        if data is None:
            options["stdin"] = subprocess.DEVNULL
        else:
            options["input"] = data.encode("utf-8")
        try:
            done = subprocess.run(["docker", *args], **options)
        except FileNotFoundError as exc:
            raise SandboxError("the 'docker' program was not found. Install Docker and start it.") from exc
        return _Done(done.returncode, (done.stdout or b"").decode("utf-8", errors="replace"))

    def _write_file(self, path: str, content: str) -> None:
        folder = path.rsplit("/", 1)[0]
        done = self._docker(["exec", "-i", self.name, "sh", "-c", f"mkdir -p {folder} && cat > {path}"], data=content)
        if done.returncode != 0:
            raise SandboxError(f"cannot write {path} in the container: {_last_line(done.stdout)}")


def docker_available() -> bool:
    """True when the Docker service answers."""
    try:
        done = subprocess.run(["docker", "info"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


@dataclass(frozen=True)
class _Done:
    returncode: int
    stdout: str


def _last_line(text: str) -> str:
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return lines[-1] if lines else "(no output)"
