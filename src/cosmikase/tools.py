"""Pinned user tools. Existing installations are never replaced implicitly."""

import hashlib
import io
import json
import os
import re
import struct
import tarfile
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

from . import files, system
from .model import Error


@dataclass(frozen=True)
class Archive:
    url: str
    digest: str
    # Each entry gives the archive member, destination and uncompressed checksum.
    members: tuple[tuple[str, str, str], ...]

    def state(self, home: Path) -> str:
        return combine(
            [
                files.inspect(home, destination, checksum, True)
                for _, destination, checksum in self.members
            ]
        )

    def install(self, home: Path) -> None:
        data = system.download(self.url, self.digest)
        wanted = {member: (destination, digest) for member, destination, digest in self.members}
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            for entry in archive:
                if entry.name not in wanted:
                    continue
                destination, digest = wanted.pop(entry.name)
                if not entry.isfile():
                    raise Error(f"Unexpected archive entry: {entry.name}")
                stream = archive.extractfile(entry)
                if stream is None:
                    raise Error(f"Missing archive member: {entry.name}")
                payload = stream.read()
                if hashlib.sha256(payload).hexdigest() != digest:
                    raise Error(f"Unexpected archive contents: {entry.name}")
                files.publish(home, destination, payload, 0o755)
                del payload
        if wanted:
            raise Error(f"Missing archive entries: {sorted(wanted)}")


def combine(states: list[str]) -> str:
    if "conflict" in states:
        return "conflict"
    return "missing" if "missing" in states else "ok"


ARCHIVES = {
    "uv": Archive(
        "https://github.com/astral-sh/uv/releases/download/0.11.15/uv-x86_64-unknown-linux-gnu.tar.gz",
        "b03e572f010bea94a4a52d42671ba72981e12894f71576181a1d26ff68546da7",
        (
            (
                "uv-x86_64-unknown-linux-gnu/uv",
                ".local/bin/uv",
                "d6043db2718aeda96b74ea30ff171f0d9bbd8460de6d63899ed3193c3ba93623",
            ),
            (
                "uv-x86_64-unknown-linux-gnu/uvx",
                ".local/bin/uvx",
                "cb5a9f7b3a0e70832c34fcd1d92fdaf913d5e6ba49a4f22503fe75f124f95e30",
            ),
        ),
    ),
}
NVM = Archive(
    "https://codeload.github.com/nvm-sh/nvm/tar.gz/refs/tags/v0.40.3",
    "5f4d6aaa04a177dc93c985e31dbc411ab6b8c6e1e21d8015dbc1372625fcd1d0",
    (
        (
            "nvm-0.40.3/nvm.sh",
            ".nvm/nvm.sh",
            "390260ab9eb1da20e8bc0ebea2ee90f528d53e5e9f6e13b16717db4af454df9d",
        ),
    ),
)
NODE = "v24.24.0"
NODE_DIR = f".nvm/versions/node/{NODE}"
NODE_ROOT = f"node-{NODE}-linux-x64"
NODE_URL = f"https://nodejs.org/dist/{NODE}/{NODE_ROOT}.tar.xz"
NODE_DIGEST = "e18f625c59096773a08eabc889e41a9b44a265478ca3ad36441b66f8216dde17"
NODE_SHA256 = "33a44002e9325102d5c6b62ded489d780fa5de598991538bc3c83187718ce48f"
NPM_CLI = "lib/node_modules/npm/bin/npm-cli.js"
NPM_SHA256 = "8e5f6f3429f8cdbe693cdc29904e9d5a7b127a494bd15c804bd54c7403bfcbe7"
CODEX_ROOT = ".local/share/cosmikase/codex-0.179.0"
CODEX_PREFIX = "package/vendor/x86_64-unknown-linux-musl/"
CODEX_SH = b'#!/bin/sh\nexec "$HOME/.local/share/cosmikase/codex-0.179.0/bin/codex" "$@"\n'
# Google Antigravity CLI linux_amd64 manifest, 1.6.1. See docs/agents.md.
ARCHIVES["agy"] = Archive(
    "https://storage.googleapis.com/antigravity-public/antigravity-cli/"
    "1.6.1-5833254750781440/linux-x64/cli_linux_x64.tar.gz",
    "773d7e6bdcd48d5d522e09ffa100b56d3247a95d570f41ad72fe4ce4dd2f963b",
    (
        (
            "antigravity",
            ".local/bin/agy",
            "93a2c733b736b700109b4efe9455e553fd97727d69f3dd3974cda0229b899a57",
        ),
    ),
)
ARCHIVES["claude"] = Archive(
    "https://registry.npmjs.org/@anthropic-ai/claude-code-linux-x64/-/claude-code-linux-x64-2.1.353.tgz",
    "5f988c55cc8cd6f5bfaa8158ab31c46cfacb715d1123f068c1eccfb7c79e7e87",
    (
        (
            "package/claude",
            ".local/bin/claude",
            "6c8bbf41f69362e84ab62bfc261cd6d191de8c8c004fe4c4a93774e4c08df399",
        ),
    ),
)
# Keep the full platform layout including colocated helper binaries.
ARCHIVES["codex"] = Archive(
    "https://registry.npmjs.org/@openai/codex/-/codex-0.179.0-linux-x64.tgz",
    "d30846a4ec4cf6176887936b204af7cf2125c06869958194856a4cc5d08e4810",
    tuple(
        (CODEX_PREFIX + path, CODEX_ROOT + "/" + path, digest)
        for path, digest in json.loads(
            Path(__file__).with_name("codex-files.json").read_text()
        ).items()
    ),
)

