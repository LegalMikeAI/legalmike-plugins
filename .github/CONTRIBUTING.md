# Working on the LegalMike plugin

## One plugin, two sets of files

| Client | Reads | Ignores |
|---|---|---|
| Claude (Claude Code, claude.ai, Cowork) | `.claude-plugin/plugin.json`, `.mcp.json` | `plugin.json`, `mcp.json` |
| ChatGPT and Codex (Agent Plugins 1.0.0) | `plugin.json`, `mcp.json` | `.claude-plugin/`, `.mcp.json` |

Keep both in step: the same name, version, description, keywords and MCP URL.
The MCP type is spelled differently on purpose: `http` for Claude,
`streamable-http` for Agent Plugins. Codex drops a server from `mcp.json`
without an error if it says `http`, carries a server-level `extensions` field,
or if the file's `$schema` is not 1.0.0.

## Releasing a change

1. Raise `version` in both `plugins/legalmike/.claude-plugin/plugin.json` and
   `plugins/legalmike/plugin.json`. Claude Code keeps users on their cached
   copy until the version goes up, so every change under `plugins/legalmike/`
   needs one; CI fails a pull request that forgets.
2. Add a `## [x.y.z]` section to `CHANGELOG.md`.
3. For ChatGPT, update `publication.release_notes` in `plugin.json`, then
   submit the new version to OpenAI.

When the change reaches `main`, CI tags it `legalmike--vx.y.z` and creates a
GitHub release with the changelog section as notes. If that run fails halfway,
rerun it: it skips what already exists and makes the rest.

## Checks

Every check is one command of `.github/scripts/ci.py` (Python 3.9+, standard
library only). CI runs the same commands: `ci.yml` on every pull request,
`live-checks.yml` daily.

| Check | What it checks |
|---|---|
| `manifests` | Both manifests and both MCP files exist and agree, the ChatGPT listing and OpenAI's limits, changelog notes; with `--base`, the version bump |
| `schemas` | The Agent Plugins JSON schemas, with `check-jsonschema` |
| `claude` | `claude plugin validate --strict`, also with the plugin directory's checks |
| `codex` | Installs the plugin with Codex and checks what it loaded |
| `live` | The MCP server's OAuth sign-in chain, and every listing URL and link |
| `release` | Tags and releases a new version (CI runs it on `main`) |

Run all of them but `release` from the repository root:

```bash
python3 .github/scripts/ci.py all --base origin/main
```

A check whose tool is not installed (`claude`, `codex`, `pipx` or `uvx`) is
skipped. The `codex` check uses a temporary `CODEX_HOME`, so it leaves your own
Codex setup alone.
