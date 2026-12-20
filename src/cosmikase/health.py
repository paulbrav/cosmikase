"""Opt-in command checks from a fresh login. Never run shell wrappers or print process output."""

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import agent_profile, external, system, tools
from .model import Item

BIN = Path("/usr/bin")
DOCKER_PLUGINS = Path("/usr/libexec/docker/cli-plugins")
OTHER_PLUGINS = (
    Path("/usr/local/lib/docker/cli-plugins"),
    Path("/usr/local/libexec/docker/cli-plugins"),
    Path("/usr/lib/docker/cli-plugins"),
)
BUILD = r"(?: \([^()\r\n]+\))?"
VERSION = r"\d+\.\d+\.\d+" + BUILD
BANNER = r"\d+\.\d+\.\d+.*(?:\n.*)*"
# Public command name, expected banner. Only package-owned commands in this
# allowlist are probed. The desktop, accounts and running services are separate.
SYSTEM_PROBES = {
    Item("apt", "git"): ("git", "git version " + VERSION),
    Item("apt", "jq"): ("jq", r"jq-\d+\.\d+.*"),
    Item("apt", "rsync"): ("rsync", r"rsync +version " + BANNER),
    Item("apt", "cosmic-term"): ("cosmic-term", "cosmic-term " + VERSION),
    Item("apt", "docker.io"): ("docker", r"Docker version \d+\.\d+.*"),
    Item("apt", "docker-compose-v2"): ("docker compose", r"Docker Compose version v?\d+\.\d+.*"),
    Item("apt", "docker-buildx"): ("docker buildx", r"github\.com/docker/buildx v?\d+\.\d+.*"),
    Item("apt", "podman"): ("podman", r"podman version \d+\.\d+.*"),
    Item("vendor", "tailscale"): ("tailscale", BANNER),
    Item("apt", "starship"): ("starship", "starship " + BANNER),
    Item("apt", "zoxide"): ("zoxide", r"zoxide v?\d+\.\d+.*"),
    Item("apt", "fzf"): ("fzf", r"\d+\.\d+.*"),
    Item("apt", "sqlite3"): ("sqlite3", r"\d+\.\d+\.\d+ .*"),
    Item("apt", "hyperfine"): ("hyperfine", r"hyperfine \d+\.\d+.*"),
    Item("apt", "gh"): ("gh", "gh version " + BANNER),
    Item("apt", "ripgrep"): ("rg", "ripgrep " + BANNER),
    Item("apt", "cmake"): ("cmake", "cmake version " + BANNER),
    Item("apt", "ninja-build"): ("ninja", VERSION),
    Item("apt", "just"): ("just", r"just \d+\.\d+.*"),
    Item("apt", "sccache"): ("sccache", r"sccache \d+\.\d+.*"),
}
COMMANDS = {
    **{item: (label,) for item, (label, _) in SYSTEM_PROBES.items()},
    Item("tools", "rust"): ("rustc", "cargo"),
    Item("tools", "node"): ("node", "npm"),
    Item("tools", "uv"): ("uv", "uvx"),
    **{Item("tools", name): (name,) for name in agent_profile.VERSIONS},
}
# npm 11.21.3 in the checksum-pinned Node archive. Its CLI loads other JS files.
NPM_TREE = "fc5ce90f19dea71e2f6c2f342066588bafeb85fc15ea31ce244cee1c82d8e8bf"
LOGIN = "Missing from PATH. Sign out and back in, then check PATH."
SHADOWED = "Unexpected PATH entry. Review command locations before retrying."
CHANGED = "Installation changed. Review the selected profile and run verify again."


def _npm_verified(root: Path) -> bool:
    if not system.resolves_to(root, root):
        return False
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*"), key=bytes):
        if path.is_symlink():
            return False
        if path.is_dir():
            continue
        if not path.is_file():
            return False
        digest.update(bytes(path.relative_to(root)) + b"\0")
        with path.open("rb") as stream:
            digest.update(hashlib.file_digest(stream, "sha256").digest())
    return digest.hexdigest() == NPM_TREE


def _version(binary: Path, pattern: str, *args: str | Path) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        env = {
            "HOME": tmp,
            "PATH": "/usr/bin:/bin",
            "LANG": "C.UTF-8",
            "CARGO_NET_OFFLINE": "true",
            "UV_OFFLINE": "1",
            "NPM_CONFIG_OFFLINE": "true",
            "NPM_CONFIG_UPDATE_NOTIFIER": "false",
            "DOCKER_HOST": f"unix://{tmp}/no-daemon.sock",
            "GH_NO_UPDATE_NOTIFIER": "1",
            "GH_PROMPT_DISABLED": "1",
        }
        try:
            result = subprocess.run(
                [binary, *(args or ("--version",))],
                env=env,
                cwd=tmp,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=10,
                check=True,
            )
        except (OSError, subprocess.SubprocessError):
            return "Launch failed. Check dependencies and retry."
    if not re.fullmatch(pattern, result.stdout.strip().decode("ascii", errors="replace")):
        return "Unexpected version. Review the installation."
    return "ready"