NVM_HOOK = b'export NVM_DIR="$HOME/.nvm"\nsource "$NVM_DIR/nvm.sh"\n'
NVM_PROFILE = ".local/share/cosmikase/node.bash"


def _legacy_staging(path: Path) -> bool:
    # Preview 1 extracted into tmp*/node-v… under the active versions directory.
    # Ignore that shape only. Never clean up or take ownership of a leftover.
    return (
        re.fullmatch("tmp[a-z0-9_-]+", path.name) is not None
        and not path.is_symlink()
        and path.is_dir()
        and all(p.name == NODE_ROOT and not p.is_symlink() and p.is_dir() for p in path.iterdir())
    )


def _node_link(home: Path, name: str) -> str:
    local = home / ".local/bin"
    for directory in (home / ".local", local):
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            return "conflict"
    expected = home / NODE_DIR / ("bin/node" if name == "node" else NPM_CLI)
    entries = system.commands(home, name)
    if any(not p.is_absolute() or not system.resolves_to(p, expected) for p in entries):
        return "conflict"
    return "ok" if (local / name).is_symlink() else "missing"


def node_status(home: Path) -> str:
    # An upstream checkout owns its own activation, even if every release pin matches.
    nvm = home / ".nvm"
    git = nvm / ".git"
    if nvm.is_symlink() or git.is_symlink() or git.exists():
        return "conflict"
    state = files.inspect(home, NODE_DIR + "/bin/node", NODE_SHA256, True)
    target = home / NODE_DIR
    if target.exists() and (
        state != "ok"
        or not (target / "bin/npm").is_symlink()
        or os.readlink(target / "bin/npm") != "../" + NPM_CLI
        or files.inspect(home, NODE_DIR + "/" + NPM_CLI, NPM_SHA256, True) != "ok"
    ):
        return "conflict"
    if (
        state == "missing"
        and target.parent.is_dir()
        and not all(_legacy_staging(p) for p in target.parent.iterdir())
    ):
        # An unrelated runtime requires review.
        return "conflict"
    return combine(
        [
            state,
            _node_link(home, "node"),
            _node_link(home, "npm"),
            NVM.state(home),
            files.inspect(home, NVM_PROFILE, hashlib.sha256(NVM_HOOK).hexdigest()),
            files.inspect(
                home,
                ".nvm/alias/default",
                "b97641592daa193e7ff61a44969dabe6aeff702ee4a0e12ca0c53760af079466",
            ),
        ]
    )


def node_install(home: Path) -> None:
    if NVM.state(home) != "ok":
        NVM.install(home)
    target = home / NODE_DIR
    if not target.exists():
        data = system.download(NODE_URL, NODE_DIGEST)
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            dir=target.parent.parent, prefix=".cosmikase-node-"
        ) as temp:
            with tarfile.open(fileobj=io.BytesIO(data)) as archive:
                archive.extractall(temp, filter="data")
            system.publish_directory(Path(temp) / NODE_ROOT, target)
    files.publish(home, ".nvm/alias/default", f"{NODE}\n".encode(), 0o644)
    files.publish(home, NVM_PROFILE, NVM_HOOK, 0o644)
    # Stock login shells already add ~/.local/bin. nvm activation stays optional.
    for name in ("node", "npm"):
        state = _node_link(home, name)
        if state == "conflict":
            raise Error(f"Conflicting command: {name}")
        if state == "missing":
            link = home / ".local/bin" / name
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(f"../../{NODE_DIR}/bin/{name}")


