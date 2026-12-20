"""Recognize only the signed subset of external APT definitions we can validate."""

import hashlib
import re
from collections.abc import Iterator
from pathlib import Path

from . import system

KEYRINGS = (Path("/etc/apt/keyrings"), Path("/usr/share/keyrings"))


def _deb822(block: str) -> dict[str, str]:
    fields = {}
    for line in re.sub(r"\n[ \t]+", " ", block).splitlines():
        key, colon, value = line.partition(":")
        key = key.lower()
        if not colon or key in fields:
            return {}
        fields[key] = value.strip()
    return fields


def _legacy(line: str) -> dict[str, str]:
    match = re.fullmatch(r"deb\s+\[([^]]+)\]\s+(\S+)\s+(\S+)\s+main", line)
    if not match:
        return {}
    options, uri, suite = match.groups()
    fields = {"types": "deb", "uris": uri, "suites": suite, "components": "main"}
    for option in options.split():
        key, equals, value = option.partition("=")
        if key == "arch":
            key, value = "architectures", value.replace(",", " ")
        elif key != "signed-by":
            return {}
        if not equals or key in fields:
            return {}
        fields[key] = value
    return fields


def matching(url: str, owned: Path, root: Path) -> Iterator[dict[str, str]]:
    """Yield {} for ambiguous entries so they cannot be mistaken for missing."""
    directory = root / "sources.list.d"
    endpoint = url.split("://", 1)[1].rstrip("/").lower()
    for path in [root / "sources.list", *directory.glob("*.list"), *directory.glob("*.sources")]:
        if path == owned or not path.is_file():
            continue
        deb822 = path.suffix == ".sources"
        text = "\n".join(line for line in path.read_text().splitlines() if not line.startswith("#"))
        for block in re.split(r"\n\s*\n", text) if deb822 else text.splitlines():
            if not deb822:
                block = block.partition("#")[0].strip()
            if endpoint not in block.lower():
                continue
            fields = _deb822(block) if deb822 else _legacy(block)
            if fields.get("enabled", "").lower() == "no":
                continue
            if path.is_symlink() or not re.fullmatch(r"[a-zA-Z0-9_.-]+", path.name):
                yield {}
            else:
                yield fields


def compatible(fields: dict[str, str], url: str, suite: str, digest: str) -> bool:
    if fields.keys() - {
        "types",
        "uris",
        "suites",
        "components",
        "signed-by",
        "architectures",
        "enabled",
    }:
        return False
    if (
        fields.get("types") != "deb"
        or fields.get("uris", "").rstrip("/") != url.rstrip("/")
        or fields.get("suites") != suite
        or fields.get("components") != "main"
        or fields.get("enabled", "yes").lower() != "yes"
        or "amd64" not in fields.get("architectures", "amd64").split()
    ):
        return False
    key = Path(fields.get("signed-by", ""))
    return (
        key.parent in KEYRINGS
        and key.suffix in (".gpg", ".asc")
        and system.resolves_to(key, key)
        and key.is_file()
        and hashlib.sha256(key.read_bytes()).hexdigest() == digest
    )
