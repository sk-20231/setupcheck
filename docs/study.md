# Study: do the setup steps of popular repositories work?

**Question.** When a newcomer follows the setup steps of a popular open source project exactly as they are written, do the steps work?

**Short answer.** In 5 of 10 popular repositories, a documented setup step failed on a clean Ubuntu 24.04 machine (December 2026). In 2 of them, a second wrong step was hidden behind the first one.

Every result below is a fact about one commit on one date. The tools around a document change all the time (a new Ubuntu, a new Node.js), and a team's own computers are already set up, so this kind of drift is normal. It is not a judgement of the projects. Several of them may have changed their documents since.

## Method

1. **Repositories.** Five languages (Python, TypeScript, Go, Rust, C#). For each language, the first two repositories in the GitHub list sorted by stars (8,000 to 40,000 stars, read on 2026-12-01) that are real software, build on Linux and are not very large. A repository whose README and CONTRIBUTING file contain no setup commands was replaced by the next one in the list (aquasecurity/trivy by quivr, ueberdosis/tiptap by CopilotKit).
2. **Steps.** The steps that a new contributor follows to build the project from source and to run its tests, as written in the README or in the document that the README links to for this purpose.
3. **Clean machine.** A plain `ubuntu:24.04` container with `git`, `curl`, `sudo`, a C compiler and `make`.
4. **Requirements.** Tools that the document names (for example "Go 1.27") are installed in the standard official way. When no version is named, the current stable version is used.
5. **Exactly as written.** Commands are copied without changes. Two changes are allowed and are written in the plan: a placeholder such as `<your-fork>` becomes the original repository, and a step that every reader must do but that is not written (for example `git clone`) is added and marked as "implied".
6. **Fixed commit.** Each plan tests the commit that was read, so a run can be repeated. The plans are in [`cases/`](../cases/).
7. **Proof.** A failure is counted only after a person read the log. A correction is counted only when the step passes with it and a full replay from zero passes in a new clean container.

The first version of the study ran as shell scripts on GitHub Actions. The same 10 plans were then run again with `setupcheck` on a local machine, and 8 of them gave the same results (dioxus and semantic-kernel were not run again: they need more disk space and time than the local machine had).

## Results (commits read on 2026-12-01)

| Repository | Result | First step that failed | What happened |
|---|---|---|---|
| stanfordnlp/dspy | passed | | |
| xyflow/xyflow | passed | | |
| tailscale/tailscale | passed | | |
| AlexsJones/llmfit | passed | | |
| iOfficeAI/OfficeCLI | passed | | |
| google/langextract | failed | `pip install -e .` | Ubuntu 24.04 refuses `pip` outside a virtual environment ("externally-managed-environment"), and the "From Source" steps create none. |
| CopilotKit/CopilotKit | failed | `pnpm install` | The text asks for "Node.js 20.x or later". With the current LTS version (Node 26) the dependency `better-sqlite3` does not compile. The repository's own `.nvmrc` says 22. |
| DioxusLabs/dioxus | failed | `cargo check --workspace --examples --tests` | `openssl-sys` does not find OpenSSL; `libssl-dev` is not in the documented package list. |
| microsoft/semantic-kernel | failed | `bash build.sh` | The script is in the folder `dotnet`, and the text does not say so. |
| The-Vibe-Company/quivr | failed | `make check` | The check also needs Node.js and the Python packages `pglast` and `PyYAML`, which are not named. |

### Second failures behind the first one

| Repository | After the first correction |
|---|---|
| google/langextract | `pytest tests` stops with `No module named 'openai'`; the documented install commands do not install it. A coding agent with the setupcheck skill later found two more: the tests also need `setuptools`, and the documented `pylint` command checks the tests with the rules for the source code. All four corrections are proven by a full replay. |
| CopilotKit/CopilotKit | The documented `cd CopilotKit` fails: the reader is already in the project folder. |

### How strong is each failure

- **Fails for every newcomer on a current Ubuntu:** langextract, dioxus.
- **Fails because a requirement is not named:** quivr.
- **Fails only with the newest allowed tool version:** CopilotKit ("20.x or later" allows Node 26).
- **Fails only for a reader who follows the text literally:** semantic-kernel. An experienced developer would find the script.

## A second, smaller sample

In December 2026, a coding agent with the setupcheck skill also checked 5 smaller popular repositories (motdotla/dotenv, go-chi/chi, simonw/sqlite-utils, PyCQA/isort, orhun/git-cliff). The agent wrote each plan from the documents alone.

- 4 of 5 passed, after two defects of setupcheck itself were corrected (the tool left git on no branch, and it could not use SSH clone addresses).
- 1 of 5 had a real documentation defect: the contributor guide of go-chi/chi uses `go get -u -d` outside a module, which current Go versions refuse. Another contributor had already proposed a fix (go-chi/chi#1255).

## Limits

- Ten repositories is a small sample. The result is an indication, not a statistic.
- Very large projects, and projects that need Windows, a graphics card or a database, are not in the sample.
- The study follows the text literally. An experienced person often corrects a small error without noticing it.
