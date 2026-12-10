"""What every check needs: the plugins in this repository, reading JSON, running
commands, and reporting problems."""
from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MARKETPLACE = ROOT / ".claude-plugin" / "marketplace.json"
CHANGELOG = ROOT / "CHANGELOG.md"
IN_CI = os.environ.get("GITHUB_ACTIONS") == "true"

problems: list[str] = []


class CheckFailed(Exception):
    """Stops the current check; ci.py reports the message as a problem."""


def rel(path: Path) -> str:
    return os.path.relpath(path, ROOT)


def fail(message: str, path: Path | None = None) -> None:
    problems.append(f"{rel(path)}: {message}" if path else message)
    if IN_CI:  # shows up on the pull request, on the file
        print(f"::error file={rel(path)}::{message}" if path else f"::error::{message}")
    else:
        print(f"  ✗ {rel(path) + ': ' if path else ''}{message}")


def ok(message: str) -> None:
    print(f"  ✔ {message}")


def load_json(path: Path):
    """The parsed file, or None after reporting why it could not be read."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        fail("file is missing", path)
    except json.JSONDecodeError as e:
        fail(f"not valid JSON: {e}", path)
    return None


def run(cmd: list[str], echo: bool = False, **kwargs) -> str:
    """Runs a command and returns its output. A non-zero exit raises CheckFailed."""
    result = subprocess.run(cmd, capture_output=True, text=True, **kwargs)
    output = (result.stdout + result.stderr).strip()
    if echo and output:
        print(output)
    if result.returncode != 0:
        detail = "" if echo else f": {output[-800:]}"
        raise CheckFailed(f"`{' '.join(cmd)}` exited with {result.returncode}{detail}")
    return result.stdout


@dataclass
class Plugin:
    """A plugin folder in this repository, with its marketplace.json entry."""

    name: str
    dir: Path
    entry: dict = field(default_factory=dict)

    # Claude reads these two...
    @property
    def claude_manifest(self) -> Path:
        return self.dir / ".claude-plugin" / "plugin.json"

    @property
    def claude_mcp(self) -> Path:
        return self.dir / ".mcp.json"

    # ...ChatGPT and Codex read these two (Agent Plugins 1.0.0).
    @property
    def agent_manifest(self) -> Path:
        return self.dir / "plugin.json"

    @property
    def agent_mcp(self) -> Path:
        return self.dir / "mcp.json"


def plugins() -> list[Plugin]:
    """The plugins marketplace.json lists from this repository."""
    market = load_json(MARKETPLACE) or {}
    found = [Plugin(e.get("name", ""), (ROOT / e["source"]).resolve(), e)
             for e in market.get("plugins", []) if isinstance(e.get("source"), str)]
    if not found:
        raise CheckFailed(f"{rel(MARKETPLACE)} lists no plugin folder in this repository")
    return found


def changelog_section(version: str) -> str | None:
    """The notes under '## [version]' in CHANGELOG.md, or None if there is no such heading."""
    if not CHANGELOG.is_file():
        return None
    heading = rf"^## \[{re.escape(version)}\][ \t]*\n(.*?)(?=^## |\Z)"
    m = re.search(heading, CHANGELOG.read_text(encoding="utf-8"), re.M | re.S)
    return m.group(1).strip() if m else None
