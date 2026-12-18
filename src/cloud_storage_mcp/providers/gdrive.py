"""Google Drive provider (Drive API v3 via google-api-python-client).

Authentication, in order:
1. A service-account key file (``GDRIVE_SERVICE_ACCOUNT_FILE``), for servers and CI.
2. OAuth for an installed (Desktop) app, using a client ID/secret. The first run opens a
   browser for consent; the token is cached at ``~/.config/cloud-storage-mcp/gdrive_token.json``
   (mode 600) and refreshed automatically.

Names and paths: Drive allows several items with the same name in one folder. A name
that matches more than one item raises an error listing the IDs; pass ``id:<fileId>``
instead of a name to pick one. Folder paths may be nested (``Backups/2026``).

Deleting moves the item to the Drive trash (recoverable for 30 days) rather than
deleting it permanently.
"""

import io
import mimetypes
import os
from pathlib import Path

from .base import StorageProvider

DEFAULT_SCOPES = ["https://www.googleapis.com/auth/drive"]
FOLDER_MIME = "application/vnd.google-apps.folder"
_TOKEN_FILE = Path.home() / ".config" / "cloud-storage-mcp" / "gdrive_token.json"
_FIELDS = "id, name, mimeType, size, webViewLink"
_RETRIES = 3
_CHUNK = 8 * 1024 * 1024

# Google Workspace documents have no binary content; they are exported instead.
EXPORTS = {
    "application/vnd.google-apps.document": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".docx"),
    "application/vnd.google-apps.spreadsheet": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
    "application/vnd.google-apps.presentation": (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation", ".pptx"),
    "application/vnd.google-apps.drawing": ("application/pdf", ".pdf"),
}


def _q(value: str) -> str:
    """Escape a value for use inside a single-quoted Drive query string."""
    return value.replace("\\", "\\\\").replace("'", "\\'")


def _item(f: dict) -> dict:
    is_folder = f.get("mimeType") == FOLDER_MIME
    return {
        "id": f["id"],
        "name": f["name"],
        "type": "folder" if is_folder else "file",
        "size": int(f.get("size") or 0),
    }


