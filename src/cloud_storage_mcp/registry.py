from .config import get_provider_creds
from .providers import MegaProvider, BoxProvider, OneDriveProvider, GoogleDriveProvider
from .providers.base import StorageProvider

_instances: dict[str, StorageProvider] = {}


def get_provider(name: str) -> StorageProvider:
    """Return a cached provider instance, creating it on first call."""
    name = name.lower()
    if name not in _instances:
        creds = get_provider_creds(name)
        if name == "mega":
            _instances[name] = MegaProvider(creds["email"], creds["password"])
        elif name == "box":
            _instances[name] = BoxProvider(
                creds["client_id"], creds["client_secret"], creds["access_token"]
            )
        elif name == "onedrive":
            _instances[name] = OneDriveProvider(
                creds["client_id"], creds["client_secret"], creds.get("tenant_id", "common")
            )
        elif name == "gdrive":
            _instances[name] = GoogleDriveProvider(
                creds.get("client_id"), creds.get("client_secret"),
                creds.get("service_account_file"),
            )
        else:
            raise ValueError(f"Unknown provider: {name}")
    return _instances[name]
