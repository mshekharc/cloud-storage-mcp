# cloud-storage-mcp

Unified MCP server + CLI for Mega.nz, Box, and OneDrive. Published on PyPI
(`pip install cloud-storage-mcp`). Public repo.

## Billing rule (important)
Owner is on claude.ai Pro (OAuth) — prefer OAuth passthrough; any Anthropic API key
bills separately and must not become the default path.

## Notes
- Credentials: env vars → `.env` (gitignored) → interactive prompts. `.env.example`
  documents the variable names with placeholders only.
- WSL Ubuntu, Python 3.12, per-project `.venv`.
