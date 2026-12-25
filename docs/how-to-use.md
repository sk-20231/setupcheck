# How to use setupcheck

This page takes you from nothing to your first result. It takes about 10 minutes to set up, plus the time of the check itself.

## 1. What you need

- **Docker**, running. On Windows and macOS: Docker Desktop. Check with `docker info`.
- **Python 3.10 or newer.** Check with `python --version`.
- **A coding agent**, for the easy way. The instructions are written for Claude Code; other agents can use them too (see below). Without an agent, you can write the plan file yourself (section 7).
- **Free disk space.** Each check downloads an Ubuntu image and the tools of the project. Large projects can need 10 GB or more while they run.

## 2. Install

Install the tool. On Linux, macOS, or Git Bash on Windows:

```
python3 -m venv .venv
. .venv/bin/activate
pip install git+https://github.com/sk-20231/setupcheck
setupcheck --version
```

In Windows PowerShell:

```
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install git+https://github.com/sk-20231/setupcheck
setupcheck --version
```

If PowerShell says that running scripts is disabled, run this once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

Activate the environment again in each new terminal before you use `setupcheck` (`. .venv/bin/activate`, or `.venv\Scripts\Activate.ps1` in PowerShell).

Install the skill for your agent. The skill is one file, [`skills/setupcheck/SKILL.md`](../skills/setupcheck/SKILL.md). It tells the agent how to read the documents, write the plan, run `setupcheck`, and report only what `setupcheck` proved.

- **Claude Code, as a plugin (the short way):** run these two commands in a terminal.

  ```
  claude plugin marketplace add sk-20231/setupcheck
  claude plugin install setupcheck@setupcheck-marketplace
  ```

  The first command tells Claude Code where the plugin is. The second one installs it for your user account. Start a new Claude Code session, so that it finds the skill; its name is `setupcheck:setupcheck`. To get a newer version later, run `claude plugin marketplace update setupcheck-marketplace` and then `claude plugin update setupcheck@setupcheck-marketplace`, and start a new Claude Code session. To remove it, run `claude plugin uninstall setupcheck@setupcheck-marketplace`. The plugin installs the skill only, not the `setupcheck` tool and not Docker. When the tool is missing or older than the skill needs, the agent asks you and then installs it into its own virtual environment (the folder `.setupcheck-venv` in your home folder).
- **Claude Code, by hand:** copy the folder `skills/setupcheck` to `~/.claude/skills/setupcheck` (for all your projects) or to `.claude/skills/setupcheck` inside one project. Start a new Claude Code session, so that it finds the skill.
- **Other agents:** give the agent the text of `SKILL.md` as its instructions for this task (for example as a file it must read first).

## 3. Your first check

Ask your agent, for example:

> Check the setup instructions of https://github.com/owner/repo with setupcheck.

To check your own project, give the address of your repository, or run the agent inside your local copy.

What the agent then does:

1. It chooses one commit and reads the setup documents (README, CONTRIBUTING and the documents they link to) like a new contributor.
2. It writes a **plan file**: the documented commands in order, the tools that the documents name, and the place where each command is written.
3. It runs `setupcheck run`. The steps run in a new, clean `ubuntu:24.04` container. Nothing runs on your computer.
4. When a step fails, the agent reads the log, finds the cause, and adds **one correction** to the plan. `setupcheck` then runs everything again from zero, in a new container. This repeats, one correction at a time.
5. It writes a short report for the maintainers: `<name>-report.md` next to the plan file.

**How long it takes.** In our tests, one check took between 2 and 45 minutes of container time; a project with several corrections takes longer, because every correction adds one full run from zero. Your agent waits for the runs.

**What it costs.** `setupcheck` itself is free. The reading and thinking are done by your agent, so they use your agent's usage: between 80,000 and 125,000 tokens per check in our tests.

## 4. Read the result

The tool writes its results to `out/<name>/`:

- `report.md`: the result for a person: the first step that fails, the corrections, a comparison for each correction whose step still fails, and a table of every pass.
- `result.json`: the same facts for programs.
- `pass-1/`, `pass-2/`, ...: one log file for each step of each pass.

The outcome is one of these:

| Outcome | What it means |
|---|---|
| `pass` | Every step works exactly as written. |
| `pass_with_fixes` | The steps work only with corrections, and each correction is proven: the step failed without it, passed with it, and a full run from zero passed. |
| `fail` | A step fails, and no correction made the run complete. The report says what is known. |
| `could_not_test` | The test environment stopped the run (network, full disk, too little memory, time limit, no graphical display). This says nothing about the documents. |
| `harness_error` | A preparation step of setupcheck failed. This says nothing about the documents. |

**Proven or not?** Only the corrections in the table "Corrections" of `report.md` with "yes" in both columns are proven. Anything in the agent's report under "Not proven" is a guess with evidence, not a fact.

**A correction with "no".** For a correction whose step still does not pass, the report has the section "Corrections that did not make their step pass". It shows the facts of the last pass without the correction and of the first pass with it: how many steps passed, where the pass stopped, the exit code, and the last lines of the output. A difference shows that the correction changed something. It does not prove the correction; only a full replay that passes does that.

## 5. What to do with a finding

**Your own project:** change the document as the `readme_change` text says, and run the check again. The plan file stays useful: run it again before a release, or after a change of the setup documents.

**Someone else's project:** read the log first: a finding can be wrong. Then follow the checklist in the [README](../README.md#before-you-report-a-finding-to-a-project): is the newest text still the same, has someone reported it already, and what do the contribution rules allow? Write facts, not judgements.

## 6. When something goes wrong

| Problem | What to do |
|---|---|
| "Start Docker" or `docker info` fails | Start Docker Desktop, wait until it is ready, and run again. |
| `could_not_test`, network | Wait a few minutes and run again. |
| `could_not_test`, time limit | Raise the limits: `setupcheck run plan.yml --step-timeout 3600 --total-timeout 7200`. |
| `could_not_test`, disk or memory | Free disk space, or give Docker more memory in the Docker Desktop settings. |
| Exit code 3, "invalid plan" | The message says what to change in the plan file. Check it first with `setupcheck check plan.yml`. |
| A test fails in one run but not in the next | Some tests of a project fail at random. Run once more before you call it a finding. |
| "stopped after 5 passes" | Each correction needs one pass. Set `--max-passes` to the number of corrections plus 1. |

The exit codes of `setupcheck run`: `0` pass; `1` fail or pass_with_fixes (the document needs a change); `2` could not test, or setupcheck itself failed; `3` the plan file is not valid. The exact outcome is always in `result.json`.

## 7. Without an agent

Write the plan file yourself. The [README](../README.md#a-plan-file) shows a complete example, and [`cases/`](../cases/) has ten real plans. Then:

```
setupcheck check myproject.yml    # shows the steps and the corrections; runs nothing
setupcheck run myproject.yml      # runs them in a clean container
```

Add a correction under `fixes:` when a step fails, and run again. `setupcheck` proves it in the same way as for an agent.
