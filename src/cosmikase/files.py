"""Publish selected literal assets without replacing user data."""

import hashlib
import os
import tempfile
from pathlib import Path

from .model import FILES, ROOT, Error


def source(name: str) -> Path:
    path = ROOT / "assets" / ("dot_" + FILES[name][1:])
    if not path.is_file() or path.resolve() != path:
        raise Error(f"Invalid source for {name}")
    return path


def inspect(home: Path, relative: str, expected: str, executable: bool = False) -> str:
    if Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise Error("Invalid destination")
    path = home
    for part in Path(relative).parts:
        path = path / part
        if path.is_symlink():
            return "conflict"
        if not path.exists():
            return "missing"
        if path != home / relative and not path.is_dir():
            return "conflict"
    if not path.is_file() or (executable and not os.access(path, os.X_OK)):
        return "conflict"
    with path.open("rb") as stream:
        return "ok" if hashlib.file_digest(stream, "sha256").hexdigest() == expected else "conflict"


def status(home: Path, name: str) -> str:
    return inspect(home, FILES[name], hashlib.sha256(source(name).read_bytes()).hexdigest())


def publish(home: Path, relative: str, data: bytes, mode: int) -> None:
    state = inspect(home, relative, hashlib.sha256(data).hexdigest(), mode == 0o755)
    if state == "ok":
        return
    if state != "missing":
        raise Error(f"Refusing to replace {relative}")
    path = home / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent) as f:
        f.write(data)
        f.flush()
        os.fchmod(f.fileno(), mode)
        os.link(f.name, path)


def apply(home: Path, names: list[str]) -> None:
    assets = {FILES[name]: source(name).read_bytes() for name in names}
    for relative, data in assets.items():
        publish(home, relative, data, 0o644)
