> **Note.** This is the unedited report of a real run of [`cases/langextract.yml`](../cases/langextract.yml) on 2026-12-05. The last correction in the table ends with "or add setuptools to the test extra". That option was not tested; only the `pip install "setuptools>=77.0"` command was. The plan file now says so.

# setupcheck report: langextract

**Outcome: `pass_with_fixes`.** The setup steps work only with corrections. Each correction is proven by a full replay in a new clean container.

- Repository: https://github.com/google/langextract at commit `e086340b154a`
- Clean machine: `ubuntu:24.04`
- Passes: 5, total time: 13.2 min

## First step that fails as written

- Step: `pip-basic` (readme)
- Written in: README.md > Installation > From Source
- Command: `pip install -e .`
- Exit code: 1
- Cause: the documented command fails in a clean environment.

Last lines of the output:

```
error: externally-managed-environment

× This environment is externally managed
╰─> To install Python packages system-wide, try apt install
    python3-xyz, where xyz is the package you are trying to
    install.
    
    If you wish to install a non-Debian-packaged Python package,
    create a virtual environment using python3 -m venv path/to/venv.
    Then use path/to/venv/bin/python and path/to/venv/bin/pip. Make
    sure you have python3-full installed.
    
    If you wish to install a non-Debian packaged Python application,
    it may be easiest to use pipx install xyz, which will manage a
    virtual environment for you. Make sure you have pipx installed.
    
    See /usr/share/doc/python3.12/README.venv for more information.

note: If you believe this is a mistake, please contact your Python installation or OS distribution provider. You can override this, at the risk of breaking your Python installation or OS, by passing --break-system-packages.
hint: See PEP 668 for the detailed specification.
```

## Corrections

| For step | README change | Step passes with it | Full replay passes |
|---|---|---|---|
| `pip-basic` | In README.md "Installation > From Source", add the virtual environment commands that "From PyPI" already shows (python3 -m venv langextract_env, then source langextract_env/bin/activate) before "pip install -e .". On Ubuntu 24.04 the command "pip install -e ." stops with "error: externally-managed-environment" outside a virtual environment. | yes | yes |
| `pylint` | In CONTRIBUTING.md "4. Linting and Testing" and README.md "Linting", replace "pylint --rcfile=.pylintrc langextract tests" by the two commands that tox.ini uses (lint-src and lint-tests): "pylint --rcfile=.pylintrc langextract" and "pylint --rcfile=tests/.pylintrc tests". The written command checks the tests with the rules for the source code and ends with exit code 30 (682 messages in tests/, for example R1735 use-dict-literal, W0212 protected-access, E0401 import-error for "openai"). | yes | yes |
| `tests` | In README.md "Installation > From Source" and "Testing", replace 'pip install -e ".[test]"' by 'pip install -e ".[openai,test]"' (tox.ini installs ".[openai,dev,test]"). Without the "openai" extra, "pytest tests" stops during collection of tests/factory_test.py, tests/inference_test.py and tests/provider_schema_test.py with "ModuleNotFoundError: No module named 'openai'". | yes | yes |
| `tests` | In README.md "Testing" (and CONTRIBUTING.md "4. Linting and Testing"), add 'pip install "setuptools>=77.0"' before "pytest tests" (tox.ini installs it for the plugin-integration environment), or add setuptools to the "test" extra. Without it, three tests in tests/create_provider_plugin_test.py fail with "ModuleNotFoundError: No module named 'setuptools'", because a new virtual environment of Python 3.12 has no setuptools. | yes | yes |

## Pass 1: the steps as written

| # | Kind | Step | Result | Time | Command |
|---|---|---|---|---|---|
| 1 | prereq | `baseline` | ok | 32 s | `export DEBIAN_FRONTEND=noninteractive reachable() { timeout 10 bash -c "exec 3<>/dev/tcp/$1/$2" 2>/dev/null...` |
| 2 | prereq | `s1` | ok | 10 s | `apt-get install -y --no-install-recommends python3 python3-pip python3-venv` |
| 3 | readme | `clone` | ok | 3 s | `git clone https://github.com/google/langextract.git` |
| 4 | readme | `cd` | ok | 0 s | `cd langextract` |
| 5 | implied | `s4` | ok | 0 s | `if b="$(git symbolic-ref -q --short HEAD)"; then git checkout -q -B "$b" e086340b154a7f377946f6ca1679b518a5...` |
| 6 | readme | `pip-basic` | **FAILED** (the documented command fails in a clean environment) | 1 s | `pip install -e .` |

## Pass 2: with 1 correction(s)

| # | Kind | Step | Result | Time | Command |
|---|---|---|---|---|---|
| 1 | prereq | `baseline` | ok | 32 s | `export DEBIAN_FRONTEND=noninteractive reachable() { timeout 10 bash -c "exec 3<>/dev/tcp/$1/$2" 2>/dev/null...` |
| 2 | prereq | `s1` | ok | 9 s | `apt-get install -y --no-install-recommends python3 python3-pip python3-venv` |
| 3 | readme | `clone` | ok | 3 s | `git clone https://github.com/google/langextract.git` |
| 4 | readme | `cd` | ok | 0 s | `cd langextract` |
| 5 | implied | `s4` | ok | 0 s | `if b="$(git symbolic-ref -q --short HEAD)"; then git checkout -q -B "$b" e086340b154a7f377946f6ca1679b518a5...` |
| 6 | fix | `fix-before-pip-basic` | ok | 4 s | `python3 -m venv langextract_env && source langextract_env/bin/activate` |
| 7 | readme | `pip-basic` | ok | 35 s | `pip install -e .` |
| 8 | readme | `pip-dev` | ok | 23 s | `pip install -e ".[dev]"` |
| 9 | readme | `pip-test` | ok | 6 s | `pip install -e ".[test]"` |
| 10 | readme | `pylint` | **FAILED** (the documented command fails in a clean environment) | 28 s | `pylint --rcfile=.pylintrc langextract tests` |

