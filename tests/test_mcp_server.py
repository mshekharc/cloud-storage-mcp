"""Tests for the mcp 2.x unified cloud storage MCP server.

Provider clients (Mega, boxsdk, O365) are replaced by MagicMocks and the
provider registry is pre-filled, so no network access, credential prompts or
real credentials are involved.
"""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from cloud_storage_mcp import mcp_server, registry
from cloud_storage_mcp.providers import BoxProvider, MegaProvider, OneDriveProvider
from cloud_storage_mcp.providers.base import StorageProvider
from cloud_storage_mcp.tools import TOOL_SPECS

EXPECTED_TOOLS = {
    "storage_info",
    "storage_list",
    "storage_search",
    "storage_upload",
    "storage_download",
    "storage_create_folder",
    "storage_delete",
}

# mega.py's Mega.find() returns a (handle, node) tuple for a name, or None.
FOLDER = ("F1", {"h": "F1", "t": 1, "a": {"n": "Docs"}})
FILE = ("FH", {"h": "FH", "t": 0, "s": 42, "a": {"n": "report.pdf"}})


def _list_tools():
    return asyncio.run(mcp_server.mcp.list_tools())


def _call(name, args):
    result = asyncio.run(mcp_server.mcp.call_tool(name, args))
    assert not result.is_error
    assert len(result.content) == 1
    assert result.content[0].type == "text"
    return json.loads(result.content[0].text)


@pytest.fixture(autouse=True)
def isolated_registry(monkeypatch):
    """Start every test with an empty provider cache and no credential lookups."""
    monkeypatch.setattr(registry, "_instances", {})

    def _no_creds(name):
        raise AssertionError(f"tests must not read credentials for {name}")

    monkeypatch.setattr(registry, "get_provider_creds", _no_creds)


@pytest.fixture
def mega_client():
    """A MegaProvider whose Mega client is a MagicMock; logging in fails the test."""
    fake = MagicMock(name="MegaClient")
    fake.get_quota.return_value = 20480
    fake.get_storage_space.return_value = {"used": 1024, "total": 20 * 1024**3}
    fake.find.side_effect = lambda name: {"Docs": FOLDER, "report.pdf": FILE}.get(name)
    fake.get_files.return_value = {
        "F1": {"t": 1, "a": {"n": "Docs"}},
        "FH": {"t": 0, "s": 42, "a": {"n": "report.pdf"}},
    }
    fake.get_files_in_node.return_value = {"FH": {"t": 0, "s": 42, "a": {"n": "report.pdf"}}}
    fake.upload.return_value = {"f": [{"h": "UP1"}]}
    fake.get_upload_link.return_value = "https://mega.nz/file/UP1#key"
    fake.create_folder.return_value = {"NewFolder": "NF1"}

    provider = MegaProvider("user@example.invalid", "not-a-real-password")
    provider._client = fake

    def _no_login():
        raise AssertionError("tests must not log in to Mega")

    provider._login = _no_login
    registry._instances["mega"] = provider
    return fake


@pytest.fixture
def mock_providers():
    """Box and OneDrive as mocked StorageProviders, to check routing and arguments."""
    providers = {}
    for name in ("box", "onedrive"):
        p = MagicMock(spec=StorageProvider, name=f"{name}Provider")
        p.get_storage_info.return_value = {"used_bytes": 1, "total_bytes": 2, "quota_bytes": 2}
        p.list_files.return_value = [{"id": "1", "name": "a.txt", "type": "file", "size": 3}]
        p.search_files.return_value = [{"id": "1", "name": "a.txt", "type": "file", "size": 3}]
        p.upload_file.return_value = {"name": "a.txt", "link": f"https://{name}.example.invalid/a"}
        p.download_file.return_value = "out/a.txt"
        p.create_folder.return_value = {"name": "New", "id": "9"}
        p.delete_node.return_value = True
        registry._instances[name] = p
        providers[name] = p
    return providers


# --- server shape -----------------------------------------------------------

def test_server_imports():
    assert mcp_server.mcp is mcp_server.app
    assert callable(mcp_server.main_sync)


def test_lists_expected_tool_names():
    assert {t.name for t in _list_tools()} == EXPECTED_TOOLS


def test_tool_schemas_match_tool_specs():
    """Advertised descriptions, parameters, required lists and provider enum match 0.1.x."""
    tools = {t.name: t for t in _list_tools()}
    assert set(tools) == {spec["name"] for spec in TOOL_SPECS}
    for spec in TOOL_SPECS:
        tool = tools[spec["name"]]
        assert tool.description == spec["description"]
        schema = tool.input_schema
        assert set(schema["properties"]) == set(spec["schema"]["properties"])
        assert set(schema["required"]) == set(spec["schema"]["required"])
        assert schema["properties"]["provider"]["enum"] == ["mega", "box", "onedrive", "gdrive"]
        for prop, prop_spec in spec["schema"]["properties"].items():
            if "description" in prop_spec:
                assert schema["properties"][prop]["description"] == prop_spec["description"]


# --- every tool against the Mega provider (real provider code, mocked client) --

def test_mega_storage_info(mega_client):
    assert _call("storage_info", {"provider": "mega"}) == {
        "used_bytes": 1024,
        "total_bytes": 20 * 1024**3,
        "quota_bytes": 20480,
    }


def test_mega_list_root(mega_client):
    result = _call("storage_list", {"provider": "mega"})
    assert {"id": "F1", "name": "Docs", "type": "folder", "size": 0} in result
    assert {"id": "FH", "name": "report.pdf", "type": "file", "size": 42} in result


