"""Google Drive provider tests: the Drive v3 service is a MagicMock, so no network,
OAuth consent or credentials are involved."""

import asyncio
import json
from unittest.mock import MagicMock

import pytest

from cloud_storage_mcp import mcp_server, registry
from cloud_storage_mcp.providers import GoogleDriveProvider
from cloud_storage_mcp.providers import gdrive as gd

FOLDER = {"id": "FOLD1", "name": "Backups", "mimeType": gd.FOLDER_MIME}
SUB = {"id": "SUB1", "name": "2026", "mimeType": gd.FOLDER_MIME}
FILE = {"id": "FILE1", "name": "report.pdf", "mimeType": "application/pdf", "size": "42",
        "webViewLink": "https://drive.google.com/file/d/FILE1/view"}
DOC = {"id": "DOC1", "name": "Notes", "mimeType": "application/vnd.google-apps.document"}
FORM = {"id": "FORM1", "name": "Survey", "mimeType": "application/vnd.google-apps.form"}


@pytest.fixture(autouse=True)
def isolated_registry(monkeypatch):
    monkeypatch.setattr(registry, "_instances", {})

    def _no_creds(name):
        raise AssertionError(f"tests must not read credentials for {name}")

    monkeypatch.setattr(registry, "get_provider_creds", _no_creds)


class FakeDrive:
    """Minimal in-memory model of the files().list query language used by the provider."""

    def __init__(self, tree):
        # tree: {parent_id: [file dicts]}
        self.tree = tree
        self.svc = MagicMock(name="DriveService")
        self.queries = []
        files = self.svc.files.return_value
        files.list.side_effect = self._list
        files.get.side_effect = lambda fileId, **kw: _exec(self._by_id(fileId))
        files.create.side_effect = self._create
        files.update.side_effect = lambda fileId, body, **kw: _exec({"id": fileId, **body})
        self.svc.about.return_value.get.return_value.execute.return_value = {
            "storageQuota": {"usage": "1024", "limit": str(15 * 1024**3)}}
        self.created = []

    def _all(self):
        return [(p, f) for p, fs in self.tree.items() for f in fs]

    def _by_id(self, fid):
        return next(f for _, f in self._all() if f["id"] == fid)

    def _list(self, q, pageSize, pageToken=None, **kw):
        self.queries.append(q)
        hits = []
        for parent, f in self._all():
            if "in parents" in q and f"'{parent}' in parents" not in q:
                continue
            if "name = '" in q and f"name = '{gd._q(f['name'])}'" not in q:
                continue
            if "name contains '" in q:
                term = q.split("name contains '")[1].split("' and")[0]
                if term.lower() not in f["name"].lower():
                    continue
            if f"mimeType = '{gd.FOLDER_MIME}'" in q and f["mimeType"] != gd.FOLDER_MIME:
                continue
            hits.append(f)
        # two-page pagination to exercise nextPageToken
        start = int(pageToken or 0)
        page = hits[start:start + 1] if len(hits) > 1 else hits
        nxt = str(start + 1) if len(hits) > 1 and start + 1 < len(hits) else None
        return _exec({"files": page, **({"nextPageToken": nxt} if nxt else {})})

    def _create(self, body, fields, supportsAllDrives, media_body=None):
        self.created.append((body, media_body))
        fid = f"NEW{len(self.created)}"
        return _exec({"id": fid, "name": body["name"],
                      "webViewLink": f"https://drive.google.com/file/d/{fid}/view"})


def _exec(value):
    req = MagicMock()
    req.execute.return_value = value
    return req


@pytest.fixture
def drive():
    return FakeDrive({
        "root": [FOLDER, FILE, DOC, FORM],
        "FOLD1": [SUB, {"id": "DUP1", "name": "same.txt", "mimeType": "text/plain", "size": "1"},
                  {"id": "DUP2", "name": "same.txt", "mimeType": "text/plain", "size": "2"}],
        "SUB1": [{"id": "DEEP", "name": "deep.bin", "mimeType": "application/octet-stream", "size": "7"}],
    })


@pytest.fixture
def provider(drive):
    p = GoogleDriveProvider("cid", "secret")
    p._service = drive.svc
    p._credentials = lambda: (_ for _ in ()).throw(AssertionError("tests must not authenticate"))
    return p


def test_query_escaping():
    assert gd._q("O'Brien\\x") == "O\\'Brien\\\\x"


def test_storage_info(provider):
    assert provider.get_storage_info() == {
        "used_bytes": 1024, "total_bytes": 15 * 1024**3, "quota_bytes": 15 * 1024**3}


