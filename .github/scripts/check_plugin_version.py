"""Fail when the skill changed between two commits but the plugin version did not.

Claude Code gives an installed plugin a new skill text only when the version in
.claude-plugin/plugin.json changes. Without a new version, users keep the old text.

Use: python check_plugin_version.py <base commit> <head commit>
"""

import json
import subprocess
import sys

PLUGIN = ".claude-plugin/plugin.json"


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True)


def version_at(commit):
    shown = git("show", f"{commit}:{PLUGIN}")
    if shown.returncode != 0:
        return None
    return json.loads(shown.stdout).get("version")


def main(base, head):
    # A new branch has a base of only zeros, and a rewritten history can remove the base commit.
    if not base or set(base) == {"0"} or git("cat-file", "-e", f"{base}^{{commit}}").returncode != 0:
        print(f"No usable base commit ({base!r}); nothing to compare.")
        return 0

    changed = git("diff", "--name-only", base, head, "--", "skills")
    if changed.returncode != 0:
        print(changed.stderr.strip())
        return 2
    files = changed.stdout.split()
    if not files:
        print("No file under skills/ changed.")
        return 0

    before, after = version_at(base), version_at(head)
    if before is None:
        print(f"{PLUGIN} did not exist at the base commit.")
        return 0
    if before != after:
        print(f"skills/ changed and the plugin version changed from {before} to {after}.")
        return 0

    print(f"These files changed, but the plugin version is still {after}:")
    for name in files:
        print(f"  {name}")
    print(f"Raise \"version\" in {PLUGIN}, or installed users keep the old skill text.")
    return 1


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
