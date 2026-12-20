"""Check both scope and trust before resolving an application by remote name."""

from pathlib import Path

from . import system
from .model import Error

BIN = "/usr/bin/flatpak"
URL = "https://dl.flathub.org/repo"
SCOPES = ("user", "system")


def enabled(scope: str) -> str:
    rows = system.run(
        BIN, "remotes", f"--{scope}", "--show-disabled", "--columns=name,url,options", capture=True
    )
    for row in rows.splitlines():
        name, _, tail = row.partition("\t")
        if name.strip() != "flathub":
            continue
        url, _, options = tail.partition("\t")
        if url.strip().rstrip("/") not in {URL, "https://flathub.org/repo"}:
            return "conflict"
        if "no-gpg-verify" in options or "disabled" in options:
            return "conflict"
        return "ok"
    return "missing"


def observe(names: list[str]) -> dict[str, str]:
    states = dict.fromkeys(names, "missing")
    if not Path(BIN).is_file():
        return states
    for scope in SCOPES:
        trust = enabled(scope)
        if scope == "user" and trust == "conflict":
            return dict.fromkeys(names, "conflict")
        rows = system.run(
            BIN, "list", f"--{scope}", "--app", "--columns=application,origin", capture=True
        )
        for row in rows.splitlines():
            name, _, origin = row.partition("\t")
            name = name.strip()
            if name in states:
                if trust != "ok" or origin.strip() != "flathub" or states[name] != "missing":
                    states[name] = "conflict"
                else:
                    states[name] = "external" if scope == "system" else "ok"
    return states


def install(names: list[str]) -> None:
    if enabled("user") == "missing":
        system.run(BIN, "remote-add", "--user", "flathub", f"{URL}/flathub.flatpakrepo")
    if enabled("user") != "ok":
        raise Error("Check the user Flathub URL and signature policy")
    system.run(BIN, "install", "--user", "--app", "--noninteractive", "-y", "flathub", *names)
