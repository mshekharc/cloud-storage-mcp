"""Offline transfers through the real MCP tools and a filesystem-backed cloud."""

import asyncio
import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from cloud_storage_mcp import cli, config, mcp_server, pq, registry


class FakeProvider:
    def __init__(self, root):
        self.root = root

    def upload_file(self, local_path, remote_folder):
        name = Path(local_path).name
        folder = self.root / (remote_folder or "")
        folder.mkdir(exist_ok=True)
        shutil.copyfile(local_path, folder / name)
        return {"name": name, "link": "offline"}

    def download_file(self, file_name, local_dest):
        # Like the real providers: accepts a nested path or id:<name>, saves under the basename.
        rel = file_name[3:] if file_name.startswith("id:") else file_name
        target = Path(local_dest) / Path(rel).name
        shutil.copyfile(self.root / rel, target)
        return str(target)


def call(tool, **args):
    result = asyncio.run(mcp_server.mcp.call_tool(tool, {"provider": "mega", **args}))
    assert not result.is_error
    return json.loads(result.content[0].text)


@pytest.fixture
def cloud(tmp_path, monkeypatch):
    root = tmp_path / "remote"
    root.mkdir()
    monkeypatch.setattr(registry, "_instances", {"mega": FakeProvider(root)})
    monkeypatch.setattr(config, "_CONFIG_DIR", tmp_path / "config")
    monkeypatch.setattr(config, "_CONFIG_FILE", tmp_path / "config" / "config")
    monkeypatch.delenv("CLOUD_STORAGE_PQ", raising=False)
    return root


@pytest.fixture
def keys(cloud):
    if not all(shutil.which(binary) for binary in ("age", "age-keygen")):
        pytest.skip("official age and age-keygen are not installed")
    result = CliRunner().invoke(cli.chat, ["keygen"], catch_exceptions=False)
    assert result.exit_code == 0
    assert "AGE-SECRET-" not in result.output and "age1pq1" not in result.output
    return pq.key_dir()


@pytest.mark.parametrize("size", [0, 1, 1024 * 1024, 34 * 65536 + 7])
def test_round_trip(size, tmp_path, cloud, keys, monkeypatch):
    monkeypatch.setenv("CLOUD_STORAGE_PQ", "1")
    source = tmp_path / "résumé.bin"
    payload = os.urandom(size)
    source.write_bytes(payload)
    result = call("storage_upload", local_path=str(source))
    assert result == {"name": source.name + ".age", "link": "offline"}
    encrypted = cloud / result["name"]
    with encrypted.open("rb") as f:
        assert f.readline() == b"age-encryption.org/v1\n"
    dest = tmp_path / "out"
    dest.mkdir()
    assert call("storage_download", file_name=encrypted.name, local_dest=str(dest)) == str(dest / source.name)
    assert (dest / source.name).read_bytes() == payload
    assert list(dest.iterdir()) == [dest / source.name]


@pytest.mark.parametrize("failure", ["tamper", "truncate", "wrong-key"])
def test_failed_decryption_preserves_destination(failure, tmp_path, cloud, keys, monkeypatch):
    source = tmp_path / "payload"
    source.write_bytes(os.urandom(150000))
    call("storage_upload", local_path=str(source), encrypt=True)
    encrypted = cloud / "payload.age"
    if failure == "wrong-key":
        monkeypatch.setattr(config, "_CONFIG_DIR", tmp_path / "other")
        pq.generate_keys()
    else:
        with encrypted.open("r+b") as f:
            f.seek(-1, os.SEEK_END)
            if failure == "truncate":
                f.truncate()
            else:
                last = f.read(1)[0]
                f.seek(-1, os.SEEK_END)
                f.write(bytes([last ^ 1]))
    dest = tmp_path / "out"
    dest.mkdir()
    previous = dest / source.name
    previous.write_bytes(b"keep me")
    assert set(call("storage_download", file_name=encrypted.name, local_dest=str(dest), encrypt=True)) == {"error"}
    assert previous.read_bytes() == b"keep me"
    assert list(dest.iterdir()) == [previous]


def test_age_cli_interop_both_directions(cloud, keys, tmp_path):
    age = shutil.which("age")
    source = tmp_path / "notes"
    source.write_text("standalone age")
    call("storage_upload", local_path=str(source), encrypt=True)
    direct = subprocess.run([age, "-d", "-i", str(keys / pq.IDENTITY), str(cloud / "notes.age")],
                            check=True, capture_output=True)
    assert direct.stdout == source.read_bytes()
    with (cloud / "external.age").open("wb") as output:
        subprocess.run([age, "-R", str(keys / pq.RECIPIENT), str(source)],
                       stdout=output, stderr=subprocess.DEVNULL, check=True)
    saved = call("storage_download", file_name="external.age", local_dest=str(tmp_path), encrypt=True)
    assert Path(saved).read_bytes() == source.read_bytes()


