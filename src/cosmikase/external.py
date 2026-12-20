"""Read explicitly reviewed private pins. No execution, profile changes or success cache."""

import hashlib
import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from . import files, system, tools
from .model import Error

# Compare the version attested during review without launching an unknown command.
MINIMUM = {
    "codex": (0, 179, 0),
    "claude": (2, 1, 353),
    "agy": (1, 6, 1),
    "node": (24, 24, 0),
    "uv": (0, 11, 15),
}


@dataclass(frozen=True)
class Approval:
    version: str
    sha256: str
    binary: str = ""
    wrapper: str = ""
    wrapper_sha256: str = ""
    nvm_sha256: str = ""
    npm_sha256: str = ""
    uvx_binary: str = ""
    uvx_sha256: str = ""


def load(path: Path | None) -> dict[str, Approval]:
    if path is None:
        return {}
    if path.is_symlink() or not path.is_file():
        raise Error("Expected a regular external tools file")
    try:
        with path.open("rb") as stream:
            data = tomllib.load(stream)
    except ValueError as exc:
        raise Error("Invalid external tools TOML") from exc
    if not data or data.keys() - MINIMUM.keys():
        raise Error("Unknown or empty external tools selection")
    result = {}
    for name, fields in data.items():
        invalid = Error(f"Invalid external approval for {name}")
        if not isinstance(fields, dict):
            raise invalid
        required = {"version", "sha256"}
        if name == "node":
            required.update(("nvm_sha256", "npm_sha256"))
        elif name == "uv":
            required.update(("binary", "uvx_binary", "uvx_sha256"))
        else:
            required.add("binary")
            if "wrapper" in fields:
                required.update(("wrapper", "wrapper_sha256"))
        if fields.keys() != required:
            raise invalid
        for key, value in fields.items():
            if not isinstance(value, str):
                raise invalid
            if key.endswith("sha256") and not re.fullmatch("[a-f0-9]{64}", value):
                raise invalid
            if key == "version" and not re.fullmatch(r"[0-9]{1,6}(\.[0-9]{1,6}){2}", value):
                raise invalid
            if key in ("binary", "wrapper", "uvx_binary") and (
                not Path(value).is_absolute() or ".." in Path(value).parts or "\0" in value
            ):
                raise invalid
        result[name] = Approval(**fields)
    return result


def _matches(path: Path, digest: str, *, native: bool) -> bool:
    if not system.resolves_to(path, path) or not path.is_file() or not os.access(path, os.X_OK):
        return False
    with path.open("rb") as stream:
        if native:
            header = stream.read(20)
            if header[:6] != b"\x7fELF\x02\x01" or header[18:20] != b"\x3e\x00":
                return False
            stream.seek(0)
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


def _node(home: Path, pin: Approval) -> bool:
    version = "v" + pin.version
    root = home / ".nvm" / "versions/node" / version
    npm = root / "bin/npm"
    node = root / "bin/node"
    npm_cli = root / "lib/node_modules/npm/bin/npm-cli.js"
    for command, target in (("node", node), ("npm", npm_cli)):
        entries = system.commands(home, command)
        if any(not p.is_absolute() or not system.resolves_to(p, target) for p in entries):
            return False
    return (
        files.inspect(home, ".nvm/nvm.sh", pin.nvm_sha256) == "ok"
        and files.inspect(
            home, ".nvm/alias/default", hashlib.sha256(f"{version}\n".encode()).hexdigest()
        )
        == "ok"
        and _matches(node, pin.sha256, native=True)
        and npm.is_symlink()
        and os.readlink(npm) == "../lib/node_modules/npm/bin/npm-cli.js"
        and _matches(npm_cli, pin.npm_sha256, native=False)
        and files.inspect(home, tools.NVM_PROFILE, hashlib.sha256(tools.NVM_HOOK).hexdigest())
        != "conflict"
    )


def status(home: Path, name: str, approval: Approval | None) -> str | None:
    """Return None to inspect the managed recipe, never to ignore an invalid approval."""
    if name not in MINIMUM:
        return None
    if approval:
        version = tuple(map(int, approval.version.split(".")))
        if version < MINIMUM[name] or version[0] != MINIMUM[name][0]:
            return "conflict"
    if name == "node":
        configured = os.environ.get("NVM_DIR")
        if configured and Path(configured) != home / ".nvm":
            return "conflict"
        if not approval:
            return None
        return "external" if _node(home, approval) else "conflict"
    if name == "uv":
        if not approval:
            return None
        for command, path, digest in (
            ("uv", Path(approval.binary), approval.sha256),
            ("uvx", Path(approval.uvx_binary), approval.uvx_sha256),
        ):
            entries = system.commands(home, command)
            if not entries or any(
                not p.is_absolute() or not system.resolves_to(p, path) for p in entries
            ):
                return "conflict"
            if not _matches(path, digest, native=True):
                return "conflict"
        return "external"

    # A second executable could take precedence in a new shell when ~/.local/bin
    # is added to PATH. Never install over an unknown command or bless a broken link.
    local = home / ".local/bin" / name
    visible = system.commands(home, name)
    if not approval:
        return "conflict" if visible - {local} else None
    if not visible or any(not p.is_absolute() or not p.is_file() for p in visible):
        return "conflict"
    target = Path(approval.wrapper or approval.binary)
    if any(not system.resolves_to(p, target) for p in visible):
        return "conflict"
    if approval.wrapper and not _matches(target, approval.wrapper_sha256, native=False):
        return "conflict"
    return (
        "external" if _matches(Path(approval.binary), approval.sha256, native=True) else "conflict"
    )