## Pass 3: with 2 correction(s)

| # | Kind | Step | Result | Time | Command |
|---|---|---|---|---|---|
| 1 | prereq | `baseline` | ok | 27 s | `export DEBIAN_FRONTEND=noninteractive reachable() { timeout 10 bash -c "exec 3<>/dev/tcp/$1/$2" 2>/dev/null...` |
| 2 | prereq | `s1` | ok | 12 s | `apt-get install -y --no-install-recommends python3 python3-pip python3-venv` |
| 3 | readme | `clone` | ok | 3 s | `git clone https://github.com/google/langextract.git` |
| 4 | readme | `cd` | ok | 0 s | `cd langextract` |
| 5 | implied | `s4` | ok | 0 s | `if b="$(git symbolic-ref -q --short HEAD)"; then git checkout -q -B "$b" e086340b154a7f377946f6ca1679b518a5...` |
| 6 | fix | `fix-before-pip-basic` | ok | 5 s | `python3 -m venv langextract_env && source langextract_env/bin/activate` |
| 7 | readme | `pip-basic` | ok | 37 s | `pip install -e .` |
| 8 | readme | `pip-dev` | ok | 22 s | `pip install -e ".[dev]"` |
| 9 | readme | `pip-test` | ok | 5 s | `pip install -e ".[test]"` |
| 10 | fix | `pylint` | ok | 40 s | `pylint --rcfile=.pylintrc langextract && pylint --rcfile=tests/.pylintrc tests` |
| 11 | readme | `tests` | **FAILED** (the documented command fails in a clean environment) | 3 s | `pytest tests` |

## Pass 4: with 3 correction(s)

| # | Kind | Step | Result | Time | Command |
|---|---|---|---|---|---|
| 1 | prereq | `baseline` | ok | 25 s | `export DEBIAN_FRONTEND=noninteractive reachable() { timeout 10 bash -c "exec 3<>/dev/tcp/$1/$2" 2>/dev/null...` |
| 2 | prereq | `s1` | ok | 9 s | `apt-get install -y --no-install-recommends python3 python3-pip python3-venv` |
| 3 | readme | `clone` | ok | 2 s | `git clone https://github.com/google/langextract.git` |
| 4 | readme | `cd` | ok | 0 s | `cd langextract` |
| 5 | implied | `s4` | ok | 0 s | `if b="$(git symbolic-ref -q --short HEAD)"; then git checkout -q -B "$b" e086340b154a7f377946f6ca1679b518a5...` |
| 6 | fix | `fix-before-pip-basic` | ok | 4 s | `python3 -m venv langextract_env && source langextract_env/bin/activate` |
| 7 | readme | `pip-basic` | ok | 35 s | `pip install -e .` |
| 8 | readme | `pip-dev` | ok | 24 s | `pip install -e ".[dev]"` |
| 9 | fix | `pip-test` | ok | 8 s | `pip install -e ".[openai,test]"` |
| 10 | fix | `pylint` | ok | 42 s | `pylint --rcfile=.pylintrc langextract && pylint --rcfile=tests/.pylintrc tests` |
| 11 | readme | `tests` | **FAILED** (the documented command fails in a clean environment) | 46 s | `pytest tests` |

## Pass 5: with 4 correction(s)

| # | Kind | Step | Result | Time | Command |
|---|---|---|---|---|---|
| 1 | prereq | `baseline` | ok | 24 s | `export DEBIAN_FRONTEND=noninteractive reachable() { timeout 10 bash -c "exec 3<>/dev/tcp/$1/$2" 2>/dev/null...` |
| 2 | prereq | `s1` | ok | 10 s | `apt-get install -y --no-install-recommends python3 python3-pip python3-venv` |
| 3 | readme | `clone` | ok | 2 s | `git clone https://github.com/google/langextract.git` |
| 4 | readme | `cd` | ok | 0 s | `cd langextract` |
| 5 | implied | `s4` | ok | 0 s | `if b="$(git symbolic-ref -q --short HEAD)"; then git checkout -q -B "$b" e086340b154a7f377946f6ca1679b518a5...` |
| 6 | fix | `fix-before-pip-basic` | ok | 4 s | `python3 -m venv langextract_env && source langextract_env/bin/activate` |
| 7 | readme | `pip-basic` | ok | 33 s | `pip install -e .` |
| 8 | readme | `pip-dev` | ok | 24 s | `pip install -e ".[dev]"` |
| 9 | fix | `pip-test` | ok | 10 s | `pip install -e ".[openai,test]"` |
| 10 | fix | `pylint` | ok | 48 s | `pylint --rcfile=.pylintrc langextract && pylint --rcfile=tests/.pylintrc tests` |
| 11 | fix | `fix-before-tests` | ok | 3 s | `pip install "setuptools>=77.0"` |
| 12 | readme | `tests` | ok | 75 s | `pytest tests` |
| 13 | readme | `s10` | skipped: needs a running Ollama server with the gemma2:2b model | 0 s | `tox -e ollama-integration` |
