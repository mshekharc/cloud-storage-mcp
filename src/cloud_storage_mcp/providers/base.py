from abc import ABC, abstractmethod


class StorageProvider(ABC):

    @abstractmethod
    def get_storage_info(self) -> dict:
        """Return used_bytes, total_bytes."""

    @abstractmethod
    def list_files(self, folder_path: str | None = None) -> list[dict]:
        """Return list of {id, name, type, size}."""

    @abstractmethod
    def search_files(self, query: str) -> list[dict]:
        """Return matching {id, name, type, size}."""

    @abstractmethod
    def upload_file(self, local_path: str, remote_folder: str | None = None) -> dict:
        """Upload and return {name, link}."""

    @abstractmethod
    def download_file(self, file_name: str, local_dest: str = ".") -> str:
        """Download and return local path."""

    @abstractmethod
    def create_folder(self, folder_name: str, parent_folder: str | None = None) -> dict:
        """Create folder and return {name, id}."""

    @abstractmethod
    def delete_node(self, file_name: str) -> bool:
        """Delete file or folder, return True on success."""
