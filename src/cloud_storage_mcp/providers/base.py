from abc import ABC, abstractmethod
from pathlib import Path
from tempfile import TemporaryDirectory

from .. import pq
from ..config import pq_enabled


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


def upload(provider: StorageProvider, local_path: str, remote_folder: str | None,
           encrypt: bool | None) -> dict:
    source = Path(local_path)
    pq.guard_key_path(source)
    if not pq_enabled(encrypt):
        return provider.upload_file(local_path, remote_folder)
    with TemporaryDirectory() as tmp:
        ciphertext = Path(tmp) / (source.name + ".age")
        pq.encrypt_file(source, ciphertext)
        return provider.upload_file(str(ciphertext), remote_folder)


def download(provider: StorageProvider, file_name: str, local_dest: str,
             encrypt: bool | None, *, interactive: bool = False) -> str | dict:
    """Download, and decrypt when the file received is an age file and PQ is enabled.

    ``file_name`` may be anything the provider accepts (a name, a nested path, or
    ``id:<fileId>`` for Google Drive); the decision to decrypt is made from the name of
    the file actually received, so paths and IDs work as well as bare names.
    """
    dest = Path(local_dest)
    pq.guard_key_path(dest / Path(file_name.replace("\\", "/")).name)
    if not pq_enabled(encrypt) or not (file_name.endswith(".age") or file_name.startswith("id:")):
        return provider.download_file(file_name, local_dest)

    identity = pq.key_dir() / pq.IDENTITY
    reason = None
    if not identity.is_file():
        identity = pq.key_dir() / pq.LOCKED_IDENTITY
        if not identity.is_file():
            reason = "No local PQ identity."
        elif not interactive:
            reason = "The local identity requires an interactive passphrase."

    dest.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest) as tmp:
        stage = Path(tmp)
        pq.private_directory(stage)
        received = Path(provider.download_file(file_name, tmp))
        if received.is_symlink() or received.resolve().parent != stage.resolve():
            raise ValueError("Unexpected download path.")
        name = received.name
        if not name.endswith(".age"):  # an id: that pointed at an unencrypted file
            target = dest / name
            pq.guard_key_path(target)
            received.replace(target)
            return str(target)
        plain_name = name[:-4]
        if not plain_name or plain_name in (".", ".."):
            raise ValueError("Expected a single encrypted file name.")
        plaintext = dest / plain_name
        pq.guard_key_path(plaintext)
        if reason:
            target = dest / name
            received.replace(target)
            return {"path": str(target), "message": f"Kept ciphertext. {reason}"}
        # Publish plaintext only after age authenticates every chunk, including EOF.
        decoded = stage / plain_name
        pq.decrypt_file(received, decoded, identity)
        decoded.replace(plaintext)
    return str(plaintext)
