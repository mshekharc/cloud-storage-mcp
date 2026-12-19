# Privacy Policy

_Last updated: 2026-12-19_

cloud-storage-mcp is an open-source tool that runs entirely on your own computer. It has no server
and no backend, and it does not collect, store or share any data with the author or anyone else.

## What it accesses
- When you connect Google Drive, Box, OneDrive or MEGA, the tool asks for your permission through
  that provider's own sign-in page. It then reads, uploads, downloads or deletes files **only when
  you ask it to**.
- File contents and metadata travel directly between your computer and the provider
  (for Google Drive: `googleapis.com`). Nothing passes through any other server.

## What it stores
- Access and refresh tokens and settings are kept only on your computer, under
  `~/.config/cloud-storage-mcp/`. Delete that folder to remove them.
- No analytics, telemetry or crash reporting are included.

## Google user data
Use of information received from Google APIs follows the
[Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy),
including the Limited Use requirements. Google user data is used only to perform the file
operations you request, and is never transferred to third parties, used for advertising, or used
to train AI models.

## Revoking access
You can revoke access at any time at <https://myaccount.google.com/permissions> (Google) or in the
equivalent page of the other providers.

## Contact
Open an issue at <https://github.com/mshekharc/cloud-storage-mcp/issues>.
