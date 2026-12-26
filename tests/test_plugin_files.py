"""Checks of the files that make this repository a Claude Code plugin.

These tests read the files only. They do not need Claude Code or Docker.
"""

import json
import re
from pathlib import Path

import setupcheck

ROOT = Path(__file__).parent.parent
PLUGIN = ROOT / ".claude-plugin" / "plugin.json"
MARKETPLACE = ROOT / ".claude-plugin" / "marketplace.json"
SKILL = ROOT / "skills" / "setupcheck" / "SKILL.md"

VERSION = re.compile(r"\d+\.\d+\.\d+")


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _numbers(version):
    return tuple(int(part) for part in version.split("."))


def _skill_header():
    """The keys and values between the two '---' lines at the start of SKILL.md."""
    lines = SKILL.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "---", "SKILL.md must start with a '---' line"
    end = lines.index("---", 1)
    header = {}
    for line in lines[1:end]:
        key, _, value = line.partition(":")
        header[key.strip()] = value.strip()
    return header


def test_plugin_file_has_the_needed_fields():
    plugin = _json(PLUGIN)
    assert plugin["name"] == "setupcheck"
    assert VERSION.fullmatch(plugin["version"]), plugin["version"]
    assert plugin["description"].strip()


def test_marketplace_file_offers_this_plugin():
    marketplace = _json(MARKETPLACE)
    assert marketplace["name"].strip()
    assert marketplace["owner"]["name"].strip()
    plugins = marketplace["plugins"]
    assert [item["name"] for item in plugins] == [_json(PLUGIN)["name"]]
    # "./" means: the plugin is the repository itself.
    assert plugins[0]["source"] == "./"


def test_skill_header_has_name_and_description():
    header = _skill_header()
    # Claude Code finds the skill by its folder, so the name must be the folder name.
    assert header["name"] == SKILL.parent.name
    assert header["description"]


def test_tool_version_is_the_same_in_both_places():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    found = re.search(r'^version = "([^"]+)"$', text, flags=re.MULTILINE)
    assert found, "no version line in pyproject.toml"
    assert found.group(1) == setupcheck.__version__


def test_skill_does_not_need_a_newer_tool_than_this_one():
    text = SKILL.read_text(encoding="utf-8")
    found = re.search(r"must show `(\d+\.\d+\.\d+)` or newer", text)
    assert found, "SKILL.md no longer names the tool version it needs"
    assert _numbers(found.group(1)) <= _numbers(setupcheck.__version__)
