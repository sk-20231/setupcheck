"""Shell commands that prepare the clean machine.

Two groups:

* ``BASELINE`` makes a plain Ubuntu container look like a fresh developer machine:
  git, curl, an SSH client, sudo, a C compiler and make. Nothing that belongs to one programming language.
* ``resolve_use`` turns a short name such as ``node@22`` into the standard, official way to
  install that tool. A plan uses these for the requirements that a README names.

A failure in any of these commands is a problem of setupcheck or of the environment.
It is never counted against the README.
"""

from __future__ import annotations

import re

# GitHub's machines run in Azure. From there the standard Ubuntu package server is sometimes not
# reachable, or it answers one time and fails the next time. Azure has a copy of the same archive,
# so we use that copy whenever it is reachable. The packages are the same.
BASELINE = r"""
export DEBIAN_FRONTEND=noninteractive
reachable() { timeout 10 bash -c "exec 3<>/dev/tcp/$1/$2" 2>/dev/null; }
echo 'Acquire::Retries "3";' > /etc/apt/apt.conf.d/80retries
if reachable azure.archive.ubuntu.com 80 && [ -f /etc/apt/sources.list.d/ubuntu.sources ]; then
  echo "setupcheck: package source = azure.archive.ubuntu.com"
  sed -i -E 's#http://(archive|security)\.ubuntu\.com/ubuntu#http://azure.archive.ubuntu.com/ubuntu#g' \
    /etc/apt/sources.list.d/ubuntu.sources
fi
apt-get update &&
apt-get install -y --no-install-recommends ca-certificates curl git openssh-client sudo build-essential &&
# A person answers "Y" when apt asks for confirmation. This setting does the same.
echo 'APT::Get::Assume-Yes "true";' > /etc/apt/apt.conf.d/90assume-yes
""".strip()

_NODE = (
    "curl -fsSL https://deb.nodesource.com/setup_{channel}.x | bash - "
    "&& apt-get install -y nodejs && node --version && npm --version"
)

_GO = r"""
want="{want}"
if [ "$want" = "go.mod" ]; then want="$(sed -n 's/^go //p' go.mod | head -1)"; fi
file="$(curl -fsSL 'https://go.dev/dl/?mode=json&include=all' \
  | grep -o "\"go${{want//./\\.}}[0-9.]*\.linux-amd64\.tar\.gz\"" | grep -v -E 'rc|beta' | head -1 | tr -d '"')"
echo "setupcheck: Go download = ${{file:-none found}}"
test -n "$file" &&
curl -fsSL "https://go.dev/dl/$file" | tar -C /usr/local -xz &&
export PATH="/usr/local/go/bin:$HOME/go/bin:$PATH" &&
go version
""".strip()

_SIMPLE = {
    "python": "apt-get install -y --no-install-recommends python3 python3-pip python3-venv",
    "rust": (
        "curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y "
        '&& . "$HOME/.cargo/env" && rustc --version'
    ),
    "uv": 'curl -LsSf https://astral.sh/uv/install.sh | sh && export PATH="$HOME/.local/bin:$PATH" && uv --version',
    "pnpm": "npm install -g pnpm && pnpm --version",
    "node-lts": _NODE.format(channel="lts"),
}

_VERSION = re.compile(r"^[0-9]+(\.[0-9]+)*$")


def known_names() -> list[str]:
    """The names that a plan can write after ``use:``."""
    return sorted([*_SIMPLE, "node@<major>", "dotnet@<channel>", "go@<version>", "go@go.mod", "apt:<package ...>"])


def resolve_use(name: str) -> str:
    """Return the shell command for a ``use:`` name. Raise ``ValueError`` for an unknown name."""
    name = name.strip()
    if name in _SIMPLE:
        return _SIMPLE[name]

    if name.startswith("apt:"):
        packages = name[4:].split()
        if not packages or not all(re.fullmatch(r"[a-z0-9][a-z0-9.+-]*", p) for p in packages):
            raise ValueError(f"'{name}': write 'apt:' followed by one or more package names")
        return "apt-get install -y --no-install-recommends " + " ".join(packages)

    tool, _, version = name.partition("@")
    if tool == "node" and version.isdigit():
        return _NODE.format(channel=version)
    if tool == "dotnet" and _VERSION.match(version):
        return (
            "apt-get install -y --no-install-recommends libicu74 "
            f"&& curl -fsSL https://dot.net/v1/dotnet-install.sh | bash -s -- --channel {version} "
            '&& export DOTNET_ROOT="$HOME/.dotnet" && export PATH="$DOTNET_ROOT:$PATH" && dotnet --version'
        )
    if tool == "go" and (version == "go.mod" or _VERSION.match(version)):
        return _GO.format(want=version)

    raise ValueError(f"'{name}' is not a known tool. Known: {', '.join(known_names())}")
