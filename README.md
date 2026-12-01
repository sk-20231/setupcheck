# setupcheck

**Do the setup steps in your README still work?**

Setup steps become wrong without anyone noticing, because the computers of the team are already set up. Newcomers and AI coding agents then lose hours. `setupcheck` runs the steps in a clean container, exactly as they are written, and tells you the first step that fails. When a correction is known, it proves the correction by a full replay in a new clean container.

Status: early development. Version 0.1 reads the steps from a small plan file that a person writes. A later version will create the plan from the README.

## Why

In a study of ten popular repositories (December 2026), the documented setup steps failed in five. In two of them, a second wrong step was hidden behind the first one. The ten plans are in [`cases/`](cases/).

## How it works

1. A **plan** lists the steps of one repository: the commands from the README, the tools that the README names as requirements, and optional corrections.
2. `setupcheck` starts a plain `ubuntu:24.04` container with only `git`, `curl`, `sudo`, a C compiler and `make`. Nothing of your computer is shared with the container.
3. **Pass 1** runs the steps exactly as written and stops at the first failure.
4. When the plan has a correction for the failed step, the next pass starts **from zero in a new container** with the correction applied. This repeats until a pass finishes without a failure.
5. A failure caused by the test environment (network, full disk, time limit, no graphical display) is reported as "could not test". It is never counted against the README.

A correction is reported as proven only when the step failed without it, passed with it, and the whole final pass finished in a clean container.

## Use

Requirements: Python 3.10 or newer, and a running Docker service.

```
pip install -e .
setupcheck check cases/langextract.yml     # show the steps, run nothing
setupcheck run cases/langextract.yml       # run them in a clean container
```

The report is written to `out/<plan name>/report.md` and `result.json`. Each step has its own log file.

Exit codes of `setupcheck run`: `0` every step works as written; `1` the README needs a change; `2` could not test, or setupcheck itself failed; `3` the plan file is not valid.

## A plan file

```yaml
name: langextract
repo: https://github.com/google/langextract
commit: e086340b154a7f377946f6ca1679b518a588b15a   # optional: test one fixed commit
steps:
  - use: python                    # a requirement that the README names
  - run: git clone https://github.com/google/langextract.git
    source: "README.md > Installation > From Source"
  - run: cd langextract
  - pin: true                      # check out the fixed commit here
  - id: pip-basic
    run: pip install -e .          # copied exactly from the README
  - run: npm run dev
    skip: starts a server that never ends
fixes:
  - for: pip-basic                 # the step that fails without the correction
    insert_before: python3 -m venv .venv && . .venv/bin/activate
    readme_change: Create and activate a virtual environment before the pip commands.
```

Kinds of step: a `run` step is a README command by default; `kind: implied` marks a step that every reader must do but the README does not write (for example `git clone`); a `use` step installs a named requirement in the standard official way.

Names for `use`: `python`, `node-lts`, `node@<major>`, `pnpm`, `rust`, `uv`, `dotnet@<channel>`, `go@<version>`, `go@go.mod`, `apt:<package ...>`.

A correction either inserts a command before the failing step (`insert_before`), or replaces a step (`replace: <step id>` with `run` or `use`).

## Limits

- Linux only (`ubuntu:24.04`).
- A variable that one step sets without `export` is not kept for the next step. The working folder and exported variables are kept.
- Steps that need a database, secrets, Docker inside the container, or a graphical display cannot be tested.

## Development

```
pip install -e ".[dev]"
pytest
```

The tests of the run logic use a simulated container. The tests in `tests/test_docker.py` use a real container and are skipped when Docker is not running.
