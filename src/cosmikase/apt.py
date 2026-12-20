"""Signed APT channels. Fixed definitions, explicit opt-in and no overwrites."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

from . import sources, system
from .model import Error


@dataclass(frozen=True)
class Channel:
    url: str
    suite: str
    key_url: str
    digest: str

    def key(self, package: str) -> Path:
        return Path("/etc/apt/keyrings") / f"cosmikase-{package}.{self.key_url.rsplit('.', 1)[1]}"

    def source(self, package: str) -> Path:
        return Path("/etc/apt/sources.list.d") / f"cosmikase-{package}.sources"

    def definition(self, package: str) -> bytes:
        return (
            f"Types: deb\nURIs: {self.url}\nSuites: {self.suite}\nComponents: main\n"
            f"Architectures: amd64\nSigned-By: {self.key(package)}\n"
        ).encode()

    def state(self, package: str) -> str:
        key, source = self.key(package), self.source(package)
        for path in (key, source):
            if path.is_symlink() or (path.exists() and not path.is_file()):
                return "conflict"
        other = list(sources.matching(self.url, source, source.parent.parent))
        if other:
            if len(other) != 1 or key.exists() or source.exists():
                return "conflict"
            return (
                "external"
                if sources.compatible(other[0], self.url, self.suite, self.digest)
                else "conflict"
            )
        if key.exists() and hashlib.sha256(key.read_bytes()).hexdigest() != self.digest:
            return "conflict"
        if source.exists() and source.read_bytes() != self.definition(package):
            return "conflict"
        return "ok" if key.exists() and source.exists() else "missing"

    def offers(self, package: str, version: str) -> bool:
        """Require the installed version at one unambiguous origin in local APT metadata."""
        rows = system.run(
            "/usr/bin/apt-cache",
            "-o",
            "Dir::Cache::pkgcache=",
            "-o",
            "Dir::Cache::srcpkgcache=",
            "madison",
            package,
            capture=True,
            env=system.clean_env(Path("/")),
        )
        origins = []
        for line in rows.splitlines():
            name, available, source = (part.strip() for part in line.split("|"))
            if name == package and available == version:
                parts = source.split()
                if not parts:
                    return False
                origins.append([parts[0].rstrip("/"), *parts[1:]])
        return origins == [[self.url, f"{self.suite}/main", "amd64", "Packages"]]


def duplicate(url: str, owned: Path, root: Path = Path("/etc/apt")) -> bool:
    """Any other active definition, including one we cannot safely interpret."""
    return next(sources.matching(url, owned, root), None) is not None


BRAVE = "https://brave-browser-apt-release.s3.brave.com"
CHANNELS = {
    "brave-browser": Channel(
        BRAVE,
        "stable",
        f"{BRAVE}/brave-browser-archive-keyring.gpg",
        "c85e85aa3d1783ffaa649ee8dbbc22af7f87192d304602d37e3018226b394788",
    ),
    "code": Channel(
        "https://packages.microsoft.com/repos/code",
        "stable",
        "https://packages.microsoft.com/keys/microsoft.asc",
        "2fa9c05d591a1582a9aba276272478c262e95ad00acf60eaee1644d93941e3c6",
    ),
    "tailscale": Channel(
        "https://pkgs.tailscale.com/stable/ubuntu",
        "resolute",
        "https://pkgs.tailscale.com/stable/ubuntu/resolute.noarmor.gpg",
        "3e03dacf222698c60b8e2f990b809ca1b3e104de127767864284e6c228f1fb39",
    ),
}
SUDO = "/usr/bin/sudo"
APT = "/usr/bin/apt-get"


def create(path: Path, data: bytes) -> None:
    if not path.exists():
        system.run(SUDO, "/usr/bin/dd", f"of={path}", "conv=excl", "status=none", data=data)
        system.run(SUDO, "/usr/bin/chmod", "0644", str(path))


def install(packages: list[str], vendors: list[str], *, interactive: bool = False) -> None:
    additions = {}
    for name in vendors:
        channel = CHANNELS[name]
        state = channel.state(name)
        if state in {"external", "conflict"}:
            raise Error(f"Existing source or key differs for {name}")
        if state == "missing":
            additions[name] = system.download(channel.key_url, channel.digest)
    try:
        for name, key in additions.items():
            channel = CHANNELS[name]
            create(channel.key(name), key)
            create(channel.source(name), channel.definition(name))
        system.run(SUDO, APT, "--error-on=any", "update")
        command = [APT, "--no-remove", "install", *packages, *vendors]
        system.run(*command, "--simulate")
        # Let APT show the resolved dependency and upgrade costs before a
        # person accepts them. Only the explicit script paths assume yes.
        if interactive:
            system.run(SUDO, *command)
        else:
            system.run(SUDO, *command, "-y")
    finally:
        system.run(SUDO, "-k")
