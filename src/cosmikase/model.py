"""The public vocabulary is finite except for native package and application names."""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COSMIC = ".config/cosmic/com.system76.CosmicComp/v1"
FILES = {"shell": ".bash_aliases", "hint": f"{COSMIC}/active_hint", "tiling": f"{COSMIC}/autotile"}
VENDORS = ("code", "brave-browser", "tailscale")
TOOLS = ("uv", "node", "rust", "codex", "claude", "agy")
FIELDS = ("vendor", "apt", "flatpak", "tools", "files")
ALIASES = {
    "agents": ("codex", "claude", "agy"),
    "apps": ("obsidian", "onlyoffice", "signal"),
}


class Error(Exception):
    """An actionable failure without private file contents."""


@dataclass(frozen=True, order=True)
class Item:
    kind: str
    name: str

    @property
    def label(self) -> str:
        return f"{self.kind}/{self.name}"


def valid(kind: str, value: object) -> bool:
    if not isinstance(value, str):
        return False
    if kind == "apt":
        return bool(re.fullmatch(r"[a-z0-9][a-z0-9.+-]*[a-z0-9]", value)) and value not in VENDORS
    if kind == "flatpak":
        return bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_-]*){2,}", value))
    return value in {"vendor": VENDORS, "tools": TOOLS, "files": tuple(FILES)}[kind]


def expand(profiles: list[str]) -> list[str]:
    """Expand legacy groups once, retaining the order of explicit choices after base."""
    names = (name for profile in profiles for name in ALIASES.get(profile, (profile,)))
    return list(dict.fromkeys(name for name in names if name != "base"))


def load(profiles: list[str], directory: Path = ROOT / "profiles") -> list[Item]:
    selected: set[Item] = set()
    for profile in ["base", *expand(profiles)]:
        if not re.fullmatch(r"[a-z][a-z0-9-]*", profile):
            raise Error("Invalid profile name")
        path = directory / f"{profile}.toml"
        if not path.is_file() or path.is_symlink():
            raise Error(f"Unknown profile: {profile}")
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except (ValueError, UnicodeError) as exc:
            raise Error(f"{profile}: invalid TOML") from exc
        if not data or data.keys() - set(FIELDS):
            raise Error(f"{profile}: empty profile or unknown field")
        for kind, entries in data.items():
            if not isinstance(entries, list) or not entries:
                raise Error(f"{profile}.{kind} must be a non-empty list")
            for name in entries:
                if not valid(kind, name):
                    raise Error(f"{profile}.{kind}: invalid item")
                item = Item(kind, name)
                if item in selected:
                    raise Error(f"Duplicate declaration: {item.label}")
                selected.add(item)
    if any(i.kind == "flatpak" for i in selected):
        selected.add(Item("apt", "flatpak"))
    if Item("tools", "rust") in selected:
        selected.add(Item("apt", "rustup"))
    return sorted(
        selected,
        key=lambda i: (
            FIELDS.index(i.kind),
            TOOLS.index(i.name) if i.kind == "tools" else 0,
            i.name,
        ),
    )
