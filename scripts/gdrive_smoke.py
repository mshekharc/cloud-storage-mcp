"""Live Google Drive round trip: create folder → upload → list → search → download → compare → trash.

Needs GDRIVE_CLIENT_ID/GDRIVE_CLIENT_SECRET (or GDRIVE_SERVICE_ACCOUNT_FILE). First run opens a
browser for consent. Works only inside a new folder named cloud-storage-mcp-smoke-<timestamp>,
which ends up in the Drive trash. Not part of the CI test suite.
"""
import filecmp
import os
import sys
import tempfile
import time

from cloud_storage_mcp.config import get_provider_creds
from cloud_storage_mcp.providers import GoogleDriveProvider


def main() -> int:
    c = get_provider_creds("gdrive")
    p = GoogleDriveProvider(c.get("client_id"), c.get("client_secret"), c.get("service_account_file"))
    info = p.get_storage_info()
    print("quota:", info)
    folder = f"cloud-storage-mcp-smoke-{int(time.time())}"
    created = p.create_folder(folder)
    print("folder:", created)
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "smoke.bin")
        with open(src, "wb") as f:
            f.write(os.urandom(3 * 1024 * 1024 + 17))  # crosses no chunk boundary but is non-trivial
        print("upload:", p.upload_file(src, f"id:{created['id']}"))
        listed = p.list_files(f"id:{created['id']}")
        assert [x["name"] for x in listed] == ["smoke.bin"], listed
        assert any(x["name"] == "smoke.bin" for x in p.search_files("smoke.bin"))
        out_dir = os.path.join(tmp, "out")
        got = p.download_file(f"id:{listed[0]['id']}", out_dir)
        assert filecmp.cmp(src, got, shallow=False), "downloaded bytes differ"
        print("download: identical", os.path.getsize(got), "bytes")
    assert p.delete_node(f"id:{created['id']}")
    print("trashed:", folder)
    print("SMOKE OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
