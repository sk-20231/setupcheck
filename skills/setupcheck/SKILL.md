---
name: setupcheck
description: Test whether the setup instructions of a repository (README, CONTRIBUTING) work on a clean machine, find the cause of each failure, and prove each correction with the setupcheck tool. Use when asked to check, test or correct setup, install or build instructions.
---

# Test setup instructions with setupcheck

You test the setup instructions of one repository. You write the steps into a plan file, run them in a clean container with the `setupcheck` command, find the cause of each failure, and add corrections. `setupcheck` proves each correction by a replay in a new clean container.

Your part is reading and thinking. The proof is the part of `setupcheck`. Report a correction as proven only when `setupcheck` proved it.

## Before you start

1. `setupcheck --version` must work and must show `0.1.1` or newer. If the command is missing or older, tell the user what you want to install and where, and ask before you install. Install it into its own virtual environment, never into the system Python:
   - Linux and macOS: `python3 -m venv ~/.setupcheck-venv`, then `~/.setupcheck-venv/bin/pip install --upgrade --force-reinstall git+https://github.com/sk-20231/setupcheck`. The command is then `~/.setupcheck-venv/bin/setupcheck`.
   - Windows: `python -m venv "$HOME/.setupcheck-venv"`, then `"$HOME/.setupcheck-venv/Scripts/pip" install --upgrade --force-reinstall git+https://github.com/sk-20231/setupcheck`. The command is then `"$HOME/.setupcheck-venv/Scripts/setupcheck"`. In PowerShell, put the call operator before each quoted path: `& "$HOME/.setupcheck-venv/Scripts/setupcheck" --version`.

   Call the tool by this full path in every later command, because a new terminal does not keep an activated environment. The install needs Python 3.10 or newer and git. If one of them is missing, stop and tell the user. In a local copy of the setupcheck repository, `pip install -e .` in a virtual environment also works.
2. `docker info` must work. If it does not, stop and ask the user to start Docker.
3. One run takes between 2 and 45 minutes. Start `setupcheck run` in the background when your tools have a time limit, and wait for it to finish.
4. Never run the setup commands on the machine of the user. They run only inside the container that `setupcheck` starts.

## Step 1: Read the instructions

1. Choose one commit of the repository and write down its full id. Read each file at this same commit, not at the newest state of the branch, so that the run can be repeated.
2. Read `README.md` and `CONTRIBUTING.md`. Follow links to other setup documents in the same repository (for example `docs/development.md`).
3. Choose one path through the instructions: the path "build from source and run the tests" for Linux. Ignore the paths for Windows, macOS, Docker images and published packages (`pip install <name>`, `npm install <name>`).
4. Do not read build files, CI files or source code yet. First write the plan only from the documents, in the way a new contributor reads them.

### Where the path ends

The path has two parts.

- **Main path:** the requirements, clone, install, build, and the documented command that runs the tests. The main path ends at the test command. If the documents name no test command, it ends at the build command.
- **Contributor checks:** commands that the documents tell a contributor to run and that only check the code, for example lint and type check. Put them after the last step of the main path, also when the document writes them earlier. A failure in a check then cannot hide a failure in the main path.

These do not belong in the plan:

- Formatters and other commands that change the files.
- Git commands for the contributor's own work (`git add`, `git commit`, `git push`) and the installation of git hooks (`pre-commit install`).
- Commands that start the program for use (put them in the plan with `skip:` only when they are part of the documented build and test path; see rule 6 below).

Name what you left out in a comment at the top of the plan.

### When the document gives a choice

- **"A or B", or two equal paths:** take the path that the document marks as recommended. If no path is marked, take the first one. Name the other path in a comment at the top of the plan as "not tested".
- **A command that the document repeats** (for example `git clone` in "Installation" and again in "Testing"): run it one time, at its first place. Say so in a comment.
- **Steps from different sections:** keep the order of the document inside one section. Between sections, use the order that a new contributor needs: requirements, clone, install, build, tests, then the contributor checks.
- **A note that covers a command:** when the document has a general note (for example "use the `uv run` prefix for every Python command"), write the command in the way the note says, and name the note in a comment on that step. This is not a changed command and not a finding.

