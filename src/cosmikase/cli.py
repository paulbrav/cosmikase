"""Plan and reconcile a positive list of public resources."""

import argparse
import json
import os
import platform
import subprocess
import sys
import tarfile
from pathlib import Path

from . import RELEASE, agent_profile, apt, external, health, selection, setup, system, ui
from .engine import READY, apply, observe
from .model import FILES, Error, Item, expand, load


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


def report(
    states: dict[Item, str],
    supported: bool,
    machine: bool,
    profiles: list[str],
    checks: dict[str, str] | None = None,
) -> bool:
    if machine:
        data: dict[str, object] = {
            "supported": supported,
            "profiles": ["base", *profiles],
            "resources": {i.label: v for i, v in states.items()},
        }
        if checks is not None:
            data["health"] = checks
        print(json.dumps(data, sort_keys=True))
    else:
        if not supported:
            print("Outside target: install requires Pop!_OS 26.04 x86_64")
        ui.line("Profiles", ["base", *profiles])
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
        if checks is not None:
            ui.title("Commands in this login")
            for command, result in checks.items():
                print(f"  {command:<12} {result}")
            print("Account sign-in is manual and unchecked.")
    return (
        supported
        and all(v in READY for v in states.values())
        and (checks is None or all(v == "ready" for v in checks.values()))
    )


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(
        prog="./cosmikase",
        description="Prepare a Pop!_OS 26.04 x86_64 workstation as an ordinary user.",
        epilog="Start with ./cosmikase setup. For scripts, review ./cosmikase plan before "
        "./cosmikase install, then run ./cosmikase verify.",
    )
    cli.add_argument("--version", action="version", version=RELEASE)
    commands = cli.add_subparsers(dest="action", required=True)
    descriptions = {
        "setup": "Choose a preset, review changes and set up your workstation.",
        "plan": "Show a read-only plan without downloading or installing anything.",
        "install": "Install missing items after reviewing ./cosmikase plan with the same profiles.",
        "verify": "Check explicit profiles, or the last accepted selection (base on first use).",
    }
    for name, description in descriptions.items():
        command = commands.add_parser(
            name, help=description, description=description, allow_abbrev=False
        )
        choices = command.add_mutually_exclusive_group()
        choices.add_argument(
            "-p",
            "--profile",
            action="append",
            default=[],
            metavar="NAME",
            help="Add a profile to base (repeatable). Run ./cosmikase profiles to see choices.",
        )
        command.add_argument(
            "--external-tools", type=Path, metavar="FILE", help="Check approved private tool pins"
        )
        if name in {"install", "setup"}:
            command.add_argument(
                "--allow-vendor-repos",
                action="store_true",
                help="Allow the selected persistent third-party APT sources",
            )
            consent = command.add_mutually_exclusive_group()
            consent.add_argument(
                "--dry-run",
                action="store_true",
                help="Preview without making changes or checking the network",
            )
            if name == "setup":
                choices.add_argument(
                    "--resume",
                    action="store_true",
                    help="Review your last selection and retry unfinished work",
                )
                consent.add_argument(
                    "--yes",
                    action="store_true",
                    help="Skip prompts for explicit profiles or --resume. Vendor sources need separate approval.",
                )
        else:
            command.add_argument("--json", action="store_true")
        if name == "verify":
            command.add_argument(
                "--health",
                action="store_true",
                help="Run trusted version checks in this login. No sign-in.",
            )
    commands.add_parser("profiles", help="List the available choices")
    commands.add_parser("inventory", help="Print package inventory as private JSON")
    agents = commands.add_parser(
        "agent-check", help="Check all three agent CLIs and optional desktop entries after login"
    )
    agents.add_argument("--desktop", choices=agent_profile.DESKTOPS, action="append", default=[])
    agents.add_argument("--external-tools", type=Path)
    agents.add_argument("--json", action="store_true")
    return cli


def execute(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.action == "agent-check":
        return agent_profile.report(args.desktop, args.external_tools, args.json)
    if args.action == "inventory":
        print(json.dumps(inventory(), sort_keys=True, indent=2))
        return 0
    if args.action == "profiles":
        print("Minimal (base) is included with every selection.")
        ui.options([])
        print("Use -p NAME once per choice. The agents and apps groups remain available.")
        return 0
    if args.action == "setup":
        return setup.run(
            args.profile,
            resume=args.resume,
            dry_run=args.dry_run,
            yes=args.yes,
            allow_vendor=args.allow_vendor_repos,
            pins=args.external_tools,
        )
    home = Path.home().resolve()
    profiles = expand(args.profile)
    saved = None
    if args.action == "verify" and not args.profile:
        saved = selection.read(home)
        if saved:
            profiles = saved.profiles
        elif not args.json:
            print("No saved selection. Checking only base. Use -p NAME to verify more.")
    items = load(profiles)
    supported = system.target()
    installing = args.action == "install" and not args.dry_run
    if installing and (not supported or os.geteuid() == 0):
        raise Error("Install as an ordinary user on Pop!_OS 26.04 x86_64")
    approvals = external.load(args.external_tools)
    if saved:
        saved.require_pins(items, set(approvals))
    states = observe(items, home, approvals)
    checks = None
    if args.action == "verify" and args.health:
        checks = health.check(home, states, approvals)
    ready = report(states, supported, getattr(args, "json", False), profiles, checks)
    if installing and args.profile:
        after = setup.reconcile(
            home,
            profiles,
            states,
            approvals,
            selection.read(home),
            allow_vendor=args.allow_vendor_repos,
            guided=False,
        )
        if not ready:
            ready = report(after, supported, False, profiles)
    elif installing and not ready:
        apply(states, home, args.allow_vendor_repos)
        ready = report(observe(items, home, approvals), supported, False, profiles)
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
