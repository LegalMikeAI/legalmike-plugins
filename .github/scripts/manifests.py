"""Checks the manifests against each other and against OpenAI's listing rules.

Claude reads .claude-plugin/plugin.json and .mcp.json. ChatGPT and Codex read
plugin.json and mcp.json (Agent Plugins 1.0.0). Each client ignores the other's
files, so only this check keeps them in step.
"""
from __future__ import annotations

import json
import re
import shutil
import struct
import subprocess

from common import (CHANGELOG, MARKETPLACE, ROOT, CheckFailed, Plugin, changelog_section,
                    fail, load_json, ok, plugins, problems, rel, run)

# Fields both manifests carry. They must say the same thing.
SHARED_FIELDS = ("name", "version", "description", "author",
                 "homepage", "repository", "license", "keywords")

# OpenAI's rules for extensions["com.openai"], from
# https://developers.openai.com/plugins/deploy/submission
REQUIRED_TEXT = {  # field -> most characters (None: no limit)
    "interface.displayName": 30,
    "interface.shortDescription": 30,
    "interface.longDescription": 4000,
    "interface.developerName": 80,
    "interface.category": None,
}
# Required for an MCP app's review, at most 1024 characters each.
REQUIRED_URLS = ("interface.websiteURL", "interface.supportURL",
                 "interface.privacyPolicyURL", "interface.termsOfServiceURL")
OPTIONAL_LISTS = {  # field -> (most entries, most characters per entry); a single string counts as one
    "interface.capabilities": (20, 120),
    "interface.defaultPrompt": (3, 128),
}
TEST_CASES = {  # kind -> (exact number, required fields)
    "positive": (5, ("description", "prompt", "tools_triggered", "expected_behavior")),
    "negative": (3, ("description", "prompt")),
}
TRANSLATIONS = {"subtitle": 30, "description": 4000}
ICONS = ("interface.logo", "interface.composerIcon")

CHECK_JSONSCHEMA = "check-jsonschema==0.40.0"
SCHEMAS = {
    "plugin.json": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
    "mcp.json": "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json",
}


def check(base: str | None = None) -> None:
    for plugin in plugins():
        before = len(problems)
        claude = load_json(plugin.claude_manifest)
        if claude is None:
            continue
        version = str(claude.get("version"))
        if claude.get("name") != plugin.name:
            fail(f"name is {claude.get('name')!r}, marketplace.json lists {plugin.name!r}", plugin.claude_manifest)
        if plugin.entry.get("version", version) != version:
            fail(f"version {plugin.entry['version']!r} differs from plugin.json's {version!r}", MARKETPLACE)
        if not re.fullmatch(r"\d+\.\d+\.\d+", version):
            fail(f"version must be MAJOR.MINOR.PATCH, got {version!r}", plugin.claude_manifest)
        if not changelog_section(version):  # release.py needs these notes after the merge
            fail(f"has no notes under '## [{version}]' for the current version", CHANGELOG)

        check_agent_manifest(plugin, claude)
        check_mcp_urls(plugin)
        check_skill_names(plugin)
        check_license(plugin)
        if base:
            check_version_bump(plugin, version, base)
        if len(problems) == before:
            ok(f"{plugin.name} {version}: manifests agree, OpenAI listing within limits"
               + (f", version raised since {base[:12]}" if base else ""))


def check_agent_manifest(plugin: Plugin, claude: dict) -> None:
    """Every plugin here is listed in ChatGPT as well as Claude. Codex would install one
    without its listing, so only this check notices when the listing goes missing."""
    if not plugin.agent_manifest.exists():
        fail("is missing; ChatGPT and Codex read the plugin from this file", plugin.agent_manifest)
        return
    agent = load_json(plugin.agent_manifest)
    if agent is None:
        return
    for name in SHARED_FIELDS:
        if agent.get(name) != claude.get(name):
            fail(f"{name} is {agent.get(name)!r} here but {claude.get(name)!r} in "
                 ".claude-plugin/plugin.json", plugin.agent_manifest)
    listing = (agent.get("extensions") or {}).get("com.openai")
    if not isinstance(listing, dict):
        fail('extensions["com.openai"] is missing; it holds the ChatGPT listing (icon, '
             "support and privacy URLs, review cases)", plugin.agent_manifest)
        return
    check_openai_listing(plugin, listing)


