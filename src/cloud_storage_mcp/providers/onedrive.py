import os
from O365 import Account, FileSystemTokenBackend
from tenacity import retry, wait_exponential, retry_if_exception_type, stop_after_attempt
from .base import StorageProvider

_TRANSIENT = (ConnectionError, TimeoutError, OSError)
_TOKEN_PATH = os.path.expanduser("~/.config/cloud-storage-mcp")


class OneDriveProvider(StorageProvider):

    def __init__(self, client_id: str, client_secret: str, tenant_id: str = "common"):
        self._credentials = (client_id, client_secret)
        self._tenant_id = tenant_id
        self._account = None
        self._storage = None

    def _get_storage(self):
        if self._storage is None:
            token_backend = FileSystemTokenBackend(
                token_path=_TOKEN_PATH,
                token_filename="onedrive_token.txt",
            )
            self._account = Account(
                self._credentials,
                tenant_id=self._tenant_id,
                token_backend=token_backend,
            )
            if not self._account.is_authenticated:
                # Device flow — prints a URL and code for the user to authenticate
                self._account.authenticate(
                    scopes=["onedrive_all"],
                )
            self._storage = self._account.storage()
        return self._storage

    def _get_drive(self):
        return self._get_storage().get_default_drive()

    def _find_item(self, name: str):
        drive = self._get_drive()
        root = drive.get_root_folder()
        for item in root.get_items():
            if item.name == name:
                return item
        return None

    @retry(wait=wait_exponential(multiplier=1, min=2, max=10),
           retry=retry_if_exception_type(_TRANSIENT),
           stop=stop_after_attempt(3))
    def get_storage_info(self) -> dict:
        drive = self._get_drive()
        quota = drive.get_quota()
        return {
            "used_bytes": quota.used or 0,
            "total_bytes": quota.total or 0,
            "quota_bytes": quota.total or 0,
        }

    def list_files(self, folder_path: str | None = None) -> list[dict]:
        drive = self._get_drive()
        if folder_path:
            item = self._find_item(folder_path)
            if not item:
                raise ValueError(f"Folder not found: {folder_path}")
            folder = drive.get_item(item.object_id)
            items = folder.get_items()
        else:
            items = drive.get_root_folder().get_items()
        return [
            {
                "id": item.object_id,
                "name": item.name,
                "type": "folder" if item.is_folder else "file",
                "size": item.size or 0,
            }
            for item in items
        ]

    def search_files(self, query: str) -> list[dict]:
        drive = self._get_drive()
        results = drive.search(query, limit=50)
        return [
            {
                "id": item.object_id,
                "name": item.name,
                "type": "folder" if item.is_folder else "file",
                "size": item.size or 0,
            }
            for item in results
        ]

    @retry(wait=wait_exponential(multiplier=1, min=2, max=10),
           retry=retry_if_exception_type(_TRANSIENT),
           stop=stop_after_attempt(3))
    def upload_file(self, local_path: str, remote_folder: str | None = None) -> dict:
        drive = self._get_drive()
        if not os.path.exists(local_path):
            raise FileNotFoundError(f"Local file not found: {local_path}")
        if remote_folder:
            item = self._find_item(remote_folder)
            if not item:
                raise ValueError(f"Remote folder not found: {remote_folder}")
            folder = drive.get_item(item.object_id)
        else:
            folder = drive.get_root_folder()
        uploaded = folder.upload_file(local_path)
        return {"name": os.path.basename(local_path), "link": uploaded.web_url or ""}

    def download_file(self, file_name: str, local_dest: str = ".") -> str:
        drive = self._get_drive()
        item = self._find_item(file_name)
        if not item:
            raise FileNotFoundError(f"File not found on OneDrive: {file_name}")
        dest_path = os.path.join(local_dest, file_name)
        drive.get_item(item.object_id).download(to_path=local_dest)
        return dest_path

    def create_folder(self, folder_name: str, parent_folder: str | None = None) -> dict:
        drive = self._get_drive()
        if parent_folder:
            parent = self._find_item(parent_folder)
            if not parent:
                raise ValueError(f"Parent folder not found: {parent_folder}")
            parent_item = drive.get_item(parent.object_id)
        else:
            parent_item = drive.get_root_folder()
        new_folder = parent_item.mkdir(folder_name)
        return {"name": new_folder.name, "id": new_folder.object_id}

    def delete_node(self, file_name: str) -> bool:
        drive = self._get_drive()
        item = self._find_item(file_name)
        if not item:
            raise FileNotFoundError(f"Not found: {file_name}")
        drive.get_item(item.object_id).delete()
        return True
