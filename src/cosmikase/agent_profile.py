"""Explicit post-login probes. Planning and ordinary verification never run a CLI."""

import configparser
import hashlib
import json
import os
import re
import subprocess
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

from . import apt, external, files, system, tools
from .model import Error

# Match only the vendor's version line. Never echo other process output.
VERSIONS = {
    "codex": ("0.179.0", r"codex-cli (\d+\.\d+\.\d+)"),
    "claude": ("2.1.353", r"(\d+\.\d+\.\d+) \(Claude Code\)"),
    "agy": ("1.6.1", r"(\d+\.\d+\.\d+)"),
}
DESKTOPS = ("chatgpt", "antigravity")


@dataclass(frozen=True)
class Check:
    health: str
    provider: str = "unknown"
    version: str | None = None


def _version(binary: Path, name: str) -> str | None:
    # Only the native, reviewed binary runs. No shell wrapper, inherited credentials,
    # provider configuration, desktop or project working directory.
    with tempfile.TemporaryDirectory() as tmp:
        env = {
            "HOME": tmp,
            "PATH": "/usr/bin:/bin",
            "LANG": "C.UTF-8",
            "AGY_CLI_DISABLE_AUTO_UPDATE": "true",
            "DISABLE_AUTOUPDATER": "1",
        }
        try:
            run = subprocess.run(
                [binary, "--version"],
                env=env,
                cwd=tmp,
                timeout=15,
                check=True,
                stdin=subprocess.DEVNULL,
                capture_output=True,
            )
        except (OSError, subprocess.SubprocessError):
            return None
    output = (run.stdout or run.stderr).strip().decode("ascii", errors="replace")
    match = re.fullmatch(VERSIONS[name][1], output)
    return match.group(1) if match else None


def _commands(name: str) -> set[Path]:
    candidates = {Path(d) / name for d in os.get_exec_path()}
    return {p for p in candidates if p.exists() or p.is_symlink()}


def check_cli(home: Path, name: str, approval: external.Approval | None) -> Check:
    visible = _commands(name)
    if not visible:
        return Check("missing-from-path")
    if any(not p.is_absolute() or not p.is_file() or not os.access(p, os.X_OK) for p in visible):
        return Check("invalid-entry")
    if len({p.resolve() for p in visible}) != 1:
        return Check("duplicate")
    status = external.status(home, name, approval)
    entry = next(iter(visible))
    if approval and status == "external":
        binary = Path(approval.binary)
        provider = "external-wrapper" if approval.wrapper else "external"
        expected = approval.version
    elif status is None and tools.status(home, name) == "ok":
        binary = home / tools.CODEX_ROOT / "bin/codex" if name == "codex" else entry
        provider = "managed-wrapper" if name == "codex" else "managed"
        expected = VERSIONS[name][0]
    else:
        with entry.open("rb") as stream:
            return Check("unapproved-wrapper" if stream.read(2) == b"#!" else "conflict")
    version = _version(binary, name)
    if not version:
        return Check("launch-failed", provider)
    return Check("ready" if version == expected else "version-changed", provider, version)