def _visible(name: str, *targets: Path) -> str:
    command = shutil.which(name)
    if not command:
        return LOGIN
    path = Path(command)
    if not path.is_absolute() or not any(system.resolves_to(path, target) for target in targets):
        return SHADOWED
    return ""


def _packaged(path: Path) -> bool:
    if not path.is_file() or not os.access(path, os.X_OK) or not system.resolves_to(path, path):
        return False
    info = path.stat()
    if info.st_uid != 0 or info.st_mode & 0o022:
        return False
    with path.open("rb") as stream:
        return stream.read(4) == b"\x7fELF"


def _system_command(home: Path, item: Item) -> str:
    label, pattern = SYSTEM_PROBES[item]
    name, _, plugin = label.partition(" ")
    target = BIN / name
    if error := _visible(name, target):
        if error == LOGIN and not target.is_file():
            return f"Missing {name}. Check the system package."
        return error
    if not _packaged(target):
        return f"Review the packaged {name} executable."
    if plugin:
        # Bypass Docker's dynamic plugin lookup and never launch a user replacement.
        config = Path(os.getenv("DOCKER_CONFIG") or home / ".docker")
        path = DOCKER_PLUGINS / f"docker-{plugin}"
        if not config.is_absolute():
            return "Review the DOCKER_CONFIG path."
        for directory in (config / "cli-plugins", *OTHER_PLUGINS):
            candidate = directory / path.name
            if (candidate.is_symlink() or candidate.exists()) and not system.resolves_to(
                candidate, path
            ):
                return "Review Docker plugin overrides before checking this command."
        if not _packaged(path):
            return f"Review the {item.name} package and plugin path."
        return _version(path, pattern, "version")
    if name == "tailscale":
        return _version(target, pattern, "version", "--daemon=false")
    return _version(target, pattern)


def _node(home: Path, pin: external.Approval | None) -> dict[str, str]:
    version = "v" + pin.version if pin else tools.NODE
    root = home / ".nvm/versions/node" / version
    node = root / "bin/node"
    script = root / tools.NPM_CLI
    npm = script.parent.parent
    status = _visible("node", node) or _version(node, re.escape(version))
    npm_status = _visible("npm", script)
    if status != "ready":
        npm_status = "Check Node first."
    elif not npm_status:
        if not _npm_verified(npm):
            npm_status = "Review the npm package before checking npm --version manually."
        else:
            npm_status = _version(
                node,
                r"11\.21\.3",
                "--no-global-search-paths",
                "--permission",
                f"--allow-fs-read={npm}",
                script,
                "--version",
            )
    return {"node": status, "npm": npm_status}


def _probe(home: Path, item: Item, state: str, pin: external.Approval | None) -> dict[str, str]:
    names = COMMANDS[item]
    name = item.name
    if item in SYSTEM_PROBES:
        return {names[0]: _system_command(home, item)}
    if (state == "external") != (pin is not None):
        return dict.fromkeys(names, CHANGED)
    if name in agent_profile.VERSIONS:
        status = agent_profile.check_cli(home, name, pin).health
        if status == "missing-from-path":
            status = LOGIN
        elif status != "ready":
            status += ". Check the command path and approved version."
        return {name: status}
    if name == "rust":
        directory = tools.rust_bin(home)
        if not directory or not tools.rust_verified(home):
            return dict.fromkeys(
                names, "Review the Rust toolchain, then check rustc --version and cargo --version."
            )
        default = directory.parent.name
        if os.environ.get("RUSTUP_TOOLCHAIN", "") not in {
            "",
            default,
            default.removesuffix("-x86_64-unknown-linux-gnu"),
        }:
            return dict.fromkeys(names, "Check the default in a login without RUSTUP_TOOLCHAIN.")
        return {
            n: _visible(n, Path("/usr/bin/rustup"), directory / n)
            or _version(directory / n, n + " " + VERSION)
            for n in names
        }

    # Recheck pins immediately before launch. Never fall back from an approval.
    if pin:
        if external.status(home, name, pin) != "external":
            return dict.fromkeys(names, CHANGED)
    elif tools.status(home, name) != "ok":
        return dict.fromkeys(names, CHANGED)
    if name == "node":
        return _node(home, pin)
    paths = (
        (Path(pin.binary), Path(pin.uvx_binary))
        if pin
        else tuple(home / ".local/bin" / n for n in names)
    )
    version = re.escape(pin.version) + BUILD if pin else VERSION
    return {
        n: _visible(n, path) or _version(path, n + " " + version)
        for n, path in zip(names, paths, strict=True)
    }


def check(
    home: Path, states: dict[Item, str], approvals: dict[str, external.Approval]
) -> dict[str, str]:
    """Return launch outcomes for selected commands only. Account access is separate."""
    results = {}
    supported = os.geteuid() != 0 and system.target()
    for item, names in COMMANDS.items():
        if item not in states:
            continue
        if not supported:
            results.update(dict.fromkeys(names, "Use a regular account on Pop!_OS 26.04 x86_64."))
        elif states[item] not in {"managed", "external"}:
            results.update(dict.fromkeys(names, "Resolve the installation issue first."))
        else:
            try:
                results.update(_probe(home, item, states[item], approvals.get(item.name)))
            except (OSError, ValueError):
                results.update(dict.fromkeys(names, CHANGED))
    return results
