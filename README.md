# cloud-storage-mcp

One MCP server and Claude-powered CLI to manage **Mega.nz**, **Box**, **OneDrive**, and **Google Drive** — all from a single install.

## Install

```bash
pip install cloud-storage-mcp
```

## Supported Providers

| Provider | Status |
|---|---|
| Mega.nz | ✅ Full support |
| Box | ✅ Full support |
| OneDrive | ✅ Full support |
| Google Drive | ✅ Full support (new) |

## Setup

Credentials are stored locally at `~/.config/cloud-storage-mcp/config` (mode 600) and are never included in the package.

On first use, you'll be prompted for each provider's credentials. Or set env vars:

```bash
# Mega.nz
export MEGA_EMAIL=your@email.com
export MEGA_PASSWORD=yourpassword

# Box — create app at https://developer.box.com
export BOX_CLIENT_ID=...
export BOX_CLIENT_SECRET=...
export BOX_ACCESS_TOKEN=...

# OneDrive — register app at https://portal.azure.com
export ONEDRIVE_CLIENT_ID=...
export ONEDRIVE_CLIENT_SECRET=...
export ONEDRIVE_TENANT_ID=common   # or your Azure tenant ID

# Google Drive — OAuth client (Desktop app) at https://console.cloud.google.com/apis/credentials,
# with the Google Drive API enabled. First use opens a browser for consent.
export GDRIVE_CLIENT_ID=...apps.googleusercontent.com
export GDRIVE_CLIENT_SECRET=...
# or, for servers/CI: a service-account key (it sees only files shared with it)
# export GDRIVE_SERVICE_ACCOUNT_FILE=/path/to/key.json

# Claude API (CLI only)
export ANTHROPIC_API_KEY=sk-ant-...
```

## Usage

### CLI

```bash
cloud-storage
# or pre-select a provider
cloud-storage --provider mega
```

Example prompts:
- `show storage usage on box`
- `list all files on onedrive`
- `search for invoices on mega`
- `upload /home/user/report.pdf to box`
- `create a folder called Backups on onedrive`
- `download photo.jpg from mega to /tmp`
- `list Backups/2026 on google drive`

### MCP Server

```bash
cloud-storage-mcp
```

Add to Claude Code (`~/.claude/settings.json`):

```json
{
  "mcpServers": {
    "cloud-storage": {
      "command": "cloud-storage-mcp",
      "env": {
        "MEGA_EMAIL": "your@email.com",
        "MEGA_PASSWORD": "yourpassword",
        "BOX_CLIENT_ID": "...",
        "BOX_CLIENT_SECRET": "...",
        "BOX_ACCESS_TOKEN": "...",
        "ONEDRIVE_CLIENT_ID": "...",
        "ONEDRIVE_CLIENT_SECRET": "...",
        "GDRIVE_CLIENT_ID": "...",
        "GDRIVE_CLIENT_SECRET": "..."
      }
    }
  }
}
```

## Available MCP Tools

| Tool | Description |
|---|---|
| `storage_info` | Get storage usage and quota |
| `storage_list` | List files and folders |
| `storage_search` | Search by name |
| `storage_upload` | Upload a local file |
| `storage_download` | Download a file |
| `storage_create_folder` | Create a folder |
| `storage_delete` | Delete a file or folder |

All tools take a `provider` parameter: `"mega"`, `"box"`, `"onedrive"`, or `"gdrive"`.

### Google Drive notes

- **Paths:** folders can be nested (`Backups/2026`). Drive allows several items with the same name; an ambiguous name returns an error listing the IDs, and you can pass `id:<fileId>` instead of a name.
- **Google Docs, Sheets, Slides and Drawings** are exported on download as `.docx`, `.xlsx`, `.pptx` and `.pdf`. Forms and other native types cannot be downloaded.
- **Delete** moves the item to the Drive trash (recoverable for 30 days); it does not delete permanently.
- **Uploads** are resumable in 8 MiB chunks; shared drives are supported.
- **Token:** the OAuth token is cached at `~/.config/cloud-storage-mcp/gdrive_token.json` (mode 600). Delete it to sign out. The default scope is full Drive access, which is needed to list and search existing files.

## License

MIT
