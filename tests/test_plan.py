from pathlib import Path

import pytest

from setupcheck.installers import resolve_use
from setupcheck.plan import PlanError, apply_fixes, load_plan, parse_plan

CASES = sorted((Path(__file__).parent.parent / "cases").glob("*.yml"))
REPO = "https://example.com/owner/project"


def test_the_ten_study_cases_exist():
    assert len(CASES) == 10


@pytest.mark.parametrize("path", CASES, ids=lambda p: p.stem)
def test_every_case_file_is_a_valid_plan(path):
    plan = load_plan(path)
    assert plan.name == path.stem
    assert plan.commit, "every case tests a fixed commit"
    assert any(step.run.startswith("git checkout -q " + plan.commit) for step in plan.steps)
    assert any(step.kind == "readme" and not step.skip for step in plan.steps)
    for step in plan.steps:
        assert step.source, f"step {step.id} must say where it is written"


def test_step_kinds_and_automatic_ids():
    plan = parse_plan(
        {
            "repo": REPO,
            "commit": "abc1234",
            "steps": [
                {"use": "python"},
                {"run": "git clone x && cd x", "kind": "implied"},
                {"pin": True},
                {"id": "build", "run": "make build", "source": "README.md > Build"},
                {"run": "make serve", "skip": "never ends"},
            ],
        }
    )
    assert [s.kind for s in plan.steps] == ["prereq", "implied", "implied", "readme", "readme"]
    assert [s.id for s in plan.steps] == ["s1", "s2", "s3", "build", "s5"]
    assert plan.steps[2].run == "git checkout -q abc1234"
    assert plan.steps[4].skip == "never ends"
    assert plan.image == "ubuntu:24.04"


@pytest.mark.parametrize(
    "data, words",
    [
        ([], "mapping"),
        ({"steps": [{"run": "make"}]}, "repo"),
        ({"repo": REPO}, "steps"),
        ({"repo": REPO, "steps": [{"run": "make"}], "extra": 1}, "unknown key"),
        ({"repo": REPO, "name": "../outside", "steps": [{"run": "make"}]}, "'name'"),
        ({"repo": REPO, "image": "--privileged", "steps": [{"run": "make"}]}, "'image'"),
        ({"repo": REPO, "steps": [{"run": "make", "use": "python"}]}, "exactly one"),
        ({"repo": REPO, "steps": [{"use": "cobol"}]}, "not a known tool"),
        ({"repo": REPO, "steps": [{"pin": True}, {"run": "make"}]}, "needs 'commit'"),
        ({"repo": REPO, "commit": "not-a-commit", "steps": [{"run": "make"}]}, "commit"),
        ({"repo": REPO, "steps": [{"id": "a", "run": "x"}, {"id": "a", "run": "y"}]}, "two times"),
        ({"repo": REPO, "steps": [{"id": "Bad Id", "run": "x"}]}, "may contain only"),
        ({"repo": REPO, "steps": [{"run": "x", "timeout": 0}]}, "timeout"),
        ({"repo": REPO, "steps": [{"run": "x", "kind": "magic"}]}, "kind"),
        ({"repo": REPO, "steps": [{"use": "python"}]}, "no README step"),
        ({"repo": REPO, "steps": [{"run": "x", "skip": "never ends"}]}, "no README step"),
        ({"repo": REPO, "steps": [{"id": "a", "run": "x"}], "fixes": [{"for": "b", "insert_before": "y", "readme_change": "z"}]}, "'for'"),
        ({"repo": REPO, "steps": [{"id": "a", "run": "x"}], "fixes": [{"for": "a", "insert_before": "y"}]}, "readme_change"),
        ({"repo": REPO, "steps": [{"id": "a", "run": "x"}], "fixes": [{"for": "a", "readme_change": "z"}]}, "exactly one"),
        ({"repo": REPO, "steps": [{"id": "a", "run": "x"}], "fixes": [{"for": "a", "replace": "a", "readme_change": "z"}]}, "'run' or 'use'"),
        ({"repo": REPO, "steps": [{"id": "a", "run": "x"}], "fixes": [{"for": "a", "replace": "nope", "run": "y", "readme_change": "z"}]}, "'replace'"),
    ],
)
def test_invalid_plans_get_a_clear_message(data, words):
    with pytest.raises(PlanError) as error:
        parse_plan(data)
    assert words in str(error.value)


def test_a_missing_file_is_a_plan_error(tmp_path):
    with pytest.raises(PlanError):
        load_plan(tmp_path / "nothing.yml")


def test_a_file_that_is_not_yaml_is_a_plan_error(tmp_path):
    path = tmp_path / "bad.yml"
    path.write_text("steps: [unclosed", encoding="utf-8")
    with pytest.raises(PlanError):
        load_plan(path)


def test_apply_fixes_inserts_and_replaces(plan_of):
    plan = plan_of(
        [{"id": "node", "use": "node-lts"}, {"id": "install", "run": "pnpm install"}, {"id": "build", "run": "pnpm build"}],
        fixes=[
            {"for": "install", "replace": "node", "use": "node@22", "readme_change": "say Node 22"},
            {"for": "build", "insert_before": "export CI=1", "readme_change": "set CI"},
        ],
    )
    assert [s.id for s in apply_fixes(plan, ())] == ["node", "install", "build"]

    steps = apply_fixes(plan, plan.fixes)
    assert [s.id for s in steps] == ["node", "install", "fix-before-build", "build"]
    assert [s.kind for s in steps] == ["fix", "readme", "fix", "readme"]
    assert "setup_22.x" in steps[0].run
    assert steps[2].run == "export CI=1"


def test_use_names():
    assert "python3-venv" in resolve_use("python")
    assert "setup_lts.x" in resolve_use("node-lts")
    assert "setup_22.x" in resolve_use("node@22")
    assert "--channel 10.0" in resolve_use("dotnet@10.0")
    assert 'want="1.27"' in resolve_use("go@1.27")
    assert 'want="go.mod"' in resolve_use("go@go.mod")
    assert resolve_use("apt:jq python3").endswith("jq python3")
    for bad in ("node@latest", "apt:", "apt:jq; rm -rf /", "go@", "dotnet@ten"):
        with pytest.raises(ValueError):
            resolve_use(bad)
