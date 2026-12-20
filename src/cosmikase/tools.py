"""Pinned user tools. Existing installations are never replaced implicitly."""

import io
import json
import os
import tarfile
import tempfile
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
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            for member, destination, _ in self.members:
                stream = archive.extractfile(member)
                if stream is None:
                    raise Error(f"Missing archive member {member}")
                files.publish(home, destination, stream.read(), 0o755)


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
NPM = {"codex": ("@openai/codex", "0.179.0"), "claude": ("@anthropic-ai/claude-code", "2.1.353")}


def node_status(home: Path) -> str:
    state = files.inspect(
        home,
        NODE_DIR + "/bin/node",
        "33a44002e9325102d5c6b62ded489d780fa5de598991538bc3c83187718ce48f",
        True,
    )
    target = home / NODE_DIR
    if target.exists() and (state != "ok" or not os.access(target / "bin/npm", os.X_OK)):
        return "conflict"
    return combine(
        [
            state,
            NVM.state(home),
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


def status(home: Path, name: str) -> str:
    if name in ARCHIVES:
        return ARCHIVES[name].state(home)
    if name == "node":
        return node_status(home)
    if name == "rust":
        settings = home / ".rustup/settings.toml"
        if not settings.is_file():
            return "missing"
        import tomllib

        default = tomllib.loads(settings.read_text()).get("default_toolchain")
        if not default:
            return "missing"
        root = home / ".rustup/toolchains" / default / "bin"
        return (
            "ok"
            if all(os.access(root / tool, os.X_OK) for tool in ("cargo", "rustc"))
            else "conflict"
        )
    package, version = NPM[name]
    root = home / NODE_DIR
    manifest = root / "lib/node_modules" / package / "package.json"
    if not manifest.exists():
        return "conflict" if (root / "bin" / name).exists() else "missing"
    actual = json.loads(manifest.read_text())
    if actual.get("name") != package or actual.get("version") != version:
        return "conflict"
    return "ok" if os.access(root / "bin" / name, os.X_OK) else "missing"


def install(home: Path, name: str) -> None:
    if name in ARCHIVES:
        ARCHIVES[name].install(home)
    elif name == "node":
        node_install(home)
    elif name == "rust":
        system.run("/usr/bin/rustup", "default", "stable", env=system.clean_env(home))
    else:
        package, version = NPM[name]
        root = home / NODE_DIR
        env = system.clean_env(home)
        env["PATH"] = f"{root}/bin:/usr/bin:/bin"
        system.run(
            str(root / "bin/npm"),
            "install",
            "--global",
            "--prefix",
            str(root),
            "--no-fund",
            "--no-audit",
            f"{package}@{version}",
            env=env,
        )
