"""Observe declared resources, then apply only missing items in dependency order."""

from collections.abc import Callable
from pathlib import Path

from . import apt, external, files, flatpak, system, tools
from .model import Error, Item

READY = {"managed", "external"}


def observe(
    items: list[Item], home: Path, approvals: dict[str, external.Approval] | None = None
) -> dict[Item, str]:
    packages = system.installed()
    names = [i.name for i in items if i.kind == "flatpak"]
    apps = flatpak.observe(names) if names else {}
    states = {}
    for item in items:
        name = item.name
        match item.kind:
            case "apt":
                state = "ok" if name in packages else "missing"
            case "vendor":
                state = apt.CHANNELS[name].state(name)
                if state == "external" and (
                    name not in packages or not apt.CHANNELS[name].offers(name, packages[name])
                ):
                    state = "conflict"
                if state == "missing" and name in packages:
                    state = "conflict"
                if state == "ok" and name not in packages:
                    state = "missing"
            case "flatpak":
                state = apps[name]
            case "tools":
                pin = approvals.get(name) if approvals else None
                state = external.status(home, name, pin) or tools.status(home, name)
            case "files":
                state = files.status(home, name)
            case _:
                raise Error("Unsupported resource")
        if state not in {"ok", "external", "conflict", "missing"}:
            raise Error(f"Unknown provider status for {item.label}")
        states[item] = "managed" if state == "ok" else state
    return states


def apply(
    states: dict[Item, str],
    home: Path,
    allow_vendor: bool,
    *,
    interactive: bool = False,
    checkpoint: Callable[[str], None] | None = None,
    approvals: dict[str, external.Approval] | None = None,
) -> None:
    def begin(step: str) -> None:
        if checkpoint:
            checkpoint(step)

    if any(state not in READY | {"missing"} for state in states.values()):
        raise Error("Resolve conflicts before installing. Back up the listed files first.")

    def pending(kind: str) -> list[str]:
        return [
            item.name for item, state in states.items() if item.kind == kind and state == "missing"
        ]

    vendors = pending("vendor")
    if vendors and not allow_vendor:
        raise Error("Review third-party APT channels and pass --allow-vendor-repos")
    if pending("apt") or vendors:
        begin("packages")
        print("Installing system packages", flush=True)
        apt.install(pending("apt"), vendors, interactive=interactive)
    for name in pending("tools"):
        begin(f"tools/{name}")
        print(f"Installing {name}", flush=True)
        tools.install(home, name)
        if tools.status(home, name) != "ok":
            raise Error(f"{name} did not pass verification")
    if targets := pending("files"):
        begin("preferences")
        print("Adding selected preferences", flush=True)
        files.apply(home, targets)

    if apps := pending("flatpak"):
        begin("check-core")
        core = [item for item in states if item.kind != "flatpak"]
        if any(s not in READY for s in observe(core, home, approvals).values()):
            raise Error("Core verification failed. Check the plan before adding applications.")
        begin("applications")
        print("Installing user applications", flush=True)
        flatpak.install(apps)
