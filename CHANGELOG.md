# Changelog

## [0.3.0] - 2026-12-19
### Added
- **Opt-in post-quantum client-side encryption** for every provider, built on the official `age` tool (v1.3.0 or newer) and its native hybrid **ML-KEM-768 + X25519** recipients.
  - Enable it per call (`encrypt` on `storage_upload` / `storage_download`), with `CLOUD_STORAGE_PQ=1`, or with `[pq] enabled = true` in the config.
  - Downloads are decrypted only after every chunk is authenticated, and they work by name, nested path or `id:<fileId>`.
  - Without a usable identity, the ciphertext is kept unchanged.
- `cloud-storage keygen [--passphrase]`: creates a local key pair in `~/.config/cloud-storage-mcp/pq/` (0700/0600, or an owner-only ACL on Windows). Transfers of files inside the key directory are refused.
- `pq` extra (`pywin32` on Windows); `docs/PQ_ENCRYPTION.md` with the design and the threat model.
- `tests/test_pq.py`: round-trips, tamper/truncate/wrong-key rejection, interop with the `age` CLI in both directions, key-file protection, and config precedence. CI installs age v1.4.0, pinned by SHA-256.
- **Google Drive provider** (`provider="gdrive"`), using the official Drive API v3 client. It supports OAuth for installed (Desktop) apps, with a cached and auto-refreshed token, and service-account keys.
  - Nested folder paths, `id:<fileId>` addressing, and a clear error for ambiguous names.
  - Paginated listing, name search, resumable chunked uploads, and streamed downloads.
  - Export of Google Docs, Sheets, Slides and Drawings to `.docx`, `.xlsx`, `.pptx` and `.pdf`.
  - Shared-drive support. Delete moves items to the trash.
- `GDRIVE_CLIENT_ID`, `GDRIVE_CLIENT_SECRET` and `GDRIVE_SERVICE_ACCOUNT_FILE` settings, an interactive setup prompt, and `tests/test_gdrive.py` (17 offline tests against a mocked Drive service).
- `scripts/gdrive_smoke.py`: an optional live round-trip check against a real Drive account (not run in CI).
### Changed
- The `provider` enum of every tool now includes `gdrive`.
- `storage_upload` and `storage_download` take an optional `encrypt` boolean. With PQ off, behaviour is byte-identical to 0.2.0.
- `cloud-storage` is now a command group: running it with no subcommand still starts the chat, and `cloud-storage keygen` is new.
- New dependencies: `google-api-python-client`, `google-auth`, `google-auth-oauthlib`.

## [0.2.0] - 2026-12-16
### Fixed
- Mega search now works: it was iterating the single `(handle, node)` tuple `Mega.find()` returns and failed on every call. It now does a case-insensitive substring match over all file and folder names, excluding trash.
- Mega download now passes the `(handle, node)` tuple `Mega.download()` expects (it was passing the bare handle and failed), and returns the path built from the node's real name.
- MCP server works with the mcp 2.x SDK. A fresh install pulled in mcp 2.3.0, which removed the low-level `Server.list_tools()` / `Server.call_tool()` decorators, so `cloud-storage-mcp` failed at import with `AttributeError: 'Server' object has no attribute 'list_tools'`
### Changed
- `mcp_server.py` ported to `mcp.server.mcpserver.MCPServer` with `@mcp.tool()`. All seven tool names, their parameters (including the `provider` enum), descriptions and the indented-JSON text results are unchanged; failures inside a tool are still returned as `{"error": "..."}`. Stdio transport and the `cloud-storage-mcp` entry point are unchanged
- Calls that omit a required argument or pass a provider outside `mega`/`box`/`onedrive` are now rejected by the SDK's argument validation (an `isError` tool result) instead of returning `{"error": "..."}`
- Dependency is now `mcp>=2.3,<3` (was `mcp>=1.27.0`)
- Licence metadata uses an SPDX expression (`license = "MIT"` with `license-files`), replacing the deprecated table form and licence classifier; build now needs setuptools>=77
### Added
- pytest suite (`tests/`) covering server import, tool listing, tool schemas, every tool against the Mega provider with its client mocked, routing to Box and OneDrive, and Box/OneDrive provider code against mocked SDK clients; `test` optional dependency
- GitHub Actions test workflow running pytest on Python 3.11, 3.12 and 3.13
- `LICENSE` (MIT) and `THIRD_PARTY_NOTICES.md` (Apache-2.0 attribution for the vendored mega.py in `_mega/`), both shipped in the package metadata

## [0.1.0] - 2026-06-03
### Added
- Initial release
- MCP server with 7 unified tools across all providers (`storage_info`, `storage_list`, `storage_search`, `storage_upload`, `storage_download`, `storage_create_folder`, `storage_delete`)
- Mega.nz provider — full implementation with re-auth on session expiry
- Box provider — full implementation via `boxsdk`
- OneDrive provider — full implementation via `O365` + Microsoft Graph
- Provider registry with lazy loading and instance caching
- Multi-provider credential store at `~/.config/cloud-storage-mcp/config` (mode 600)
- Streaming Claude-powered CLI with `--provider` pre-selection
- `py.typed` marker for PEP 561 type-checking support
