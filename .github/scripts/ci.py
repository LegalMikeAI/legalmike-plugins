#!/usr/bin/env python3
"""CI checks for the plugins in this repository.

usage: python3 .github/scripts/ci.py <check> [--base GIT_REF]

  manifests  both manifests agree, OpenAI's listing rules, CHANGELOG.md; with
             --base, that the version went up if the plugin changed
  schemas    the Agent Plugins JSON schemas (needs pipx or uvx)
  claude     claude plugin validate (needs claude)
  codex      installs each plugin with Codex and checks what it loaded (needs codex)
  live       the MCP server's sign-in chain, and every listing URL and README link
  release    tags and releases each new version (needs claude and gh; CI runs it on main)
  all        every check but release, skipping one whose tool is not installed

Python 3.9 or later, standard library only.
"""
import sys

sys.dont_write_bytecode = True  # keeps __pycache__ out of the repository

import argparse  # noqa: E402
import shutil  # noqa: E402

import clients  # noqa: E402
import live  # noqa: E402
import manifests  # noqa: E402
import release  # noqa: E402
from common import CheckFailed, fail, problems  # noqa: E402

CHECKS = {  # name -> (run it, tools it needs: any one of them)
    "manifests": (lambda args: manifests.check(args.base), ()),
    "schemas": (lambda args: manifests.schemas(), ("pipx", "uvx")),
    "claude": (lambda args: clients.claude(), ("claude",)),
    "codex": (lambda args: clients.codex(), ("codex",)),
    "live": (lambda args: live.check(), ()),
    "release": (lambda args: release.release(), ("claude",)),
}


def main() -> int:
    parser = argparse.ArgumentParser(usage=argparse.SUPPRESS, description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("check", choices=[*CHECKS, "all"], help=argparse.SUPPRESS)
    parser.add_argument("--base", help="git ref to compare with for the version check")
    args = parser.parse_args()

    names = [n for n in CHECKS if n != "release"] if args.check == "all" else [args.check]
    for name in names:
        run_check, tools = CHECKS[name]
        if args.check == "all" and tools and not any(shutil.which(t) for t in tools):
            print(f"== {name}: skipped, needs {' or '.join(tools)}")
            continue
        print(f"== {name}")
        try:
            run_check(args)
        except CheckFailed as e:
            fail(str(e))

    if problems:
        print(f"\n✗ {len(problems)} problem(s) found.")
        return 1
    print("\n✔ All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
