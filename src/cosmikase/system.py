"""Small process boundary. Never source shell startup files or print user configuration."""

import hashlib
import os
import platform
import subprocess
import urllib.request
from pathlib import Path

from .model import Error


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


def download(url: str, expected: str) -> bytes:
    with urllib.request.urlopen(url, timeout=90) as response:
        if not response.geturl().startswith("https://"):
            raise Error("Refusing non-HTTPS redirect")
        data = response.read()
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