def check_openai_listing(plugin: Plugin, listing: dict) -> None:
    path = plugin.agent_manifest

    def get(name: str):
        value = listing
        for part in name.split("."):
            value = value.get(part) if isinstance(value, dict) else None
        return value

    def where(name: str) -> str:
        return f'extensions["com.openai"].{name}'

    for name, limit in REQUIRED_TEXT.items():
        value = get(name)
        if not isinstance(value, str) or not value.strip():
            fail(f"{where(name)} is required", path)
        elif limit and len(value) > limit:
            fail(f"{where(name)} is {len(value)} characters; OpenAI allows {limit}", path)
    for name in REQUIRED_URLS:
        url = str(get(name) or "")
        if not url.startswith("https://"):
            fail(f"{where(name)} must be an https:// URL", path)
        elif len(url) > 1024:
            fail(f"{where(name)} is {len(url)} characters; OpenAI allows 1024", path)
    for name, (most, limit) in OPTIONAL_LISTS.items():
        values = get(name)
        if values is None:
            continue
        if isinstance(values, str):
            values = [values]
        if not isinstance(values, list):
            fail(f"{where(name)} must be a string or a list of strings", path)
            continue
        if len(values) > most:
            fail(f"{where(name)} has {len(values)} entries; OpenAI uses at most {most}", path)
        for value in values:
            if not isinstance(value, str) or len(value) > limit:
                fail(f"{where(name)}: {str(value)[:40]!r}... is over {limit} characters", path)
    if get("review") is not None:
        for kind, (number, fields) in TEST_CASES.items():
            cases = get(f"review.test_cases.{kind}") or []
            if len(cases) != number:
                fail(f"{where('review.test_cases.' + kind)} has {len(cases)} cases; "
                     f"OpenAI's MCP review takes exactly {number}", path)
            for i, case in enumerate(cases):
                missing = [f for f in fields if not str(case.get(f) or "").strip()]
                if missing:
                    fail(f"{where('review.test_cases.' + kind)}[{i}] is missing {', '.join(missing)}", path)
    for locale, texts in (get("publication.translations") or {}).items():
        for name, limit in TRANSLATIONS.items():
            if len(texts.get(name) or "") > limit:
                fail(f"{where('publication.translations.' + locale + '.' + name)} is over {limit} characters", path)
    for name in ICONS:
        if get(name) is not None or name == "interface.logo":
            check_icon(plugin, where(name), get(name))


def check_icon(plugin: Plugin, name: str, value) -> None:
    path = plugin.agent_manifest
    image = (plugin.dir / str(value)).resolve()
    if not str(value).startswith("./") or plugin.dir not in image.parents or not image.is_file():
        fail(f"{name} must be a ./ path to a file inside the plugin, got {value!r}", path)
        return
    if image.stat().st_size > 5 * 1024 * 1024:
        fail(f"{name}: {value} is over OpenAI's 5 MiB", path)
    if image.suffix.lower() == ".png":  # OpenAI also takes JPEG, WebP and SVG; only PNG size is read here
        header = image.read_bytes()[:24]
        is_png = header[:8] == b"\x89PNG\r\n\x1a\n"
        width, height = struct.unpack(">II", header[16:24]) if is_png else (0, 0)
        if width != height or not 48 <= width <= 4096:
            fail(f"{name}: {value} is {width}x{height}; OpenAI needs a square image of 48 to 4096 pixels", path)