def _executable(binary: Path) -> bool:
    """Reject truncated or foreign ELF files without executing the toolchain."""
    if binary.is_symlink() or not binary.is_file() or not os.access(binary, os.X_OK):
        return False
    with binary.open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        header = stream.read(64)
        if len(header) != 64 or header[:7] != b"\x7fELF\x02\x01\x01":
            return False
        kind, machine, version, entry, programs, sections = struct.unpack_from(
            "<HHIQQQ", header, 16
        )
        hsize, psize, pcount, ssize, scount = struct.unpack_from("<HHHHH", header, 52)
        if (
            kind not in (2, 3)  # executable or PIE
            or machine != 62  # x86-64
            or version != 1
            or hsize != 64
            or psize != 56
            or programs < hsize
            or programs + psize * pcount > size
            or (scount and (ssize != 64 or sections + ssize * scount > size))
        ):
            return False
        stream.seek(programs)
        executable_entry = False
        for _ in range(pcount):
            record = stream.read(psize)
            if len(record) != psize:
                return False
            segment, flags, offset, addr, _, length, _, _ = struct.unpack("<IIQQQQQQ", record)
            if offset + length > size:
                return False
            if segment == 1 and flags & 1 and addr <= entry < addr + length:
                executable_entry = True
        return executable_entry


def rust_bin(home: Path) -> Path | None:
    root = home / ".rustup"
    settings = root / "settings.toml"
    if root.is_symlink() or settings.is_symlink() or (root / "toolchains").is_symlink():
        return None
    if not settings.is_file():
        return None
    try:
        default = tomllib.loads(settings.read_text()).get("default_toolchain")
    except ValueError:
        return None
    if not isinstance(default, str) or not re.fullmatch(
        r"[a-z0-9][a-z0-9.-]*-x86_64-unknown-linux-gnu", default
    ):
        return None
    path = root / "toolchains" / default
    directory = path / "bin"
    if path.is_symlink() or directory.is_symlink():
        return None
    if not all(_executable(directory / name) for name in ("rustc", "cargo")):
        return None
    return directory


def rust_state(home: Path) -> str:
    root = home / ".rustup"
    configured = os.getenv("RUSTUP_HOME")
    if configured and Path(configured) != root:
        return "conflict"
    if not root.exists() and not root.is_symlink():
        return "missing"
    return "ok" if rust_bin(home) else "conflict"


RUST_RECEIPT = ".rustup/.cosmikase.sha256"


def _receipt(directory: Path) -> bytes:
    # Optional launch probes can detect drift in the binaries and their bundled
    # libraries. Never mint a receipt for a pre-existing toolchain.
    lib = directory.parent / "lib"
    if lib.is_symlink():
        raise Error("Unexpected Rust library directory")
    lines = [directory.parent.name]
    for path in (directory / "rustc", directory / "cargo", *sorted(lib.glob("*.so*"))):
        if path.is_symlink() or not path.is_file():
            raise Error("Unexpected Rust toolchain file")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        lines.append(f"{digest}  {path.relative_to(directory.parent)}")
    return ("\n".join(lines) + "\n").encode()


def rust_verified(home: Path) -> bool:
    directory = rust_bin(home)
    if directory is None:
        return False
    try:
        digest = hashlib.sha256(_receipt(directory)).hexdigest()
        return files.inspect(home, RUST_RECEIPT, digest) == "ok"
    except (Error, OSError):
        return False


def _install_rust(home: Path) -> None:
    # An interrupted download stays outside the active ~/.rustup. A fresh
    # attempt can start over without deleting a user's partial installation.
    with tempfile.TemporaryDirectory(dir=home, prefix=".cosmikase-rust-") as temp:
        stage = Path(temp)
        staged_root = stage / ".rustup"
        env = system.clean_env(home) | {"RUSTUP_HOME": str(staged_root)}
        system.run("/usr/bin/rustup", "default", "stable", env=env)
        directory = rust_bin(stage)
        if directory is None:
            raise Error("Incomplete Rust toolchain")
        # The toolchain and its receipt must become visible in one operation.
        files.publish(stage, RUST_RECEIPT, _receipt(directory), 0o600)
        system.publish_directory(staged_root, home / ".rustup")


def status(home: Path, name: str) -> str:
    if name == "node":
        return node_status(home)
    if name == "rust":
        return rust_state(home)
    if name == "uv":
        for command in ("uv", "uvx"):
            if system.commands(home, command) - {home / ".local/bin" / command}:
                return "conflict"
    state = ARCHIVES[name].state(home)
    if name == "codex":
        return combine(
            [
                state,
                files.inspect(home, ".local/bin/codex", hashlib.sha256(CODEX_SH).hexdigest(), True),
            ]
        )
    return state


def install(home: Path, name: str) -> None:
    state = status(home, name)
    if state == "conflict":
        raise Error(f"Conflicting installation: {name}")
    if state == "ok":
        return
    if name == "node":
        node_install(home)
    elif name == "rust":
        _install_rust(home)
    else:
        # A cancelled run can leave a complete Codex payload without its launcher.
        if name != "codex" or ARCHIVES[name].state(home) != "ok":
            ARCHIVES[name].install(home)
        if name == "codex":
            files.publish(home, ".local/bin/codex", CODEX_SH, 0o755)
