"""Read-only checks for guided setup. Only an approved install may probe the network."""

import os
import shutil
import socket
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import getproxies, proxy_bypass

from . import apt, flatpak, sources, system, tools
from .model import FILES, Item

LOCKS = (
    Path("/var/lib/dpkg/lock-frontend"),
    Path("/var/lib/dpkg/lock"),
    Path("/var/lib/apt/lists/lock"),
    Path("/var/cache/apt/archives/lock"),
)
MIB = 1024**2


def _destinations(missing: list[Item]) -> set[str]:
    destinations = {".local/state/cosmikase"}
    for item in missing:
        if item.kind == "files":
            destinations.add(str(Path(FILES[item.name]).parent))
        elif item.kind == "flatpak":
            destinations.add(".local/share/flatpak")
        elif item.kind == "tools":
            if item.name != "rust":
                destinations.add(".local/bin")
            if item.name in {"node", "codex"}:
                destinations.add(".local/share/cosmikase")
            if item.name == "node":
                destinations.update((".nvm/versions/node", ".nvm/alias"))
            if item.name == "codex":
                destinations.add(tools.CODEX_ROOT)
    return destinations


def _writable(home: Path, relative: str) -> bool:
    # Check the nearest existing directory without a probe file or following a link.
    parent = home
    try:
        for part in Path(relative).parts:
            path = parent / part
            if path.is_symlink():
                return False
            if not path.exists():
                break
            parent = path
        return parent.is_dir() and os.access(parent, os.W_OK | os.X_OK)
    except OSError:
        return False


def _space(home: Path, missing: list[Item]) -> list[tuple[str, int, int]]:
    # Startup headroom only. Dependencies and shared runtimes are resolved at install time.
    kinds = {i.kind for i in missing}
    floor = 128 if kinds & {"tools", "flatpak"} else 1
    # Conservative starting allowances below the installed sizes measured
    # in a clean Pop 26 guest. Exclude payloads that only need launcher repair.
    payloads = {
        "rust": (".rustup", 1400),
        "node": (tools.NODE_DIR, 180),
        "uv": (".local/bin/uv", 50),
        "codex": (tools.CODEX_ROOT, 380),
    }
    fresh = sum(
        size
        for name, (path, size) in payloads.items()
        if Item("tools", name) in missing and not (home / path).exists()
    )
    floor = max(floor, fresh)
    checks = [("home", shutil.disk_usage(home).free, floor)]
    if kinds & {"apt", "vendor"}:
        checks.append(("system", min(shutil.disk_usage(p).free for p in ("/", "/var")), 128))
    return checks


def summary(home: Path, states: dict[Item, str]) -> list[str]:
    missing = [i for i, state in states.items() if state == "missing"]
    try:
        checks = _space(home, missing)
    except OSError:
        return ["Free space unavailable. Check that home and system volumes are mounted."]
    lines = [
        f"{label.capitalize()} has {free // MIB:,} MiB free (startup minimum {floor} MiB)."
        for label, free, floor in checks
    ]
    if any(i.kind != "files" for i in missing):
        lines.append("Downloads may need more space. Network checks start after approval.")
    return lines


def _busy() -> bool:
    # These files normally persist even while idle. Check device and inode, never take the lock.
    keys = set()
    for path in LOCKS:
        try:
            st = path.stat()
        except FileNotFoundError:
            continue
        keys.add(f"{os.major(st.st_dev):02x}:{os.minor(st.st_dev):02x}:{st.st_ino}")
    return any(
        keys.intersection(row.split()) for row in Path("/proc/locks").read_text().splitlines()
    )