def check_mcp_urls(plugin: Plugin) -> None:
    """The two MCP files spell the type differently on purpose, but must name the same servers.
    With only one of them, one kind of client gets the skills but no server to call."""
    have_claude, have_agent = plugin.claude_mcp.exists(), plugin.agent_mcp.exists()
    if have_claude != have_agent:
        missing, client = (plugin.agent_mcp, "ChatGPT and Codex") if have_claude else (plugin.claude_mcp, "Claude")
        fail(f"is missing, so {client} would load the skills without an MCP server", missing)
        return
    if not have_claude:
        return
    claude, agent = load_json(plugin.claude_mcp), load_json(plugin.agent_mcp)
    if claude is None or agent is None:
        return
    claude_urls = {n: s.get("url") for n, s in (claude.get("mcpServers") or {}).items()}
    agent_urls = {n: s.get("url") for n, s in (agent.get("mcpServers") or {}).items()}
    if agent_urls != claude_urls:
        fail(f"servers {agent_urls} differ from .mcp.json's {claude_urls}", plugin.agent_mcp)


def check_skill_names(plugin: Plugin) -> None:
    """Agent Skills requires a skill's name to match its folder, and ChatGPT and Codex skip a
    skill that does not. Claude accepts it, so `claude plugin validate` does not catch this."""
    for skill in sorted(plugin.dir.glob("skills/*/SKILL.md")):
        m = re.search(r"\A---\s*\n.*?^name:\s*['\"]?([^'\"\s]+)", skill.read_text(encoding="utf-8"), re.M | re.S)
        if not m or m.group(1) != skill.parent.name:
            fail(f"name {m.group(1) if m else None!r} must match its folder {skill.parent.name!r}", skill)


def check_license(plugin: Plugin) -> None:
    license_file, root_license = plugin.dir / "LICENSE", ROOT / "LICENSE"
    if not license_file.is_file():
        fail("every plugin needs a LICENSE file", license_file)
    elif root_license.is_file() and license_file.read_bytes() != root_license.read_bytes():
        fail("differs from the LICENSE at the repository root", license_file)


def check_version_bump(plugin: Plugin, version: str, base: str) -> None:
    """Claude Code keeps users on their cached copy until the version goes up."""
    folder = rel(plugin.dir)
    changed = subprocess.run(["git", "diff", "--quiet", base, "--", folder], cwd=ROOT).returncode
    if changed == 0:
        return
    if changed != 1:
        raise CheckFailed(f"git diff against {base} failed; is the base commit fetched?")
    before = subprocess.run(["git", "show", f"{base}:{rel(plugin.claude_manifest)}"],
                            cwd=ROOT, capture_output=True, text=True)
    if before.returncode != 0:
        return  # a new plugin: nothing to compare with
    old = str(json.loads(before.stdout).get("version"))

    def parts(v: str) -> tuple:
        return tuple(int(x) for x in v.split(".")) if re.fullmatch(r"\d+\.\d+\.\d+", v) else ()

    if parts(version) <= parts(old):
        change = f"is still {version}" if version == old else f"went from {old} to {version}"
        fail(f"{folder}/ changed since {base[:12]} but the version {change}. Claude Code keeps "
             "users on their cached copy until it goes up: raise it in .claude-plugin/plugin.json "
             "and plugin.json, and add a CHANGELOG.md section.", plugin.claude_manifest)


def schemas() -> None:
    """Validates the Agent Plugins files against their JSON schemas with check-jsonschema."""
    if shutil.which("pipx"):
        runner = ["pipx", "run", "--spec", CHECK_JSONSCHEMA]
    elif shutil.which("uvx"):
        runner = ["uvx", "--from", CHECK_JSONSCHEMA]
    else:
        raise CheckFailed("needs pipx or uvx to run check-jsonschema")
    for plugin in plugins():
        for name, schema in SCHEMAS.items():
            file = plugin.dir / name
            if file.exists():
                try:
                    run([*runner, "check-jsonschema", "--schemafile", schema, rel(file)], cwd=ROOT, echo=True)
                except CheckFailed as e:
                    fail(str(e), file)
