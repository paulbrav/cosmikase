"""Plan and reconcile a positive list of public resources."""

import argparse
import json
import os
import platform
import subprocess
import sys
import tarfile
from pathlib import Path

from . import agent_profile, apt, external, files, flatpak, system, tools
from .model import FILES, Error, Item, load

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


def apply(states: dict[Item, str], home: Path, allow_vendor: bool) -> None:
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
        apt.install(pending("apt"), vendors)
    if apps := pending("flatpak"):
        flatpak.install(apps)
    for name in pending("tools"):
        print(f"Installing {name}", flush=True)
        tools.install(home, name)
        if tools.status(home, name) != "ok":
            raise Error(f"{name} did not pass verification")
    if targets := pending("files"):
        files.apply(home, targets)


def inventory() -> dict[str, object]:
    snaps = Path("/snap")
    osinfo = platform.freedesktop_os_release()
    return {
        "os": osinfo["ID"],
        "release": osinfo.get("VERSION_ID"),
        "architecture": platform.machine(),
        "apt": system.installed(),
        "flatpak": system.flatpaks(),
        "snap": sorted(p.name for p in snaps.iterdir() if (p / "current").is_symlink())
        if snaps.is_dir()
        else [],
    }


def report(states: dict[Item, str], supported: bool, machine: bool) -> bool:
    if machine:
        print(
            json.dumps(
                {"supported": supported, "resources": {i.label: v for i, v in states.items()}},
                sort_keys=True,
            )
        )
    else:
        if not supported:
            print("Outside target: install requires Pop!_OS 26.04 x86_64")
        for item, state in states.items():
            detail = ""
            if item.kind == "files":
                detail = " ~/" + FILES[item.name]
            if item.kind == "vendor":
                detail = " " + apt.CHANNELS[item.name].url
            print(f"{state:9} {item.label}{detail}")
        print(
            f"{sum(s in READY for s in states.values())}/{len(states)} resources ready", flush=True
        )
    return supported and all(v in READY for v in states.values())


def execute(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(
        prog="./cosmikase",
        description="Prepare a Pop!_OS 26.04 x86_64 workstation as an ordinary user.",
        epilog="Review ./cosmikase plan before ./cosmikase install, then run ./cosmikase verify.",
    )
    commands = cli.add_subparsers(dest="action", required=True)
    commands.add_parser("inventory", help="Print package inventory as private JSON")
    agents = commands.add_parser(
        "agent-check", help="Check CLI versions and optional desktop entries after login"
    )
    agents.add_argument("--desktop", choices=agent_profile.DESKTOPS, action="append", default=[])
    agents.add_argument("--external-tools", type=Path)
    agents.add_argument("--json", action="store_true")
    descriptions = {
        "plan": "Show a read-only plan without downloading or installing anything.",
        "install": "Install missing items after reviewing ./cosmikase plan with the same profiles.",
        "verify": "Check the selected profiles without installing anything.",
    }
    for name, description in descriptions.items():
        command = commands.add_parser(name, help=description, description=description)
        command.add_argument(
            "-p",
            "--profile",
            action="append",
            default=[],
            help="Add a profile to base (repeatable)",
        )
        command.add_argument(
            "--external-tools", type=Path, metavar="FILE", help="Check approved private tool pins"
        )
        if name == "install":
            command.add_argument(
                "--allow-vendor-repos",
                action="store_true",
                help="Allow the selected persistent third-party APT sources",
            )
            command.add_argument("--dry-run", action="store_true", help="Same as plan")
        else:
            command.add_argument("--json", action="store_true")
    args = cli.parse_args(argv)
    if args.action == "agent-check":
        return agent_profile.report(args.desktop, args.external_tools, args.json)
    if args.action == "inventory":
        print(json.dumps(inventory(), sort_keys=True, indent=2))
        return 0
    items = load(args.profile)
    supported = system.target()
    installing = args.action == "install" and not args.dry_run
    if installing and (not supported or os.geteuid() == 0):
        raise Error("Install as an ordinary user on Pop!_OS 26.04 x86_64")
    home = Path.home().resolve()
    approvals = external.load(args.external_tools)
    states = observe(items, home, approvals)
    ready = report(states, supported, getattr(args, "json", False))
    if installing and not ready:
        apply(states, home, args.allow_vendor_repos)
        ready = report(observe(items, home, approvals), supported, False)
    if args.action == "plan" or getattr(args, "dry_run", False):
        return 1 if "conflict" in states.values() else 0
    return 0 if ready else 1


def main(argv: list[str] | None = None) -> int:
    try:
        return execute(argv)
    except (Error, OSError, ValueError, subprocess.SubprocessError, tarfile.TarError) as exc:
        print(f"cosmikase: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