class GoogleDriveProvider(StorageProvider):

    def __init__(self, client_id: str | None = None, client_secret: str | None = None,
                 service_account_file: str | None = None, scopes: list[str] | None = None):
        self._client_id = client_id
        self._client_secret = client_secret
        self._service_account_file = service_account_file
        self._scopes = scopes or DEFAULT_SCOPES
        self._service = None

    # ── auth ────────────────────────────────────────────────────────────────
    def _credentials(self):
        if self._service_account_file:
            from google.oauth2 import service_account
            return service_account.Credentials.from_service_account_file(
                self._service_account_file, scopes=self._scopes)

        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials

        creds = None
        if _TOKEN_FILE.exists():
            creds = Credentials.from_authorized_user_file(str(_TOKEN_FILE), self._scopes)
        if creds and creds.valid:
            return creds
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not (self._client_id and self._client_secret):
                raise ValueError("Google Drive needs GDRIVE_CLIENT_ID and GDRIVE_CLIENT_SECRET "
                                 "(OAuth Desktop app) or GDRIVE_SERVICE_ACCOUNT_FILE")
            from google_auth_oauthlib.flow import InstalledAppFlow
            flow = InstalledAppFlow.from_client_config(
                {"installed": {
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "redirect_uris": ["http://localhost"],
                }},
                self._scopes,
            )
            creds = flow.run_local_server(port=0, open_browser=True)
        _TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        _TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        try:
            _TOKEN_FILE.chmod(0o600)
        except OSError:
            pass
        return creds

    def _svc(self):
        if self._service is None:
            from googleapiclient.discovery import build
            self._service = build("drive", "v3", credentials=self._credentials(),
                                  cache_discovery=False)
        return self._service

    # ── lookups ─────────────────────────────────────────────────────────────
    def _query(self, q: str, limit: int | None = None) -> list[dict]:
        files, token = [], None
        while True:
            page_size = min(1000, limit - len(files)) if limit else 1000
            resp = self._svc().files().list(
                q=q, pageSize=page_size, pageToken=token,
                fields=f"nextPageToken, files({_FIELDS})", orderBy="folder,name",
                supportsAllDrives=True, includeItemsFromAllDrives=True,
            ).execute(num_retries=_RETRIES)
            files.extend(resp.get("files", []))
            token = resp.get("nextPageToken")
            if not token or (limit and len(files) >= limit):
                return files[:limit] if limit else files

    def _get(self, file_id: str) -> dict:
        return self._svc().files().get(
            fileId=file_id, fields=_FIELDS, supportsAllDrives=True,
        ).execute(num_retries=_RETRIES)

    def _child(self, parent_id: str, name: str, folders_only: bool = False) -> dict | None:
        q = f"'{_q(parent_id)}' in parents and name = '{_q(name)}' and trashed = false"
        if folders_only:
            q += f" and mimeType = '{FOLDER_MIME}'"
        hits = self._query(q)
        if len(hits) > 1:
            ids = ", ".join(h["id"] for h in hits)
            raise ValueError(f"'{name}' is ambiguous ({len(hits)} items: {ids}); use id:<fileId>")
        return hits[0] if hits else None

    def _resolve(self, path: str, folders_only: bool = False) -> dict:
        """Resolve ``id:<fileId>``, a nested path from root, or a unique name anywhere."""
        if path.startswith("id:"):
            return self._get(path[3:])
        parts = [p for p in path.replace("\\", "/").split("/") if p]
        if not parts:
            return {"id": "root", "name": "My Drive", "mimeType": FOLDER_MIME}
        if len(parts) == 1:
            item = self._child("root", parts[0], folders_only)
            if item:
                return item
            q = f"name = '{_q(parts[0])}' and trashed = false"
            if folders_only:
                q += f" and mimeType = '{FOLDER_MIME}'"
            hits = self._query(q, limit=2)
            if len(hits) > 1:
                raise ValueError(f"'{parts[0]}' matches several items; give its path or id:<fileId>")
            if hits:
                return hits[0]
            raise FileNotFoundError(f"Not found on Google Drive: {path}")
        current = {"id": "root"}
        for i, part in enumerate(parts):
            last = i == len(parts) - 1
            current = self._child(current["id"], part, folders_only=not last or folders_only)
            if current is None:
                raise FileNotFoundError(f"Not found on Google Drive: {path}")
        return current

    # ── StorageProvider ─────────────────────────────────────────────────────
    def get_storage_info(self) -> dict:
        quota = self._svc().about().get(fields="storageQuota").execute(
            num_retries=_RETRIES)["storageQuota"]
        total = int(quota.get("limit") or 0)  # absent for unlimited plans
        return {"used_bytes": int(quota.get("usage") or 0), "total_bytes": total,
                "quota_bytes": total}

    def list_files(self, folder_path: str | None = None) -> list[dict]:
        folder = self._resolve(folder_path, folders_only=True) if folder_path else {"id": "root"}
        q = f"'{_q(folder['id'])}' in parents and trashed = false"
        return [_item(f) for f in self._query(q)]

    def search_files(self, query: str) -> list[dict]:
        q = f"name contains '{_q(query)}' and trashed = false"
        return [_item(f) for f in self._query(q, limit=50)]

    def upload_file(self, local_path: str, remote_folder: str | None = None) -> dict:
        if not os.path.exists(local_path):
            raise FileNotFoundError(f"Local file not found: {local_path}")
        from googleapiclient.http import MediaFileUpload

        parent = self._resolve(remote_folder, folders_only=True)["id"] if remote_folder else "root"
        name = os.path.basename(local_path)
        mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
        media = MediaFileUpload(local_path, mimetype=mime, chunksize=_CHUNK, resumable=True)
        created = self._svc().files().create(
            body={"name": name, "parents": [parent]}, media_body=media,
            fields=_FIELDS, supportsAllDrives=True,
        ).execute(num_retries=_RETRIES)
        return {"name": created["name"], "link": created.get("webViewLink", "")}

    def download_file(self, file_name: str, local_dest: str = ".") -> str:
        from googleapiclient.http import MediaIoBaseDownload

        f = self._resolve(file_name)
        mime = f.get("mimeType", "")
        if mime == FOLDER_MIME:
            raise IsADirectoryError(f"'{file_name}' is a folder; download files one at a time")
        name = f["name"]
        if mime in EXPORTS:
            export_mime, ext = EXPORTS[mime]
            request = self._svc().files().export_media(fileId=f["id"], mimeType=export_mime)
            if not name.lower().endswith(ext):
                name += ext
        elif mime.startswith("application/vnd.google-apps."):
            raise ValueError(f"'{file_name}' is a Google {mime.rsplit('.', 1)[-1]} and cannot be downloaded")
        else:
            request = self._svc().files().get_media(fileId=f["id"], supportsAllDrives=True)
        os.makedirs(local_dest, exist_ok=True)
        dest = os.path.join(local_dest, os.path.basename(name))
        with io.FileIO(dest, "wb") as fh:
            downloader = MediaIoBaseDownload(fh, request, chunksize=_CHUNK)
            done = False
            while not done:
                _, done = downloader.next_chunk(num_retries=_RETRIES)
        return dest

    def create_folder(self, folder_name: str, parent_folder: str | None = None) -> dict:
        parent = self._resolve(parent_folder, folders_only=True)["id"] if parent_folder else "root"
        created = self._svc().files().create(
            body={"name": folder_name, "mimeType": FOLDER_MIME, "parents": [parent]},
            fields="id, name", supportsAllDrives=True,
        ).execute(num_retries=_RETRIES)
        return {"name": created["name"], "id": created["id"]}

    def delete_node(self, file_name: str) -> bool:
        f = self._resolve(file_name)
        self._svc().files().update(
            fileId=f["id"], body={"trashed": True}, supportsAllDrives=True,
        ).execute(num_retries=_RETRIES)
        return True
