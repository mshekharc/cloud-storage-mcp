import os
import configparser
import getpass
from pathlib import Path

_CONFIG_DIR = Path.home() / ".config" / "cloud-storage-mcp"
_CONFIG_FILE = _CONFIG_DIR / "config"

# Credentials stored in plaintext at _CONFIG_FILE with mode 0o600.
# Use env vars for stronger isolation in CI/production environments.

PROVIDERS = ["mega", "box", "onedrive", "gdrive"]


def _load() -> configparser.ConfigParser:
    parser = configparser.ConfigParser()
    if _CONFIG_FILE.exists():
        parser.read(_CONFIG_FILE)
    return parser


def pq_enabled(override: bool | None) -> bool:
    if override is not None:
        return override
    value = os.environ.get("CLOUD_STORAGE_PQ")
    if value is None:
        return _load().getboolean("pq", "enabled", fallback=False)
    if value not in ("0", "1"):
        raise ValueError("Set CLOUD_STORAGE_PQ to 1 or 0.")
    return value == "1"


def _save(parser: configparser.ConfigParser):
    _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(_CONFIG_FILE, "w") as f:
        parser.write(f)
    _CONFIG_FILE.chmod(0o600)


def get_provider_creds(provider: str) -> dict:
    """Return credentials for a provider: env vars → config file → interactive prompt."""
    provider = provider.lower()

    if provider == "mega":
        email = os.environ.get("MEGA_EMAIL")
        password = os.environ.get("MEGA_PASSWORD")
        if email and password:
            return {"email": email, "password": password}
        parser = _load()
        if parser.has_section("mega") and parser.get("mega", "email", fallback=None):
            return dict(parser["mega"])
        print("\nMega.nz setup")
        creds = {
            "email": input("  Email: ").strip(),
            "password": getpass.getpass("  Password: ").strip(),
        }
        parser["mega"] = creds
        _save(parser)
        return creds

    elif provider == "box":
        client_id = os.environ.get("BOX_CLIENT_ID")
        client_secret = os.environ.get("BOX_CLIENT_SECRET")
        access_token = os.environ.get("BOX_ACCESS_TOKEN")
        if client_id and client_secret and access_token:
            return {"client_id": client_id, "client_secret": client_secret, "access_token": access_token}
        parser = _load()
        if parser.has_section("box") and parser.get("box", "client_id", fallback=None):
            return dict(parser["box"])
        print("\nBox setup — create an app at https://developer.box.com")
        creds = {
            "client_id": input("  Client ID: ").strip(),
            "client_secret": getpass.getpass("  Client Secret: ").strip(),
            "access_token": getpass.getpass("  Developer Token: ").strip(),
        }
        parser["box"] = creds
        _save(parser)
        return creds

    elif provider == "onedrive":
        client_id = os.environ.get("ONEDRIVE_CLIENT_ID")
        client_secret = os.environ.get("ONEDRIVE_CLIENT_SECRET")
        tenant_id = os.environ.get("ONEDRIVE_TENANT_ID", "common")
        if client_id and client_secret:
            return {"client_id": client_id, "client_secret": client_secret, "tenant_id": tenant_id}
        parser = _load()
        if parser.has_section("onedrive") and parser.get("onedrive", "client_id", fallback=None):
            return dict(parser["onedrive"])
        print("\nOneDrive setup — register an app at https://portal.azure.com")
        creds = {
            "client_id": input("  Client ID: ").strip(),
            "client_secret": getpass.getpass("  Client Secret: ").strip(),
            "tenant_id": input("  Tenant ID (press Enter for personal account): ").strip() or "common",
        }
        parser["onedrive"] = creds
        _save(parser)
        return creds

    elif provider == "gdrive":
        sa_file = os.environ.get("GDRIVE_SERVICE_ACCOUNT_FILE")
        if sa_file:
            return {"service_account_file": sa_file}
        client_id = os.environ.get("GDRIVE_CLIENT_ID")
        client_secret = os.environ.get("GDRIVE_CLIENT_SECRET")
        if client_id and client_secret:
            return {"client_id": client_id, "client_secret": client_secret}
        parser = _load()
        if parser.has_section("gdrive") and (parser.get("gdrive", "client_id", fallback=None)
                                             or parser.get("gdrive", "service_account_file", fallback=None)):
            return dict(parser["gdrive"])
        print("\nGoogle Drive setup — create an OAuth client (Desktop app) at "
              "https://console.cloud.google.com/apis/credentials and enable the Drive API")
        creds = {
            "client_id": input("  Client ID: ").strip(),
            "client_secret": getpass.getpass("  Client Secret: ").strip(),
        }
        parser["gdrive"] = creds
        _save(parser)
        return creds

    raise ValueError(f"Unknown provider: {provider}. Choose from: {PROVIDERS}")


def get_anthropic_key() -> str:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if key:
        return key
    parser = _load()
    if parser.has_section("anthropic") and parser.get("anthropic", "api_key", fallback=None):
        return parser["anthropic"]["api_key"]
    print("\nAnthropic API key (for CLI only)")
    key = getpass.getpass("  API Key: ").strip()
    parser["anthropic"] = {"api_key": key}
    _save(parser)
    return key
