"""Tags and releases each plugin version that has no tag or GitHub release yet.

The tag is {name}--v{version}, made by `claude plugin tag`, which also checks
that plugin.json and the marketplace entry agree. The GitHub release takes its
notes from the version's section in CHANGELOG.md.

Each step is skipped when its result already exists, so a rerun finishes what
a failed run left half done (a tag without a release). Every push to main gets
its own CI run, so two runs can release at once: a step that fails because the
other run got there first counts as done.
"""
from __future__ import annotations

import os
import subprocess
from typing import Callable

from common import CHANGELOG, IN_CI, ROOT, CheckFailed, changelog_section, fail, load_json, ok, plugins, rel, run

# In CI the tag is signed off by the Actions bot; locally, by your own git identity.
BOT = {"GIT_COMMITTER_NAME": "github-actions[bot]",
       "GIT_COMMITTER_EMAIL": "41898282+github-actions[bot]@users.noreply.github.com"}


def release() -> None:
    env = {**os.environ, **(BOT if IN_CI else {})}
    for plugin in plugins():
        version = (load_json(plugin.claude_manifest) or {}).get("version")
        tag = f"{plugin.name}--v{version}"
        notes = changelog_section(str(version))
        if not notes:
            fail(f"no notes under '## [{version}]' to release {tag} with", CHANGELOG)
            continue

        def tag_exists() -> bool:
            return bool(run(["git", "ls-remote", "--tags", "origin", f"refs/tags/{tag}"], cwd=ROOT).strip())

        def release_exists() -> bool:
            return subprocess.run(["gh", "release", "view", tag], cwd=ROOT, capture_output=True).returncode == 0

        tagged = ensure(tag_exists, lambda: run(
            ["claude", "plugin", "tag", rel(plugin.dir), "--push"], cwd=ROOT, env=env, echo=True))
        released = ensure(release_exists, lambda: run(
            ["gh", "release", "create", tag, "--verify-tag", "--title", f"{plugin.name} {version}",
             "--notes", notes], cwd=ROOT, echo=True))
        if tagged or released:
            ok(f"released {tag}" if tagged else f"created the missing GitHub release for {tag}")
        else:
            ok(f"{tag} is already tagged and released")


def ensure(exists: Callable[[], bool], create: Callable[[], object]) -> bool:
    """Creates something unless it exists; True if this run created it."""
    if exists():
        return False
    try:
        create()
    except CheckFailed:
        if not exists():
            raise
        return False  # another run made it first
    return True
