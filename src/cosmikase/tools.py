"""Pinned user tools. Existing installations are never replaced implicitly."""

import hashlib
import io
import json
import os
import re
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
    "chezmoi": Archive(
        "https://github.com/twpayne/chezmoi/releases/download/v2.71.0/chezmoi_2.71.0_linux_amd64.tar.gz",
        "6ea2040ecc0e82d3dac604289e100b0157afefcd94ebb818e5f6e31655156d34",
        (
            (
                "chezmoi",
                ".local/bin/chezmoi",
                "2a051bb2a6f231b727834f11f0e5b45b7253983ca0012824fc9bc5132b39611e",
            ),
        ),
    ),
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
NODE_DIGEST = "e18f625c59096773a08eabc889e41a9b44a265478ca3ad36441b66f8216dde17"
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


def node_status(home: Path) -> str:
    # An upstream checkout owns its own activation, even if every release pin matches.
    nvm = home / ".nvm"
    git = nvm / ".git"
    if nvm.is_symlink() or git.is_symlink() or git.exists():
        return "conflict"
    state = files.inspect(
        home,
        NODE_DIR + "/bin/node",
        "33a44002e9325102d5c6b62ded489d780fa5de598991538bc3c83187718ce48f",
        True,
    )
    target = home / NODE_DIR
    if target.exists() and (
        state != "ok"
        or not (target / "bin/npm").is_symlink()
        or os.readlink(target / "bin/npm") != "../lib/node_modules/npm/bin/npm-cli.js"
        or files.inspect(
            home,
            NODE_DIR + "/lib/node_modules/npm/bin/npm-cli.js",
            "8e5f6f3429f8cdbe693cdc29904e9d5a7b127a494bd15c804bd54c7403bfcbe7",
            True,
        )
        != "ok"
    ):
        return "conflict"
    if state == "missing" and target.parent.is_dir() and any(target.parent.iterdir()):
        # An unrelated runtime requires review.
        return "conflict"
    return combine(
        [
            state,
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
    NVM.install(home)
    target = home / NODE_DIR
    if not target.exists():
        base = f"node-{NODE}-linux-x64"
        data = system.download(f"https://nodejs.org/dist/{NODE}/{base}.tar.xz", NODE_DIGEST)
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as temp:
            with tarfile.open(fileobj=io.BytesIO(data)) as archive:
                archive.extractall(temp, filter="data")
            (Path(temp) / base).rename(target)
    files.publish(home, ".nvm/alias/default", f"{NODE}\n".encode(), 0o644)

    files.publish(home, NVM_PROFILE, NVM_HOOK, 0o644)


def rust_state(home: Path) -> str:
    root = home / ".rustup"
    settings = root / "settings.toml"
    if root.is_symlink() or settings.is_symlink() or (root / "toolchains").is_symlink():
        return "conflict"
    if not root.exists():
        return "missing"
    if not settings.is_file():
        return "conflict"
    default = tomllib.loads(settings.read_text()).get("default_toolchain")
    if not isinstance(default, str) or not re.fullmatch(
        r"[a-z0-9][a-z0-9.-]*-x86_64-unknown-linux-gnu", default
    ):
        return "conflict"
    path = root / "toolchains" / default
    if path.is_symlink() or (path / "bin").is_symlink():
        return "conflict"
    for tool in ("rustc", "cargo"):
        binary = path / "bin" / tool
        if not binary.is_file() or binary.is_symlink() or not os.access(binary, os.X_OK):
            return "conflict"
        with binary.open("rb") as stream:
            if stream.read(4) != b"\x7fELF":
                return "conflict"
    return "ok"


def status(home: Path, name: str) -> str:
    if name == "node":
        return node_status(home)
    if name == "rust":
        return rust_state(home)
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
        system.run("/usr/bin/rustup", "default", "stable", env=system.clean_env(home))
    else:
        ARCHIVES[name].install(home)
        if name == "codex":
            files.publish(home, ".local/bin/codex", CODEX_SH, 0o755)