def test_mega_list_folder(mega_client):
    assert _call("storage_list", {"provider": "mega", "folder_path": "Docs"}) == [
        {"id": "FH", "name": "report.pdf", "type": "file", "size": 42}
    ]
    mega_client.get_files_in_node.assert_called_once_with("F1")


def test_mega_search(mega_client):
    # Matches names case-insensitively across get_files(); skips trash and nameless nodes.
    mega_client._trash_folder_node_id = "TR"
    mega_client.get_files.return_value = {
        "F1": {"t": 1, "p": "ROOT", "a": {"n": "Docs"}},
        "FH": {"t": 0, "p": "F1", "s": 42, "a": {"n": "Report.pdf"}},
        "FX": {"t": 0, "p": "TR", "s": 7, "a": {"n": "old report.txt"}},
        "R0": {"t": 2, "a": {"n": "Cloud Drive"}},
        "BAD": {"t": 0, "a": False},
    }
    assert _call("storage_search", {"provider": "mega", "query": "rEpOrT"}) == [
        {"id": "FH", "name": "Report.pdf", "type": "file", "size": 42}
    ]
    mega_client.find.assert_not_called()


def test_mega_search_no_results(mega_client):
    assert _call("storage_search", {"provider": "mega", "query": "nothing"}) == []


def test_mega_upload(mega_client, tmp_path):
    local = tmp_path / "notes.txt"
    local.write_text("hello")
    result = _call("storage_upload", {"provider": "mega", "local_path": str(local), "remote_folder": "Docs"})
    assert result == {"name": "notes.txt", "link": "https://mega.nz/file/UP1#key"}
    mega_client.upload.assert_called_once_with(str(local), "F1")


def test_mega_download(mega_client, tmp_path):
    result = _call("storage_download", {"provider": "mega", "file_name": "report.pdf", "local_dest": str(tmp_path)})
    assert result == str(tmp_path / "report.pdf")
    mega_client.download.assert_called_once_with(FILE, str(tmp_path))


def test_mega_create_folder(mega_client):
    assert _call("storage_create_folder", {"provider": "mega", "folder_name": "NewFolder"}) == {
        "name": "NewFolder",
        "id": "NF1",
    }
    mega_client.create_folder.assert_called_once_with("NewFolder", None)


def test_mega_delete(mega_client):
    assert _call("storage_delete", {"provider": "mega", "file_name": "report.pdf"}) is True
    mega_client.delete.assert_called_once_with("FH")


def test_provider_error_is_returned_as_json(mega_client):
    assert _call("storage_delete", {"provider": "mega", "file_name": "missing.bin"}) == {
        "error": "Not found: missing.bin"
    }
    mega_client.delete.assert_not_called()


# --- routing to Box and OneDrive -----------------------------------------------

@pytest.mark.parametrize("provider", ["box", "onedrive"])
@pytest.mark.parametrize(
    "tool, args, method, expected_call",
    [
        ("storage_info", {}, "get_storage_info", ()),
        ("storage_list", {}, "list_files", (None,)),
        ("storage_list", {"folder_path": "Docs"}, "list_files", ("Docs",)),
        ("storage_search", {"query": "a"}, "search_files", ("a",)),
        ("storage_upload", {"local_path": "/tmp/a.txt"}, "upload_file", ("/tmp/a.txt", None)),
        ("storage_upload", {"local_path": "/tmp/a.txt", "remote_folder": "Docs"}, "upload_file", ("/tmp/a.txt", "Docs")),
        ("storage_download", {"file_name": "a.txt"}, "download_file", ("a.txt", ".")),
        ("storage_download", {"file_name": "a.txt", "local_dest": "out"}, "download_file", ("a.txt", "out")),
        ("storage_create_folder", {"folder_name": "New"}, "create_folder", ("New", None)),
        ("storage_create_folder", {"folder_name": "New", "parent_folder": "Docs"}, "create_folder", ("New", "Docs")),
        ("storage_delete", {"file_name": "a.txt"}, "delete_node", ("a.txt",)),
    ],
)
def test_routes_to_provider(mock_providers, provider, tool, args, method, expected_call):
    result = _call(tool, {"provider": provider, **args})
    mocked = getattr(mock_providers[provider], method)
    mocked.assert_called_once_with(*expected_call)
    assert result == mocked.return_value
    other = mock_providers["onedrive" if provider == "box" else "box"]
    getattr(other, method).assert_not_called()


# --- Box and OneDrive provider code against mocked SDK clients -----------------

def test_box_storage_info_with_mocked_client():
    client = MagicMock(name="BoxClient")
    client.user.return_value.get.return_value = SimpleNamespace(space_used=100, space_amount=1000)
    provider = BoxProvider("id", "secret", "token")
    provider._client = client
    registry._instances["box"] = provider
    assert _call("storage_info", {"provider": "box"}) == {
        "used_bytes": 100,
        "total_bytes": 1000,
        "quota_bytes": 1000,
    }


def test_onedrive_storage_info_with_mocked_storage():
    storage = MagicMock(name="O365Storage")
    storage.get_default_drive.return_value.get_quota.return_value = SimpleNamespace(used=5, total=50)
    provider = OneDriveProvider("id", "secret")
    provider._storage = storage
    registry._instances["onedrive"] = provider
    assert _call("storage_info", {"provider": "onedrive"}) == {
        "used_bytes": 5,
        "total_bytes": 50,
        "quota_bytes": 50,
    }
