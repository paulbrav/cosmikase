"""Small process boundary. Never source shell startup files or print user configuration."""

import ctypes
import hashlib
import http.client
import os
import platform
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from .model import Error


def commands(home: Path, name: str) -> set[Path]:
    """Include broken links and the bin directory that will be active on next login."""
    entries = {Path(directory) / name for directory in os.get_exec_path()}
    entries.add(home / ".local/bin" / name)
    return {entry for entry in entries if entry.is_symlink() or entry.exists()}


def publish_directory(staged: Path, destination: Path) -> None:
    # Ordinary rename replaces empty directories. Publish atomically on Linux,
    # refusing even an empty directory created after the plan was reviewed.
    libc = ctypes.CDLL(None, use_errno=True)
    at_fdcwd, rename_noreplace = -100, 1
    if libc.renameat2(
        at_fdcwd, os.fsencode(staged), at_fdcwd, os.fsencode(destination), rename_noreplace
    ):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), destination.name)


def resolves_to(path: Path, expected: Path) -> bool:
    """Compare a live target to a canonical path. Python 3.12 raises RuntimeError on loops."""
    try:
        return path.resolve(strict=True) == expected
    except (OSError, RuntimeError):
        return False


def target() -> bool:
    info = platform.freedesktop_os_release()
    return (
        info["ID"] == "pop" and info.get("VERSION_ID") == "26.04" and platform.machine() == "x86_64"
    )


def run(
    *args: str, capture: bool = False, data: bytes | None = None, env: dict[str, str] | None = None
) -> str:
    result = subprocess.run(
        args, check=True, input=data, stdout=subprocess.PIPE if capture else None, cwd="/", env=env
    )
    return result.stdout.decode() if capture else ""


def _transient(exc: OSError | http.client.IncompleteRead) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        exc.close()
        return exc.code in {408, 429, 500, 502, 503, 504}
    cause = exc.reason if isinstance(exc, urllib.error.URLError) else exc
    return isinstance(cause, (TimeoutError, ConnectionError, http.client.IncompleteRead)) or (
        isinstance(cause, socket.gaierror) and cause.errno == socket.EAI_AGAIN
    )


def download(url: str, expected: str) -> bytes:
    if not url.startswith("https://"):
        raise Error("Expected HTTPS download")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=90) as response:
                if not response.geturl().startswith("https://"):
                    raise Error("Refusing non-HTTPS redirect")
                data = response.read()
            break
        except (OSError, http.client.IncompleteRead) as exc:
            if not _transient(exc) or attempt == 2:
                raise Error(f"Download failed for {url}. Check the connection and retry.") from exc
            delay = 2**attempt
            print(f"Download interrupted. Retrying in {delay}s.", file=sys.stderr)
            time.sleep(delay)
    if hashlib.sha256(data).hexdigest() != expected:
        raise Error(f"Checksum mismatch for {url}")
    return data


def installed() -> dict[str, str]:
    lines = run(
        "/usr/bin/dpkg-query",
        "-W",
        "-f=${db:Status-Status}\\t${Package}\\t${Version}\\t${Architecture}\\n",
        capture=True,
    )
    result = {}
    for line in lines.splitlines():
        status, name, version, arch = line.split("\t")
        if status == "installed" and arch in ("amd64", "all"):
            result[name] = version
    return result


def flatpaks() -> dict[str, str]:
    if not Path("/usr/bin/flatpak").is_file():
        return {}
    rows = run("/usr/bin/flatpak", "list", "--app", "--columns=application,version", capture=True)
    return {
        line.partition("\t")[0].strip(): line.partition("\t")[2].strip()
        for line in rows.splitlines()
        if line.strip()
    }


def clean_env(home: Path) -> dict[str, str]:
    return {
        "HOME": str(home),
        "PATH": "/usr/bin:/bin",
        "LANG": "C.UTF-8",
        "USER": os.environ.get("USER", "user"),
    }
