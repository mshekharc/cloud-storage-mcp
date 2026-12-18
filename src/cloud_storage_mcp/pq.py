"""Local key management and streaming file encryption using the official age CLI."""

import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from . import config

AGE_MIN_VERSION = (1, 3, 0)  # native post-quantum (age1pq1) recipients arrived in age v1.3.0
IDENTITY = "identity.txt"
LOCKED_IDENTITY = "identity.age"
RECIPIENT = "recipient.txt"


def key_dir() -> Path:
    return config._CONFIG_DIR / "pq"


def guard_key_path(path: Path) -> None:
    directory = key_dir().resolve()
    resolved = path.resolve()
    if resolved.is_relative_to(directory) or any(
        p.parent == directory.parent and p.name.startswith(".pq-keygen-")
        for p in (resolved, *resolved.parents)
    ):
        raise ValueError("Cloud transfers cannot access the PQ key directory.")
    if directory.exists() and resolved.is_file():
        for name in (IDENTITY, LOCKED_IDENTITY, RECIPIENT):
            key = directory / name
            if key.exists() and resolved.samefile(key):
                raise ValueError("Cloud transfers cannot access PQ key files.")


def private_directory(directory: Path) -> None:
    """Restrict a newly created empty directory before writing sensitive data."""
    if os.name != "nt":
        directory.chmod(0o700)
        return
    try:
        import ntsecuritycon
        import win32api
        import win32security as security
    except ImportError:
        raise RuntimeError("Install cloud-storage-mcp[pq] for Windows ACL support.") from None
    token = security.OpenProcessToken(win32api.GetCurrentProcess(), security.TOKEN_QUERY)
    try:
        owner = security.GetTokenInformation(token, security.TokenUser)[0]
    finally:
        token.Close()
    acl = security.ACL()
    inherit = ntsecuritycon.OBJECT_INHERIT_ACE | ntsecuritycon.CONTAINER_INHERIT_ACE
    acl.AddAccessAllowedAceEx(security.ACL_REVISION, inherit, ntsecuritycon.FILE_ALL_ACCESS, owner)
    security.SetNamedSecurityInfo(
        str(directory), security.SE_FILE_OBJECT,
        security.DACL_SECURITY_INFORMATION | security.PROTECTED_DACL_SECURITY_INFORMATION,
        None, None, acl, None,
    )


def _binary(name: str) -> str:
    path = shutil.which(name)
    if path:
        version = subprocess.run([path, "--version"], capture_output=True, check=False)
        match = re.fullmatch(rb"v(\d+)\.(\d+)\.(\d+)", version.stdout.strip())
        if version.returncode == 0 and match and tuple(map(int, match.groups())) >= AGE_MIN_VERSION:
            return path
    need = "v" + ".".join(map(str, AGE_MIN_VERSION))
    raise RuntimeError(f"Install the official {name} {need} or newer on PATH for PQ encryption "
                       "(https://github.com/FiloSottile/age/releases).")


def _run(args, *, stdout, data=None, terminal_errors=False):
    # age diagnostics can contain the full recipient. Never return them to a tool.
    result = subprocess.run(args, input=data, stdout=stdout,
                            stdin=subprocess.DEVNULL if data is None else None,
                            stderr=None if terminal_errors else subprocess.DEVNULL)
    if result.returncode:
        raise ValueError("age operation failed. Check the key, input file and passphrase.")
    return result.stdout


def _recipient(data: bytes) -> bytes:
    value = data.strip()
    if not re.fullmatch(rb"age1pq1[023456789acdefghjklmnpqrstuvwxyz]+", value):
        raise ValueError("Expected one native age post-quantum recipient.")
    return value + b"\n"


def generate_keys(passphrase: bool = False) -> Path:
    directory = key_dir().resolve()
    if any((parent / ".git").exists() for parent in (directory, *directory.parents)):
        raise ValueError("The PQ key directory must be outside a Git checkout.")
    if directory.exists():
        raise FileExistsError("PQ key directory already exists. Back it up before key rotation.")
    keygen = _binary("age-keygen")
    directory.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".pq-keygen-", dir=directory.parent) as staging:
        stage = Path(staging)
        private_directory(stage)
        identity = _run([keygen, "-pq"], stdout=subprocess.PIPE)
        public = _recipient(_run([keygen, "-y"], data=identity, stdout=subprocess.PIPE))
        name = LOCKED_IDENTITY if passphrase else IDENTITY
        if passphrase:
            with (stage / name).open("xb") as output:
                _run([_binary("age"), "-p"], data=identity, stdout=output, terminal_errors=True)
        else:
            (stage / name).write_bytes(identity)
        (stage / RECIPIENT).write_bytes(public)
        if os.name != "nt":
            for path in stage.iterdir():
                path.chmod(0o600)
        stage.rename(directory)
    return directory


def encrypt_file(source: Path, target: Path) -> None:
    try:
        with (key_dir() / RECIPIENT).open("rb") as key:
            public = key.read(4097)
    except FileNotFoundError:
        raise ValueError("PQ recipient missing. Run cloud-storage keygen first.") from None
    if len(public) > 4096:
        raise ValueError("Invalid PQ recipient file.")
    with target.open("xb") as output:
        _run([_binary("age"), "-R", "-", str(source.absolute())],
             data=_recipient(public), stdout=output)


def decrypt_file(source: Path, target: Path, identity: Path) -> None:
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as output:
        _run([_binary("age"), "-d", "-i", str(identity), str(source.absolute())], stdout=output)
