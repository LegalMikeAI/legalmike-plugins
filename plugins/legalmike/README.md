# LegalMike plugin

Make your case. From legal question to your advice, with the sources to back it, in Claude or ChatGPT.

The plugin connects to the LegalMike service at `https://mcp.legalmike.ai/mcp`
(sign-in with a LegalMike account) and adds two skills: `legal-research`, which
researches a question and presents the answer with every source linked, and
`check-citations`, which checks the citations and claims in a draft against
the sources. Answers are legal research for review by a qualified lawyer, not
legal advice.

Install in Claude Code (2.1.275 or later):

```
/plugin install legalmike --marketplace LegalMikeAI/legalmike-plugins
```

More: https://github.com/LegalMikeAI/legalmike-plugins · https://legalmike.ai
