# Post-quantum client-side encryption

Status: added in 0.3.0. The feature is opt-in and off by default.

## Why

Mega.nz, Box, OneDrive and Google Drive all protect file keys and transport with classical public-key cryptography (RSA, X25519/ECDH). An attacker who records that traffic or ciphertext today could decrypt it later with a large quantum computer. This is the "harvest now, decrypt later" threat. MEGA, for example, uses RSA-2048 for share keys, and as of December 2026 its web and API endpoints negotiate X25519 only (see meganz/sdk#2778).

cloud-storage-mcp can encrypt each file **on your machine before it leaves**. Whatever the provider does, it then stores only ciphertext that is protected by a hybrid post-quantum key exchange.

## Design choice: the official `age` tool

| Option | Decision |
|---|---|
| Write our own ML-KEM + AEAD construction | Rejected. No home-made cryptography. |
| A Python ML-KEM library plus a custom file format | Rejected. Files would be readable only with this tool, and the format would be unreviewed. |
| **The `age` file format with native post-quantum recipients, using the official `age` binary** | **Chosen** |

- **Native post-quantum support:** age v1.3.0 added native post-quantum recipients (`age1pq1…`, identities `AGE-SECRET-KEY-PQ-1…`), built on HPKE with a hybrid **ML-KEM-768 + X25519** KEM. Since age v1.4.0, post-quantum is the default.
- **Content encryption:** age encrypts content in authenticated 64 KiB chunks (ChaCha20-Poly1305 STREAM). Truncation or tampering is detected, and the plaintext is written to its final location only after the last chunk verifies.
- **Interoperability:** files can always be decrypted **without this tool**, with `age -d -i identity.txt file.age`. The test suite checks this in both directions.
- **Version requirement:** we require `age` / `age-keygen` **v1.3.0 or newer** on `PATH`. CI pins v1.4.0 by SHA-256.

## Usage

```bash
pip install "cloud-storage-mcp[pq]"   # the extra adds pywin32 on Windows, for key-file ACLs
# install age >= 1.3.0 from https://github.com/FiloSottile/age/releases and put it on PATH
cloud-storage keygen                  # or: cloud-storage keygen --passphrase
```

Enable it in one of three ways (the most specific wins):

1. Per call: the `encrypt: true|false` parameter on `storage_upload` / `storage_download`.
2. Environment: `CLOUD_STORAGE_PQ=1` (or `0`).
3. Config: `[pq] enabled = true` in `~/.config/cloud-storage-mcp/config`.

**Upload** encrypts `report.pdf` and stores `report.pdf.age`.

**Download** of an `.age` file (by name, by nested path, or by `id:<fileId>` on Google Drive) decrypts it to `report.pdf`. If no usable identity is available, for example because it is passphrase-protected and the session is non-interactive, the ciphertext is saved unchanged and the tool says so.

## Keys

- **Location:** keys live in `~/.config/cloud-storage-mcp/pq/` (`identity.txt` or `identity.age`, and `recipient.txt`).
  - On POSIX the directory is `0700` and the files are `0600`.
  - On Windows the directory has a protected ACL that grants access to the current user only.
- **Never exposed:** keys are never uploaded, logged or returned by a tool. Uploading or downloading any path inside the key directory, including through hard links, is refused.
- **Location checks:** `keygen` refuses to run inside a Git checkout, and refuses to overwrite an existing key directory.
- **Back up your identity.** If it is lost, every `.age` file is unrecoverable. No one can recover it for you.

## What is and is not protected

| Protected | Not protected |
|---|---|
| File contents | File and folder names (apart from the added `.age` suffix) |
| Integrity of file contents | File sizes (ciphertext is about the plaintext size + ~0.1%) |
| | Timestamps, folder structure, and sharing metadata kept by the provider |
| | The provider's own TLS and account security |
