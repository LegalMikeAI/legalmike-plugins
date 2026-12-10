"""Validates the plugins with each client's own tools.

claude  `claude plugin validate`, the checks Anthropic's plugin directory starts with.
codex   Installs each plugin with the Codex CLI and checks what it loaded. Codex
        does not fail an install it only partly understands: with a broken
        plugin.json it uses another manifest, and it drops an mcp.json server it
        does not accept, both with exit code 0. So this compares what Codex
        loaded with the files instead of trusting the exit code.
"""
from __future__ import annotations

import json
import os
import tempfile

from common import MARKETPLACE, ROOT, fail, load_json, ok, plugins, rel, run


def claude() -> None:
    print(run(["claude", "--version"]).strip())
    run(["claude", "plugin", "validate", "--strict", "."], cwd=ROOT, echo=True)
    for plugin in plugins():
        run(["claude", "plugin", "validate", "--strict", "--profile", "directory", rel(plugin.dir)],
            cwd=ROOT, echo=True)


def codex() -> None:
    market = (load_json(MARKETPLACE) or {}).get("name")
    with tempfile.TemporaryDirectory() as home:  # a throwaway CODEX_HOME: your own config stays untouched
        def cx(*args: str) -> str:
            return run(["codex", *args], cwd=home, env={**os.environ, "CODEX_HOME": home})

        print(cx("--version").strip())
        cx("plugin", "marketplace", "add", str(ROOT))
        for plugin in plugins():
            manifest = load_json(plugin.agent_manifest)
            if manifest is None:
                continue
            plugin_id = f"{plugin.name}@{market}"
            cx("plugin", "add", plugin_id)

            installed = {p["pluginId"]: p for p in json.loads(cx("plugin", "list", "--json"))["installed"]}
            version = installed.get(plugin_id, {}).get("version")
            if version == manifest.get("version"):
                ok(f"{plugin_id} installed, version {version}")
            else:
                fail(f"Codex installed version {version!r}, plugin.json says {manifest.get('version')!r}",
                     plugin.agent_manifest)

            loaded = {s["name"]: s.get("transport") or {} for s in json.loads(cx("mcp", "list", "--json"))}
            for name, server in ((load_json(plugin.agent_mcp) or {}).get("mcpServers") or {}).items():
                transport = loaded.get(name, {})
                if transport.get("type") == "streamable_http" and transport.get("url") == server.get("url"):
                    ok(f"MCP server {name} loaded ({server['url']})")
                elif "url" in server:
                    fail(f"Codex did not load MCP server {name!r}: it drops a server it does not "
                         "accept without an error", plugin.agent_mcp)
