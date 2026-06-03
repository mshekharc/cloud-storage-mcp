import os
from boxsdk import OAuth2, Client
from boxsdk.exception import BoxAPIException
from tenacity import retry, wait_exponential, retry_if_exception_type, stop_after_attempt
from .base import StorageProvider

_TRANSIENT = (ConnectionError, TimeoutError, OSError)


class BoxProvider(StorageProvider):

    def __init__(self, client_id: str, client_secret: str, access_token: str):
        self._client_id = client_id
        self._client_secret = client_secret
        self._access_token = access_token
        self._client = None

    def _get_client(self) -> Client:
        if self._client is None:
            auth = OAuth2(
                client_id=self._client_id,
                client_secret=self._client_secret,
                access_token=self._access_token,
            )
            self._client = Client(auth)
        return self._client

    def _find_item(self, name: str, parent_id: str = "0"):
        client = self._get_client()
        items = client.folder(folder_id=parent_id).get_items()
        for item in items:
            if item.name == name:
                return item
        return None

    @retry(wait=wait_exponential(multiplier=1, min=2, max=10),
           retry=retry_if_exception_type(_TRANSIENT),
           stop=stop_after_attempt(3))
    def get_storage_info(self) -> dict:
        client = self._get_client()
        user = client.user().get()
        space = user.space_used
        total = user.space_amount
        return {
            "used_bytes": space or 0,
            "total_bytes": total or 0,
            "quota_bytes": total or 0,
        }

    def list_files(self, folder_path: str | None = None) -> list[dict]:
        client = self._get_client()
        folder_id = "0"
        if folder_path:
            item = self._find_item(folder_path)
            if not item:
                raise ValueError(f"Folder not found: {folder_path}")
            folder_id = item.id
        items = client.folder(folder_id=folder_id).get_items()
        return [
            {
                "id": item.id,
                "name": item.name,
                "type": item.object_type,
                "size": getattr(item, "size", 0) or 0,
            }
            for item in items
        ]

    def search_files(self, query: str) -> list[dict]:
        client = self._get_client()
        results = client.search().query(query, limit=50)
        return [
            {
                "id": item.id,
                "name": item.name,
                "type": item.object_type,
                "size": getattr(item, "size", 0) or 0,
            }
            for item in results
        ]

    @retry(wait=wait_exponential(multiplier=1, min=2, max=10),
           retry=retry_if_exception_type(_TRANSIENT),
           stop=stop_after_attempt(3))
    def upload_file(self, local_path: str, remote_folder: str | None = None) -> dict:
        client = self._get_client()
        if not os.path.exists(local_path):
            raise FileNotFoundError(f"Local file not found: {local_path}")
        folder_id = "0"
        if remote_folder:
            item = self._find_item(remote_folder)
            if not item:
                raise ValueError(f"Remote folder not found: {remote_folder}")
            folder_id = item.id
        uploaded = client.folder(folder_id).upload(local_path)
        link = client.file(uploaded.id).get_shared_link(access="open")
        return {"name": uploaded.name, "link": link}

    def download_file(self, file_name: str, local_dest: str = ".") -> str:
        client = self._get_client()
        item = self._find_item(file_name)
        if not item:
            raise FileNotFoundError(f"File not found on Box: {file_name}")
        dest_path = os.path.join(local_dest, file_name)
        with open(dest_path, "wb") as f:
            client.file(item.id).download_to(f)
        return dest_path

    def create_folder(self, folder_name: str, parent_folder: str | None = None) -> dict:
        client = self._get_client()
        parent_id = "0"
        if parent_folder:
            parent = self._find_item(parent_folder)
            if not parent:
                raise ValueError(f"Parent folder not found: {parent_folder}")
            parent_id = parent.id
        folder = client.folder(parent_id).create_subfolder(folder_name)
        return {"name": folder.name, "id": folder.id}

    def delete_node(self, file_name: str) -> bool:
        client = self._get_client()
        item = self._find_item(file_name)
        if not item:
            raise FileNotFoundError(f"Not found: {file_name}")
        if item.object_type == "folder":
            client.folder(item.id).delete()
        else:
            client.file(item.id).delete()
        return True