## Step 2: Write the plan file

Write `<name>.yml` in your working folder. The example is an invented project; do not copy its commands.

```yaml
# Path: README.md > "Build from source" (Linux).
# Not in the plan: "go install <address>@latest" (published package), "gofmt -w ." (changes files).
name: example-tool
repo: https://github.com/example-org/example-tool
commit: 0123456789abcdef0123456789abcdef01234567
steps:
  - id: go
    use: go@1.24                     # a requirement that the document names: "Go 1.24"
  - run: git clone https://github.com/example-org/example-tool.git
    source: "README.md > Build from source"
  - run: cd example-tool
    source: "README.md > Build from source"
  - pin: true                        # check out the fixed commit; put it directly after the "cd"
  - id: build
    run: go build ./cmd/example-tool
    source: "README.md > Build from source"
  - id: tests
    run: make test-all
    source: "CONTRIBUTING.md > Running the tests"
  - id: vet                          # a contributor check: after the tests
    run: go vet ./...
    source: "CONTRIBUTING.md > Before you open a pull request"
  - run: ./example-tool serve
    source: "README.md > Build from source"
    skip: starts a server that never ends
```

Rules:

1. **Copy each command exactly.** Do not repair a command, also when you can see that it is wrong. A wrong command must fail in pass 1; that failure is the finding.
2. **`source`** names the file and the heading where the command is written.
3. **`use:`** is for a tool that the document names as a requirement. Known names: `python`, `node-lts`, `node@<major>`, `pnpm`, `rust`, `uv`, `dotnet@<channel>`, `go@<version>`, `go@go.mod`, `apt:<package ...>`. When the document names a version range ("Node 20 or later"), use the newest version that the range allows. When the document names no tool at all for a language, do not add a `use:` step for it, with one exception: the language of the project itself (for example `python` for a Python project that only says "pip install").
4. **`kind: implied`** is for a step that every reader must do but the document does not write, for example `git clone` and `cd` before a build command. Use it rarely.
5. **`pin: true`** needs `commit` at the top. Put it directly after the step that enters the cloned folder.
6. **`skip: <reason>`** is for a step that cannot run in the container: a server that never ends, a step that needs Docker, a database, secrets, a paid service or a graphical display. The step stays in the plan and is reported as skipped.
7. **`id`**: give an id to every step that can fail (a-z, 0-9, `-`, `_`). A correction refers to this id. A `use:` step needs an id only when a correction may replace it.
8. One step keeps the working folder and exported variables of the step before it. A variable that is set without `export` is lost.
9. **Placeholders.** When the document has a placeholder for the address of your own copy of the repository (`<your-username>`, `{url-to-your-fork}`), put the address of the original repository in its place. When a placeholder stands for a secret or an account (an API key, a token), do not invent a value: mark the step with `skip:`. **SSH clone addresses** (`git clone git@github.com:owner/repo.git`, `ssh://...`) need the reader's own SSH key, and the clean machine has none: write the HTTPS address of the same repository and name the SSH address in `source:`. `setupcheck check` rejects an SSH clone address. Never report the SSH address as a defect of the document. Say every such change in a comment at the top of the plan.
10. **`image:`** at the top of the plan names the Docker image of the clean machine. Leave it out; the default is `ubuntu:24.04`. Set it only when the document names another Linux system.

Check the plan: `setupcheck check <name>.yml`. It prints the steps and runs nothing. Exit code 3 means the plan is not valid; the message says what to change.

## Step 3: Run

```
setupcheck run <name>.yml --out out
```

Results are in `out/<name>/`: `report.md`, `result.json`, and one log file for each step in `pass-<n>/`.

**Passes and time.** One run has several passes. Pass 1 runs the steps as written. Each correction adds one more pass, and each pass starts from zero in a new container. So a run with 3 corrections has 4 passes and needs about 4 times the time of pass 1. Each run is longer than the run before it.

- `--total-timeout` (default 3600 seconds) is the limit for all passes together. `--step-timeout` (default 1800 seconds) is the limit for one step. For a large build or many corrections, raise both, for example `--step-timeout 3600 --total-timeout 7200`.
- `--max-passes` (default 5) allows 4 corrections. With 5 or more corrections, set `--max-passes` to the number of corrections plus 1.

