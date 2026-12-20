"""Review an offline plan, get consent once, and reconcile the approved selection."""

import os
import sys
from dataclasses import replace
from pathlib import Path

from . import RELEASE, engine, external, preflight, selection, system, ui
from .model import Error, Item, expand, load
from .selection import Selection


def resume_hint(external_tools: bool) -> str:
    suffix = " --external-tools FILE" if external_tools else ""
    return f"./cosmikase setup --resume{suffix}"


def reconcile(
    home: Path,
    profiles: list[str],
    states: dict[Item, str],
    approvals: dict[str, external.Approval],
    previous: Selection | None,
    *,
    allow_vendor: bool,
    guided: bool,
    interactive: bool = False,
) -> dict[Item, str]:
    """Checkpoint each phase. A retry determines all remaining work from live observations."""
    if "conflict" in states.values():
        raise Error("Resolve conflicts before installing or deselect the conflicting options.")
    if not allow_vendor and any(i.kind == "vendor" and s == "missing" for i, s in states.items()):
        raise Error("Review third-party APT sources before passing --allow-vendor-repos.")
    with selection.locked(home):
        if (
            selection.read(home) != previous
            or engine.observe(list(states), home, approvals) != states
        ):
            raise Error("The selection or plan changed. Review the current plan again.")
        choice = selection.intent(previous, profiles, states)

        def checkpoint(step: str) -> None:
            nonlocal choice
            updated = replace(choice, step=step)
            selection.save(home, updated)
            choice = updated

        selection.save(home, choice)
        if "missing" not in states.values():
            return states
        try:
            if guided:
                print("Checking connectivity and package state", flush=True)
                issues = preflight.check(home, states, online=True)
                if issues:
                    raise Error(" ".join(issues))
            engine.apply(
                states,
                home,
                allow_vendor,
                checkpoint=checkpoint,
                approvals=approvals,
                interactive=interactive,
            )
            checkpoint("verify")
            after = engine.observe(list(states), home, approvals)
            if all(value in engine.READY for value in after.values()):
                checkpoint("complete")
            return after
        finally:
            if choice.step != "complete":
                print(
                    f"\nSetup stopped during {choice.step}. Completed changes are preserved.",
                    file=sys.stderr,
                )
                print(
                    "Review the remaining work with " + resume_hint(bool(choice.external)),
                    file=sys.stderr,
                )


def cancel() -> int:
    print("Cancelled. No changes made.")
    return 130


def run(
    profiles: list[str],
    *,
    resume: bool,
    dry_run: bool,
    yes: bool,
    allow_vendor: bool,
    pins: Path | None,
) -> int:
    if yes and not (profiles or resume):
        raise Error("Use --yes with an explicit -p PROFILE (including -p base) or --resume.")
    if not dry_run and (not system.target() or os.geteuid() == 0):
        raise Error(
            "Run setup as an ordinary user on Pop!_OS 26.04 x86_64. Try --dry-run to preview."
        )
    home = Path.home().resolve()
    previous = selection.read(home)
    ui.welcome()
    if resume:
        if not previous:
            raise Error("No saved selection. Start with ./cosmikase setup.")
        if previous.release != RELEASE and yes:
            raise Error(
                "This release has changed. Review ./cosmikase setup --resume without --yes."
            )
        print(f"  Previous run   {previous.release} · last step {previous.step}")
        profiles = previous.profiles
    elif not profiles and not dry_run:
        preset = ui.presets(previous)
        if preset is None:
            return cancel()
        choices, resume = preset
        selected = ui.customize(choices)
        if selected is None:
            return cancel()
        profiles = selected
    approvals = external.load(pins)
    while True:
        profiles = expand(profiles)
        items = load(profiles)
        if previous and resume:
            previous.require_pins(items, set(approvals))
        states = engine.observe(items, home, approvals)
        issues = preflight.check(home, states)
        ui.review(profiles, states, preflight.summary(home, states), issues)
        blocked = bool(issues) or "conflict" in states.values()
        if dry_run:
            print("Preview only. No changes made.")
            return int(blocked)
        if yes:
            if blocked:
                raise Error("Setup is blocked. Resolve the items above and retry.")
            break
        action = ui.confirm(blocked)
        if action == "recheck":
            continue
        if action == "edit":
            selected = ui.customize(profiles)
            if selected is not None:
                profiles = selected
                continue
        if action != "install":
            return cancel()
        if not allow_vendor and any(
            i.kind == "vendor" and s == "missing" for i, s in states.items()
        ):
            if ui.ask("Allow the listed persistent third-party APT sources? [y/N]") not in {
                "yes",
                "y",
            }:
                return cancel()
            allow_vendor = True
        break
    ui.title("4   Install and verify")
    after = reconcile(
        home,
        profiles,
        states,
        approvals,
        previous,
        allow_vendor=allow_vendor,
        guided=True,
        interactive=not yes,
    )
    failed = [item.label for item, value in after.items() if value not in engine.READY]
    if failed:
        ui.line("Incomplete", failed)
        return 1
    pinned = any(i.kind == "tools" and s == "external" for i, s in after.items())
    ui.complete(after, [item for item, state in states.items() if state == "missing"], pinned)
    return 0
