# Changelog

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