**Read the outcome from `result.json`, not from the exit code.** The exit codes of `setupcheck run` are: 0 = `pass`; 1 = `fail` and also `pass_with_fixes`; 2 = `could_not_test` or `harness_error`; 3 = the plan is not valid.

| Outcome in `result.json` | Meaning | What you do |
|---|---|---|
| `pass` | Every step works as written. | Go to step 6. |
| `pass_with_fixes` | The steps work only with your corrections. All are proven. | Go to step 6. |
| `fail` | A step fails and no correction makes the run complete. | Go to step 4. |
| `could_not_test` | The environment stopped the run: network, disk, memory, time limit or display. | Do not blame the document. See step 5. |
| `harness_error` | A preparation step failed, not a step of the document. | Read the log. Usually a `use:` step is wrong. Correct the plan. |

**`step_passed` and `replay_passed`.** Each correction in `result.json` has these two values. Both describe only the last pass of the run:

- `step_passed`: the step named in `for:` passed in the last pass.
- `replay_passed`: the whole last pass finished without a failure.

So when the outcome is `fail`, a correction that works can still show `false`. Example: a step has two causes and only the first one is corrected; the step still fails, and `step_passed` is `false`. To see whether a correction helped, first read its `comparison` in `result.json`: it has the facts of the last pass without the correction (`without`) and of the first pass with it (`with`): the number of steps that passed, the step where the pass stopped, the exit code and the last lines of the output. `same_step` and `same_output` say whether the two passes stopped at the same step and with the same last lines. The comparison holds only the last 30 lines of each output, so then compare the two whole log files (a different error, or fewer errors, means progress). `comparison` is `null` when the step passed. A correction is proven only when the outcome is `pass_with_fixes`.

## Step 4: Find the cause and add one correction

1. In `result.json`, read the failure of the **last** pass: the last entry of `passes`, the step with `"status": "failed"`. Read its whole log file, not only the last lines. The first error in a log is often the cause, and the last lines are often only its effects.
2. Now you may read other files of the repository at the fixed commit to find the cause: build files, `package.json`, `pyproject.toml`, `Makefile`, `.nvmrc`, `go.mod`, CI files, scripts that the failed command calls. CI files are useful: they show the setup that really works.
3. Write the cause in one sentence, with the evidence from the log. If you cannot name evidence, you do not know the cause yet.
4. Add **one** correction under `fixes:` for the step that failed. The example continues the invented project of step 2:

   ```yaml
   fixes:
     - for: build                      # the id of the step that fails without the correction
       insert_before: go generate ./...
       readme_change: >-
         In README.md "Build from source", add "go generate ./..." before "go build ./cmd/example-tool".
         Without it the build stops with "undefined: assets.Files".
     - for: tests                      # the step that fails
       replace: tests                  # the step that is changed (can be an earlier step)
       run: make test                  # or "use: <name>" to replace a requirement step
       readme_change: >-
         In CONTRIBUTING.md "Running the tests", replace "make test-all" by "make test".
         The Makefile has no target "test-all"; the command stops with "No rule to make target 'test-all'".
   ```

   - `insert_before` adds a command before the failing step. `replace` changes one step; use `run: "true"` to remove a step.
   - `readme_change` is one or two sentences that tell the maintainers what to change in the document, and why. This sentence is the product of your work. Name the section, the exact command, and the error it prevents.
   - Several corrections for the same step are allowed. `setupcheck` adds them one at a time, in the order of the file.
5. Keep every earlier correction and run again (step 3). `setupcheck` replays everything from zero.

Rules for corrections:

