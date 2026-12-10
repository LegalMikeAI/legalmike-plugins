# Changelog

Each release of the `legalmike` plugin. The version is set in both
`plugins/legalmike/.claude-plugin/plugin.json` (Claude) and
`plugins/legalmike/plugin.json` (ChatGPT and Codex), and must go up whenever
anything in `plugins/legalmike/` changes: Claude Code keeps users on their
cached copy until the version changes.

## [0.2.0]

- The `legal-research` and `check-citations` skills answer in the language the
  user asks for, otherwise the language they write in: Dutch by default,
  English when the user writes or asks in English. Quoted statutory and
  judicial text stays in Dutch.
- `check-citations`: a reference LegalMike cannot find is now **Niet gevonden**
  (**Not found**) instead of **Bestaat niet**, because a source missing from
  the index is not proof that it does not exist.
- Claude manifest: add `icon` for the Claude plugin directory.
- READMEs: one-step Claude Code install, Codex CLI install, ChatGPT is live.

## [0.1.0]

- First release: the LegalMike MCP server (`legalmike_reason`,
  `legalmike_search`, `legalmike_document`) and the `legal-research` and
  `check-citations` skills.