def test_list_root_paginates(provider, drive):
    names = [f["name"] for f in provider.list_files()]
    assert names == ["Backups", "report.pdf", "Notes", "Survey"]
    assert provider.list_files()[0] == {"id": "FOLD1", "name": "Backups", "type": "folder", "size": 0}


def test_list_nested_path(provider):
    assert [f["name"] for f in provider.list_files("Backups/2026")] == ["deep.bin"]


def test_list_missing_folder(provider):
    with pytest.raises(FileNotFoundError):
        provider.list_files("Nope")


def test_search(provider):
    assert [f["name"] for f in provider.search_files("REPORT")] == ["report.pdf"]


def test_ambiguous_name_lists_ids(provider):
    with pytest.raises(ValueError, match="DUP1, DUP2"):
        provider.download_file("Backups/same.txt")


def test_id_prefix(provider, drive, monkeypatch, tmp_path):
    _fake_download(monkeypatch, b"x")
    path = provider.download_file("id:DUP2", str(tmp_path))
    assert path.endswith("same.txt")
    drive.svc.files.return_value.get_media.assert_called_with(fileId="DUP2", supportsAllDrives=True)


def _fake_download(monkeypatch, payload):
    import googleapiclient.http as h

    class FakeDownloader:
        def __init__(self, fh, request, chunksize):
            self.fh = fh

        def next_chunk(self, num_retries=0):
            self.fh.write(payload)
            return None, True

    monkeypatch.setattr(h, "MediaIoBaseDownload", FakeDownloader)


def test_download_binary(provider, monkeypatch, tmp_path):
    _fake_download(monkeypatch, b"%PDF-1.7")
    path = provider.download_file("report.pdf", str(tmp_path))
    assert open(path, "rb").read() == b"%PDF-1.7"


def test_download_exports_google_doc(provider, drive, monkeypatch, tmp_path):
    _fake_download(monkeypatch, b"PK")
    path = provider.download_file("Notes", str(tmp_path))
    assert path.endswith("Notes.docx")
    drive.svc.files.return_value.export_media.assert_called_with(
        fileId="DOC1", mimeType=gd.EXPORTS[DOC["mimeType"]][0])


def test_download_unexportable_and_folder(provider, tmp_path):
    with pytest.raises(ValueError, match="cannot be downloaded"):
        provider.download_file("Survey", str(tmp_path))
    with pytest.raises(IsADirectoryError):
        provider.download_file("Backups", str(tmp_path))


def test_upload_resumable_into_nested_folder(provider, drive, monkeypatch, tmp_path):
    import googleapiclient.http as h
    seen = {}

    class FakeMedia:
        def __init__(self, path, mimetype, chunksize, resumable):
            seen.update(path=path, mimetype=mimetype, resumable=resumable)

    monkeypatch.setattr(h, "MediaFileUpload", FakeMedia)
    f = tmp_path / "data.csv"
    f.write_text("a,b\n")
    out = provider.upload_file(str(f), "Backups/2026")
    body, _ = drive.created[-1]
    assert body == {"name": "data.csv", "parents": ["SUB1"]}
    import mimetypes
    assert seen["resumable"] and seen["mimetype"] == mimetypes.guess_type("data.csv")[0]
    assert out["name"] == "data.csv" and out["link"].startswith("https://drive.google.com/")


def test_upload_missing_local(provider):
    with pytest.raises(FileNotFoundError):
        provider.upload_file("Z:/definitely/missing.bin")


def test_create_folder(provider, drive):
    assert provider.create_folder("New", "Backups")["name"] == "New"
    assert drive.created[-1][0] == {"name": "New", "mimeType": gd.FOLDER_MIME, "parents": ["FOLD1"]}


def test_delete_moves_to_trash(provider, drive):
    assert provider.delete_node("report.pdf") is True
    drive.svc.files.return_value.update.assert_called_with(
        fileId="FILE1", body={"trashed": True}, supportsAllDrives=True)


def test_missing_oauth_client_is_clear(monkeypatch, tmp_path):
    monkeypatch.setattr(gd, "_TOKEN_FILE", tmp_path / "none.json")
    with pytest.raises(ValueError, match="GDRIVE_CLIENT_ID"):
        GoogleDriveProvider()._credentials()


def test_registry_and_mcp_route_to_gdrive(provider, monkeypatch):
    monkeypatch.setattr(registry, "_instances", {"gdrive": provider})
    tools = asyncio.run(mcp_server.mcp.list_tools())
    for t in tools:
        assert "gdrive" in t.input_schema["properties"]["provider"]["enum"]
    result = asyncio.run(mcp_server.mcp.call_tool("storage_search", {"provider": "gdrive", "query": "report"}))
    assert json.loads(result.content[0].text)[0]["id"] == "FILE1"