def test_disabled_transfers_and_config_override(tmp_path, cloud, monkeypatch):
    source = tmp_path / "example.age"
    source.write_bytes(b"ordinary bytes\x00\xff")
    assert call("storage_upload", local_path=str(source)) == {"name": source.name, "link": "offline"}
    assert call("storage_download", file_name=source.name, local_dest=str(tmp_path)) == str(source)
    assert source.read_bytes() == (cloud / source.name).read_bytes() == b"ordinary bytes\x00\xff"
    config._CONFIG_DIR.mkdir()
    config._CONFIG_FILE.write_text("[pq]\nenabled = true\n")
    assert "error" in call("storage_upload", local_path=str(source))
    assert call("storage_upload", local_path=str(source), encrypt=False)["name"] == source.name
    monkeypatch.setenv("CLOUD_STORAGE_PQ", "0")
    assert call("storage_upload", local_path=str(source))["name"] == source.name


@pytest.mark.parametrize("locked", [False, True])
def test_unavailable_identity_keeps_ciphertext(tmp_path, cloud, locked):
    if locked:
        pq.key_dir().mkdir(parents=True)
        (pq.key_dir() / pq.LOCKED_IDENTITY).touch()
    encrypted = cloud / "safe.age"
    encrypted.write_bytes(b"keep these exact bytes")
    result = call("storage_download", file_name=encrypted.name, local_dest=str(tmp_path), encrypt=True)
    assert "Kept ciphertext" in result["message"]
    assert Path(result["path"]).read_bytes() == encrypted.read_bytes()
    assert not (tmp_path / "safe").exists()


def test_key_files_private_and_blocked_from_transfer(cloud, keys, tmp_path):
    for name in (pq.IDENTITY, pq.RECIPIENT):
        path = keys / name
        if os.name == "nt":
            import win32security as security
            info = security.GetNamedSecurityInfo(str(path), security.SE_FILE_OBJECT,
                                                 security.DACL_SECURITY_INFORMATION)
            acl = info.GetSecurityDescriptorDacl()
            assert acl.GetAceCount() == 1
            assert acl.GetAce(0)[2] == security.LookupAccountName(None, os.getlogin())[0]
        else:
            assert stat.S_IMODE(path.stat().st_mode) == 0o600
        alias = tmp_path / name
        alias.hardlink_to(path)
        for candidate in (path, alias):
            for enabled in (False, True):
                error = call("storage_upload", local_path=str(candidate), encrypt=enabled)
                assert set(error) == {"error"}
                assert "age1pq1" not in error["error"] and "AGE-SECRET-" not in error["error"]
    assert not list(cloud.iterdir())
    repeat = CliRunner().invoke(cli.chat, ["keygen"])
    assert repeat.exit_code != 0 and "already exists" in repeat.output


def test_refuses_classic_recipient(cloud, keys, tmp_path):
    (keys / pq.RECIPIENT).write_text("age1classic")
    source = tmp_path / "report"
    source.write_bytes(b"private")
    result = call("storage_upload", local_path=str(source), encrypt=True)
    assert set(result) == {"error"} and "age1classic" not in result["error"]
    assert not list(cloud.iterdir())


def test_nested_path_and_id_download_decrypt(tmp_path, cloud, keys):
    source = tmp_path / "ledger.csv"
    source.write_bytes(b"a,b\n1,2\n")
    call("storage_upload", local_path=str(source), remote_folder="Backups", encrypt=True)
    for ref in ("Backups/ledger.csv.age", "id:Backups/ledger.csv.age"):
        dest = tmp_path / ref.replace("/", "_").replace(":", "_")
        saved = call("storage_download", file_name=ref, local_dest=str(dest), encrypt=True)
        assert Path(saved) == dest / "ledger.csv"
        assert Path(saved).read_bytes() == source.read_bytes()
        assert list(dest.iterdir()) == [dest / "ledger.csv"]


def test_id_pointing_at_plain_file_is_not_decrypted(tmp_path, cloud, keys):
    (cloud / "plain.txt").write_bytes(b"not encrypted")
    dest = tmp_path / "d"
    saved = call("storage_download", file_name="id:plain.txt", local_dest=str(dest), encrypt=True)
    assert Path(saved).read_bytes() == b"not encrypted"