- **The smallest correction that a maintainer would accept.** Prefer a command that the repository already contains (a requirements file, a script, a documented extra) over your own list of packages.
- **Never change a step under `steps:` to make it pass.** The steps are the document. Only `fixes:` may change behaviour.
- **Never hide a failure**: no `|| true`, no removed test, no skipped check, no `--force` without a reason that a maintainer would accept.
- **Never make a check weaker than the document says**, for example fewer folders, fewer rules or fewer tests. One exception: the repository's own configuration (CI file, `tox.ini`, `Makefile`) runs the check with exactly your command. Then name that file in `readme_change`. "The CI does the same" without the name of the file is not a reason.
- **One correction for each round.** A second wrong step is often hidden behind the first one. You see it only after the first correction works. This also applies when one log shows two independent causes: correct the first cause, run again, and correct the second cause only when the new log still shows it.
- When a correction did not help, read the new log. Either replace the correction (it was wrong) or add a second one (a second cause for the same step). Do not keep a correction that has no effect.
- A step that only fails because it needs something the container cannot have (Docker, a database, secrets, a display) is not corrected with a command. If the document says that the step needs no such thing, that is a finding for the report: "the document says X, but the step needs Y".

**`readme_change` may claim only what the replay proved.** The replay proves one thing: with this exact command at this place, the steps of the plan pass. So:

- Write the command that ran, not a different command that you expect to work in the same way.
- Do not offer a second solution with "or" (for example "or add the package to the test extra") when the replay did not run it.
- Do not say that other sections or other files need the same change, unless a step from that section is in the plan and was corrected.
- An explanation of the cause ("because ...") must come from the log or from a file of the repository that you read.

Put other ideas into the part "Not proven" of your report.

Stop after 4 rounds of corrections, or when you have no correction with evidence. A result of `fail` with a clear explanation is a valid result.

## Step 5: When the result is "could not test"

- `time_limit`: run again with higher limits.
- `environment_network`: wait some minutes and run again. Two times is enough.
- `environment_disk` or `environment_memory`: tell the user. Do not delete anything on the machine of the user.
- `environment_display`: mark the step with `skip:` and a reason, and run again.
- `unclear`: the log shows a network error, but the network works. Read the log and decide: a wrong address in the document is a finding; a short network problem needs a second run.

A test of the project that fails only in some runs is not a mistake of the document. When a failure looks random (a timeout inside one test, a different test failing than before), run one more time before you write a correction.

## Step 6: Report

Write your report for the maintainers of the repository as `<name>-report.md` in your working folder, next to the plan file. The file `out/<name>/report.md` is the report of the tool: it has the full tables of every pass. Your report is the short text for a person; refer to the report of the tool for the details, and do not copy its tables.

Use these parts, in this order:

1. **Result**: the repository, the commit, the outcome, and the first step that fails as written (file, heading, command, the important error line). Name the clean machine: the Docker image (`image` in `result.json`) and the version of each language tool. Take the version from the log of the requirement step (kind `prereq`) in `pass-1/`. If the log does not show the version, write "version not shown".
2. **Proven corrections**: only when the outcome is `pass_with_fixes`, and only corrections where `result.json` has `"step_passed": true` and `"replay_passed": true`. For each one: the `readme_change` sentence, the command, and whether the step is in the main path or is a contributor check.
3. **Not proven**: corrections that helped partly, causes that you found but could not test (for example "needs Docker"), and anything you only suspect. Say clearly that these are not proven. For a correction that helped partly, give the facts from its `comparison` (for example the error before and the error after), and do not describe the change with words that the logs do not support.
4. **Not tested**: the skipped steps with the reasons, and the paths and commands that you left out of the plan.
5. The plan file, so that anyone can repeat the run.

Write facts, not judgements: "this step failed on `ubuntu:24.04` with Python 3.12 at commit `abc1234`", not "the README is broken". A document can become wrong because the tools around it changed, so name the versions and the commit.

Do not open an issue or a pull request, and do not contact the maintainers, unless the user asks for it. When the user asks, check these first and tell the user what you found:

1. **The newest commit.** Is the tested text still the same on the default branch? If not, test again.
2. **Existing issues and pull requests**, open and closed, about the same step. If one already covers the finding, do not open another; you can add new, proven facts to it.
3. **The contribution rules** of the project (CONTRIBUTING.md, the pull request template, the code of conduct): an issue may be required before a pull request; a licence agreement may be required; some projects do not accept pull requests written with AI, and some ask you to say that AI was used; some protect their documentation files. When the rules do not allow a pull request, an issue may still be welcome.