def _entries(home: Path, names: tuple[str, ...]) -> set[Path]:
    data = os.getenv("XDG_DATA_HOME") or str(home / ".local/share")
    roots = [data, *(os.getenv("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")]
    return {
        path
        for root in roots
        if Path(root).is_absolute()
        for filename in names
        if (path := Path(root) / "applications" / filename).is_symlink() or path.exists()
    }


def _native(binary: Path) -> bool:
    if not binary.is_file() or binary.is_symlink() or not os.access(binary, os.X_OK):
        return False
    with binary.open("rb") as stream:
        header = stream.read(20)
    return header[:6] == b"\x7fELF\x02\x01" and header[18:20] == b"\x3e\x00"


def _valid_entry(path: Path, executable: str) -> bool:
    """Accept a visible direct launcher. Do not evaluate shell commands or expand fields."""
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 64 * 1024:
        return False
    parser = configparser.ConfigParser(interpolation=None, delimiters=("=",))
    parser.optionxform = lambda optionstr: optionstr
    try:
        parser.read_string(path.read_text(encoding="utf-8"))
        entry = parser["Desktop Entry"]
    except (configparser.Error, KeyError, UnicodeError):
        return False
    command = entry.get("Exec", "")
    return (
        not parser.defaults()
        and entry.get("Type") == "Application"
        and bool(entry.get("Name"))
        and all(
            entry.get(k, "false") == "false" for k in ("Hidden", "NoDisplay", "DBusActivatable")
        )
        and "OnlyShowIn" not in entry
        and "NotShowIn" not in entry
        and entry.get("TryExec", executable) == executable
        and command in (executable, f"{executable} %U", f'"{executable}"')
    )


# The top-level version file belongs to Electron. Identify the reviewed app
# payload by its own digest alongside the native Linux executable.
AG_APP = ".local/opt/Antigravity-x64"
AG_BINARY_SHA256 = "3ba9114b7fbaafaf548f72c5d1bc86b7dc81098a85361784359c2c1199625bfc"
AG_ASAR_SHA256 = "bbf8e02cfd449ce29ea0f3276dfc536150321ea5c385bf1d95a436a464961d05"

CHATGPT_REPO = "https://persistent.oaistatic.com/codex-app-prod/linux/deb"
CHATGPT_KEY = "usr/share/keyrings/chatgpt-archive-keyring.gpg"
CHATGPT_LAUNCHER_SHA256 = "8f983245c6c07070e2cdc480be50ec239e0f18ee36069126649d0692595c86ad"
CHATGPT_KEY_SHA256 = "e8851412e552bdda220e0c88bbb3e6e2af46d4240b40ed0230cf167e7a60499c"


def _chatgpt_channel(root: Path) -> bool:
    key = root / CHATGPT_KEY
    sources = root / "etc/apt"
    source = sources / "sources.list.d/chatgpt.sources"
    if any(not path.is_file() or path.is_symlink() for path in (key, source)):
        return False
    lines = [line for line in source.read_text().splitlines() if not line.startswith("#")]
    return (
        lines
        == [
            "X-Repolib-Name: ChatGPT",
            "Types: deb",
            f"URIs: {CHATGPT_REPO}",
            "Suites: stable",
            "Components: main",
            "Architectures: amd64",
            f"Signed-By: /{CHATGPT_KEY}",
        ]
        and hashlib.sha256(key.read_bytes()).hexdigest() == CHATGPT_KEY_SHA256
        and not apt.duplicate(CHATGPT_REPO, source, sources)
    )


def _chatgpt_launcher(root: Path) -> bool:
    # The official .desktop uses a bare command and the .deb ships a shell launcher.
    launcher = root / "usr/lib/chatgpt/codex-launcher"
    targets = {path.resolve() for path in _commands("chatgpt")}
    return (
        targets == {launcher}
        and (root / "usr/bin/chatgpt").resolve() == launcher
        and launcher.is_file()
        and os.access(launcher, os.X_OK)
        and hashlib.sha256(launcher.read_bytes()).hexdigest() == CHATGPT_LAUNCHER_SHA256
    )


def check_desktop(home: Path, name: str, root: Path = Path("/")) -> Check:
    if name == "chatgpt":
        entries = _entries(home, ("chatgpt.desktop", "codex.desktop"))
        provider = "vendor-apt"
    else:
        entries = _entries(home, ("antigravity-app.desktop", "Antigravity.desktop"))
        provider = "manual-archive"
    if len(entries) != 1:
        return Check("duplicate" if entries else "missing-entry", provider)
    entry = entries.pop()
    if name == "chatgpt":
        version = system.installed().get("chatgpt")
        if not version or not re.fullmatch(r"\d+\.\d+\.\d+", version):
            return Check("missing-package", provider)
        if not _chatgpt_channel(root):
            return Check("check-channel", provider, version)
        if entry != root / "usr/share/applications/chatgpt.desktop":
            return Check("unexpected-entry", provider, version)
        if not _chatgpt_launcher(root):
            return Check("check-launcher", provider, version)
        executable = "chatgpt"
        binary = root / "usr/lib/chatgpt/ChatGPT"
    else:
        if (
            files.inspect(home, f"{AG_APP}/antigravity-app", AG_BINARY_SHA256, True) != "ok"
            or files.inspect(home, f"{AG_APP}/resources/app.asar", AG_ASAR_SHA256) != "ok"
        ):
            return Check("check-archive", provider)
        binary = home / AG_APP / "antigravity-app"
        executable = str(binary)
        version = "2.42.0"
    if not _valid_entry(entry, executable) or not _native(binary):
        return Check("invalid-entry", provider, version)
    return Check("ready", provider, version)


def report(desktops: list[str], pins: Path | None, machine: bool) -> int:
    if os.geteuid() == 0:
        raise Error("Check agents as an ordinary user after login")
    supported = system.target()
    home = Path.home().resolve()
    approvals = external.load(pins)
    checks = {
        name: check_cli(home, name, approvals.get(name)) if supported else Check("unsupported")
        for name in VERSIONS
    }
    for name in dict.fromkeys(desktops):
        checks[name] = check_desktop(home, name) if supported else Check("unsupported")
    if machine:
        print(
            json.dumps(
                {
                    "supported": supported,
                    "installation": {key: asdict(value) for key, value in checks.items()},
                    "sign_in": dict.fromkeys(checks, "manual-unchecked"),
                },
                sort_keys=True,
            )
        )
    else:
        for name, check in checks.items():
            print(f"{name:13} {check.health:20} {check.provider:18} {check.version or '-'}")
        print("Sign-in is manual and unchecked for " + ", ".join(checks))
    return 0 if all(check.health == "ready" for check in checks.values()) else 1
