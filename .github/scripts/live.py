"""Checks what the plugins depend on outside this repository.

- Each remote MCP server answers an unauthenticated `initialize` with 401 and a
  pointer to its OAuth metadata, and its authorization server offers what
  Claude and ChatGPT need to sign a user in: authorization and token endpoints,
  PKCE with S256, and dynamic client registration or client ID metadata
  documents.
- Every URL in the manifests and every link in the READMEs and CHANGELOG.md loads.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from common import CHANGELOG, MARKETPLACE, ROOT, fail, load_json, ok, plugins, rel

USER_AGENT = "plugin-ci-live-check/1.0"
INITIALIZE = json.dumps({
    "jsonrpc": "2.0", "id": 1, "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {},
               "clientInfo": {"name": "ci-live-check", "version": "1.0"}},
}).encode()
URL = re.compile(r"https?://[^\s<>()\[\]`'\"]+")


def check() -> None:
    servers = set()
    for plugin in plugins():
        for path in (plugin.claude_mcp, plugin.agent_mcp):
            config = load_json(path) if path.exists() else {}
            servers |= {s["url"] for s in ((config or {}).get("mcpServers") or {}).values() if "url" in s}
    for url in sorted(servers):
        check_mcp_server(url)

    links = listed_links()
    for url in sorted(links.keys() - servers):  # an MCP endpoint is not a web page
        status = request(url)[0]
        if 200 <= status < 300:
            ok(f"{status} {url}")
        elif status == 429:
            print(f"  ! 429 {url} (rate limited, not counted as broken)")
        else:
            fail(f"{url} returned {status or 'no response'}", links[url])


def request(url: str, method: str = "GET", body: bytes | None = None, headers: dict | None = None):
    """(status, headers, body); status 0 means no response. Retries timeouts, 429 and 5xx."""
    for attempt in range(3):
        req = urllib.request.Request(url, body, {"User-Agent": USER_AGENT, **(headers or {})}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as e:
            status, resp_headers, data = e.code, e.headers, e.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            status, resp_headers, data = 0, {}, b""
        if status not in (0, 429) and status < 500:
            break
        time.sleep(2 * (attempt + 1))
    return status, resp_headers, data


def get_json(url: str):
    status, _, data = request(url, headers={"Accept": "application/json"})
    try:
        return json.loads(data) if status == 200 else None
    except json.JSONDecodeError:
        return None


def check_mcp_server(url: str) -> None:
    status, headers, _ = request(url, "POST", INITIALIZE, {
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    if status != 401:
        fail(f"MCP {url}: expected 401 to an unauthenticated initialize, got {status or 'no response'}")
        return
    pointer = re.search(r'resource_metadata="([^"]+)"', headers.get("WWW-Authenticate", ""))
    if not pointer:
        fail(f"MCP {url}: the 401 has no resource_metadata, so clients cannot find where to sign in")
        return
    resource = get_json(pointer.group(1)) or {}
    if resource.get("resource", "").rstrip("/") != url.rstrip("/"):
        fail(f"MCP {url}: {pointer.group(1)} describes {resource.get('resource')!r}")
    issuers = resource.get("authorization_servers") or []
    if not issuers:
        fail(f"MCP {url}: {pointer.group(1)} names no authorization server")
        return

    issuer = urllib.parse.urlsplit(issuers[0])
    meta = (get_json(f"{issuer.scheme}://{issuer.netloc}/.well-known/oauth-authorization-server"
                     f"{issuer.path.rstrip('/')}")  # RFC 8414
            or get_json(f"{issuers[0].rstrip('/')}/.well-known/openid-configuration") or {})
    missing = [f for f in ("authorization_endpoint", "token_endpoint")
               if not str(meta.get(f, "")).startswith("https://")]
    if "S256" not in (meta.get("code_challenge_methods_supported") or []):
        missing.append("PKCE with S256")
    if not meta.get("registration_endpoint") and meta.get("client_id_metadata_document_supported") is not True:
        missing.append("client registration (dynamic, or client ID metadata documents)")
    if missing:
        fail(f"MCP {url}: authorization server {issuers[0]} lacks {', '.join(missing)}")
    else:
        ok(f"MCP {url}: 401 with OAuth discovery, PKCE and client registration via {issuers[0]}")


def listed_links() -> dict:
    """Each URL in the manifests, READMEs and CHANGELOG.md, with the first file it is in."""
    files = [MARKETPLACE, ROOT / "README.md", CHANGELOG]
    for plugin in plugins():
        files += [plugin.claude_manifest, plugin.agent_manifest, plugin.dir / "README.md"]
    links = {}
    for path in files:
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".json":  # skip "$schema", an identifier rather than a page to visit
            text = re.sub(r'"\$schema"\s*:\s*"[^"]*"', "", text)
        for url in URL.findall(text):
            links.setdefault(url.rstrip(".,;:"), path)
    return links
