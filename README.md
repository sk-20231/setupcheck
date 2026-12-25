# setupcheck

**Do the setup steps in your README still work?**

Setup steps become wrong without anyone noticing: the tools around them change, and the computers of the team are already set up. Newcomers and AI coding agents then lose hours. `setupcheck` runs the documented steps in a clean container, exactly as they are written, and shows the first step that fails. When you or your coding agent add a correction, `setupcheck` proves it by a full replay from zero in a new clean container.

[![tests](https://github.com/sk-20231/setupcheck/actions/workflows/tests.yml/badge.svg)](https://github.com/sk-20231/setupcheck/actions/workflows/tests.yml)

## Why

In a [study of ten popular repositories](docs/study.md) (December 2026), a documented setup step failed on a clean Ubuntu 24.04 machine in five of them. In two, a second wrong step was hidden behind the first one. Examples:

- `pip install -e .` stops with "externally-managed-environment", because the steps create no virtual environment.
- "Node.js 20.x or later" allows Node 26, and a dependency does not compile with it.
- A build script is in a sub-folder, and the text does not say so.

None of these is visible on a computer that is already set up.

The results of all ten repositories are on one page: **[sk-20231.github.io/setupcheck](https://sk-20231.github.io/setupcheck/)**.

## What a result looks like

A shortened summary of a real run on google/langextract (commit `e086340`, December 2026):

```
Outcome: pass_with_fixes. The setup steps work only with corrections.
Each correction is proven by a full replay in a new clean container.

First step that fails as written
- Written in: README.md > Installation > From Source
- Command: pip install -e .
- Cause: the documented command fails in a clean environment.
  error: externally-managed-environment

Corrections                                        step passes  full replay passes
- create a virtual environment before pip          yes          yes
- install the "openai" extra before the tests      yes          yes
- install setuptools before the tests              yes          yes
- run pylint with the two rule files of tox.ini    yes          yes
```

A full report: [docs/example-report.md](docs/example-report.md).

## Quick start

New here? The step-by-step guide is [docs/how-to-use.md](docs/how-to-use.md): install, your first check, how to read the result, and what to do when something goes wrong.

Requirements: Python 3.10 or newer, git, and a running Docker service. Tested on Windows 11 (Git Bash and PowerShell 5.1) with Docker Desktop; it should also work on Linux and macOS with Docker.

Linux, macOS, or Git Bash on Windows:

```
python3 -m venv .venv
. .venv/bin/activate
pip install git+https://github.com/sk-20231/setupcheck
```

Windows PowerShell:

```
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install git+https://github.com/sk-20231/setupcheck
```

If PowerShell says that running scripts is disabled, run this once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

The virtual environment is needed on Ubuntu 24.04 and other systems that refuse `pip` outside one ("externally-managed-environment").

### With a coding agent (recommended)

The plan file is easiest to write with a coding agent. The skill in [`skills/setupcheck/SKILL.md`](skills/setupcheck/SKILL.md) tells the agent how to read the documents, write the plan, run `setupcheck`, find the cause of each failure, and report only what `setupcheck` proved.

- **Claude Code, as a plugin:** run these two commands in a terminal, then start a new Claude Code session.

  ```
  claude plugin marketplace add sk-20231/setupcheck
  claude plugin install setupcheck@setupcheck-marketplace
  ```

  Then ask: *"Check the setup instructions of https://github.com/owner/repo with setupcheck."* You can also start the skill by name: `/setupcheck:setupcheck`. The plugin installs the skill only; the `setupcheck` tool above and Docker are still needed. When the tool is missing or too old, the agent asks you and then installs it into its own virtual environment.
- **Claude Code, by hand:** copy the folder `skills/setupcheck` to `~/.claude/skills/setupcheck` (for all your projects) or to `.claude/skills/setupcheck` in one project.
- **Other agents:** give the agent the text of `SKILL.md` as instructions, together with the repository address.

The reading is done by your own agent, so it uses your agent's usage. One check used between 80,000 and 125,000 tokens in our tests, and between 2 and 45 minutes of container time.

### With a plan that you write

```
mkdir cases
curl -fsSL -o cases/langextract.yml https://raw.githubusercontent.com/sk-20231/setupcheck/main/cases/langextract.yml
setupcheck check cases/langextract.yml     # show the steps, run nothing
setupcheck run cases/langextract.yml       # run them in a clean container
```

In Windows PowerShell, write `curl.exe` instead of `curl`.

The report is written to `out/<plan name>/report.md` and `result.json`. Each step has its own log file.

Exit codes of `setupcheck run`: `0` every step works as written; `1` the document needs a change; `2` could not test, or setupcheck itself failed; `3` the plan file is not valid.

## How it works

1. A **plan** lists the steps of one repository: the documented commands, the tools that the documents name as requirements, and optional corrections.
2. `setupcheck` starts a plain `ubuntu:24.04` container with only `git`, `curl`, an SSH client, `sudo`, a C compiler and `make`. Nothing of your computer is shared with the container.
3. **Pass 1** runs the steps exactly as written and stops at the first failure.
4. When the plan has a correction for the failed step, the next pass starts **from zero in a new container** with the correction applied. This repeats until a pass finishes without a failure.
5. A failure caused by the test environment (network, full disk, too little memory, time limit, no graphical display) is reported as "could not test". It is never counted against the document.

A correction is reported as proven only when the step failed without it, passed with it, and the whole final pass finished in a clean container.

## A plan file

```yaml
name: langextract
repo: https://github.com/google/langextract
commit: e086340b154a7f377946f6ca1679b518a588b15a   # optional: test one fixed commit
steps:
  - use: python                    # a requirement that the document names
  - run: git clone https://github.com/google/langextract.git
    source: "README.md > Installation > From Source"
  - run: cd langextract
  - pin: true                      # check out the fixed commit here
  - id: pip-basic
    run: pip install -e .          # copied exactly from the document
  - run: npm run dev
    skip: starts a server that never ends
fixes:
  - for: pip-basic                 # the step that fails without the correction
    insert_before: python3 -m venv .venv && . .venv/bin/activate
    readme_change: Create and activate a virtual environment before the pip commands.
```

Kinds of step: a `run` step is a documented command by default; `kind: implied` marks a step that every reader must do but the document does not write (for example `git clone`); a `use` step installs a named requirement in the standard official way.

Names for `use`: `python`, `node-lts`, `node@<major>`, `pnpm`, `rust`, `uv`, `dotnet@<channel>`, `go@<version>`, `go@go.mod`, `apt:<package ...>`.

A correction either inserts a command before the failing step (`insert_before`), or replaces a step (`replace: <step id>` with `run` or `use`).

## Limits

- Linux containers only (`ubuntu:24.04` by default). Steps for Windows or macOS are not tested.
- Steps that need a database, secrets, Docker inside the container, or a graphical display cannot be tested.
- A variable that one step sets without `export` is not kept for the next step. The working folder and exported variables are kept.
- **The container is a normal Docker container, not a security sandbox.** It has no access to your files or to the variables of your shell, but it has internet access, and the steps run as `root` inside it. Do not check a repository that you do not trust.
- **A finding can be wrong.** The tool separates environment problems from documentation problems with fixed rules, and new kinds of false findings are possible. Read the log before you report a finding.

## Before you report a finding to a project

1. Check that the newest commit still has the same text.
2. Search the open and closed issues and pull requests. Someone may have reported it already.
3. Read the contribution rules: some projects want an issue before a pull request, some need a licence agreement, and some do not accept pull requests written with AI.
4. Write facts, not judgements: the command, the error, the commit, the machine and the tool versions, and the proven correction.

## Development

```
git clone https://github.com/sk-20231/setupcheck.git
cd setupcheck
python3 -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

The tests of the run logic use a simulated container. The tests in `tests/test_docker.py` use a real container and are skipped when Docker is not running.

## License

[MIT](LICENSE)
