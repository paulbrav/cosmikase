"""Plan and reconcile a positive list of public resources."""

import argparse
import json
import os
import platform
import subprocess
import sys
import tarfile
from pathlib import Path

from . import agent_profile, apt, external, system
from .engine import READY, apply, observe
from .model import FILES, Error, Item, load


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
