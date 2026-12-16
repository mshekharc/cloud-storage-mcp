import os
from .._mega import Mega
from .._mega.errors import RequestError
from tenacity import retry, wait_exponential, retry_if_exception_type, stop_after_attempt
from .base import StorageProvider

_TRANSIENT = (ConnectionError, TimeoutError, OSError, RequestError)


class MegaProvider(StorageProvider):

    def __init__(self, email: str, password: str):
        self._email = email
        self._password = password
        self._mega = Mega()
        self._client = None

    def _login(self):
        self._client = self._mega.login(self._email, self._password)
        return self._client

    def _get_client(self):
        if self._client is None:
            self._login()
        return self._client

    def _call(self, fn, *args, **kwargs):
        """Call fn; on auth failure (RequestError -15) re-login once."""
        try:
            return fn(*args, **kwargs)
        except RequestError as e:
            if getattr(e, "code", None) == -15 or "-15" in str(e):
                self._login()
                return fn(*args, **kwargs)
            raise

    @retry(wait=wait_exponential(multiplier=1, min=2, max=10),
           retry=retry_if_exception_type(_TRANSIENT),
           stop=stop_after_attempt(3))
    def get_storage_info(self) -> dict:
        m = self._get_client()
        quota = self._call(m.get_quota)
        storage = self._call(m.get_storage_space)
        return {
            "used_bytes": storage.get("used", 0),
            "total_bytes": storage.get("total", 0),
            "quota_bytes": quota,
        }

    def list_files(self, folder_path: str | None = None) -> list[dict]:
        m = self._get_client()
        if folder_path:
            folder = self._call(m.find, folder_path)
            if not folder:
                raise ValueError(f"Folder not found: {folder_path}")
            files = self._call(m.get_files_in_node, folder[0])
        else:
            files = self._call(m.get_files)
        result = []
        for file_id, file_data in files.items():
            attrs = file_data.get("a", {})
            result.append({
                "id": file_id,
                "name": attrs.get("n", "[no name]") if attrs else "[no name]",
                "type": "folder" if file_data.get("t") == 1 else "file",
                "size": file_data.get("s", 0),
            })
        return result

    def search_files(self, query: str) -> list[dict]:
        """Case-insensitive substring search over all file and folder names (trash excluded)."""
        m = self._get_client()
        files = self._call(m.get_files)
        trash = getattr(m, "_trash_folder_node_id", None)
        q = query.lower()
        output = []
        for node_id, node in files.items():
            attrs = node.get("a")
            name = attrs.get("n") if isinstance(attrs, dict) else None
            if node.get("t") not in (0, 1) or not name or node.get("p") == trash:
                continue
            if q in name.lower():
                output.append({
                    "id": node_id,
                    "name": name,
                    "type": "folder" if node.get("t") == 1 else "file",
                    "size": node.get("s", 0),
                })
        return output

    @retry(wait=wait_exponential(multiplier=1, min=2, max=10),
           retry=retry_if_exception_type(_TRANSIENT),
           stop=stop_after_attempt(3))
    def upload_file(self, local_path: str, remote_folder: str | None = None) -> dict:
        m = self._get_client()
        if not os.path.exists(local_path):
            raise FileNotFoundError(f"Local file not found: {local_path}")
        dest = None
        if remote_folder:
            folder = self._call(m.find, remote_folder)
            if not folder:
                raise ValueError(f"Remote folder not found: {remote_folder}")
            dest = folder[0]
        file = self._call(m.upload, local_path, dest)
        link = m.get_upload_link(file)
        return {"name": os.path.basename(local_path), "link": link}

    def download_file(self, file_name: str, local_dest: str = ".") -> str:
        m = self._get_client()
        results = self._call(m.find, file_name)
        if not results:
            raise FileNotFoundError(f"File not found on Mega: {file_name}")
        self._call(m.download, results, local_dest)
        name = (results[1].get("a") or {}).get("n") or os.path.basename(file_name)
        return os.path.join(local_dest, name)

    def create_folder(self, folder_name: str, parent_folder: str | None = None) -> dict:
        m = self._get_client()
        parent = None
        if parent_folder:
            found = self._call(m.find, parent_folder)
            if not found:
                raise ValueError(f"Parent folder not found: {parent_folder}")
            parent = found[0]
        folder = self._call(m.create_folder, folder_name, parent)
        return {"name": folder_name, "id": next(iter(folder.values()), None)}

    def delete_node(self, file_name: str) -> bool:
        m = self._get_client()
        results = self._call(m.find, file_name)
        if not results:
            raise FileNotFoundError(f"Not found: {file_name}")
        self._call(m.delete, results[0])
        return True