def _packages() -> list[str]:
    if not all(os.access(cmd, os.X_OK) for cmd in (apt.APT, apt.SUDO, "/usr/bin/dpkg")):
        return ["Restore the system apt-get, dpkg and sudo commands before installing packages."]
    try:
        if any(os.statvfs(p).f_flag & os.ST_RDONLY for p in ("/", "/var")):
            return ["The system volume is read-only. Check the mounts before installing packages."]
        if _busy():
            return ["Another package operation is active. Wait for it to finish and retry."]
        audit = subprocess.run(
            ["/usr/bin/dpkg", "--audit"],
            cwd="/",
            env=system.clean_env(Path("/")),
            timeout=30,
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.SubprocessError):
        return ["Cannot check package health. Inspect dpkg --audit and the system locks."]
    if audit.stdout.strip():
        return ["Unfinished package work. Review dpkg --audit and finish repairs before retrying."]
    return []


def _providers(home: Path, missing: list[Item]) -> set[str]:
    urls: set[str] = set()
    for item in missing:
        if item.kind == "vendor":
            channel = apt.CHANNELS[item.name]
            urls.update((channel.url, channel.key_url))
        elif item.kind == "flatpak":
            urls.add(flatpak.URL)
        elif item.kind == "tools":
            if item.name == "rust":
                urls.add("https://static.rust-lang.org")
            elif item.name == "node":
                if tools.NVM.state(home) != "ok":
                    urls.add(tools.NVM.url)
                if not (home / tools.NODE_DIR).exists():
                    urls.add(tools.NODE_URL)
            elif item.name != "codex" or tools.ARCHIVES["codex"].state(home) != "ok":
                urls.add(tools.ARCHIVES[item.name].url)
    if any(i.kind in {"apt", "vendor"} for i in missing):
        # Do not require the stock mirror on systems using a replacement.
        mirror = "http://apt.pop-os.org"
        for fields in sources.matching(mirror, Path("/"), Path("/etc/apt")):
            for uri in fields.get("uris", mirror).split():
                address = urlsplit(uri)
                if address.hostname == "apt.pop-os.org" and address.scheme in {"http", "https"}:
                    urls.add(f"{address.scheme}://apt.pop-os.org")
    return {f"{urlsplit(url).scheme}://{urlsplit(url).netloc}" for url in urls}


def _reachable(url: str) -> bool:
    # No HTTP request, credentials, settings or package names are sent.
    target = urlsplit(url)
    proxy = getproxies().get(target.scheme)
    try:
        if proxy and not proxy_bypass(target.netloc):
            target = urlsplit(proxy if "://" in proxy else "http://" + proxy)
        if not target.hostname:
            return False
        address = (target.hostname, target.port or (443 if target.scheme == "https" else 80))
    except ValueError:
        return False
    for attempt in range(2):
        try:
            with socket.create_connection(address, timeout=3):
                return True
        except (OSError, UnicodeError):
            if not attempt:
                time.sleep(0.5)
    return False


def check(home: Path, states: dict[Item, str], *, online: bool = False) -> list[str]:
    issues = []
    if not system.target():
        issues.append("Use Pop!_OS 26.04 x86_64 for installation.")
    if os.geteuid() == 0:
        issues.append("Run setup as your ordinary user without sudo.")
    if not _writable(home, "."):
        issues.append("Check that your home directory is mounted and writable.")
    if issues:
        return issues
    missing = [i for i, state in states.items() if state == "missing"]
    for directory in sorted(_destinations(missing)):
        if not _writable(home, directory):
            issues.append(f"Check permissions and links at ~/{directory} before continuing.")
    try:
        for label, free, floor in _space(home, missing):
            if free < floor * MIB:
                issues.append(f"Free up space on the {label} volume to leave at least {floor} MiB.")
    except OSError:
        issues.append("Check that home and system volumes are mounted before retrying.")
    if any(i.kind in {"apt", "vendor"} for i in missing):
        issues.extend(_packages())
    if online and not issues and "conflict" not in states.values():
        try:
            providers = _providers(home, missing)
        except (OSError, ValueError):
            return ["Cannot read package sources. Review the APT configuration before retrying."]
        for url in sorted(providers):
            if not _reachable(url):
                return [f"Cannot reach {url}. Check your network or proxy and retry setup."]
    return issues
