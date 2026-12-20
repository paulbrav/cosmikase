"""Line-oriented setup, usable in a plain terminal and with a screen reader."""

import os
import sys
import textwrap
from pathlib import Path

from . import RELEASE, apt
from .model import FILES, Item
from .selection import LOCATION, Selection

# These labels describe choices. Only the TOML manifests define installed resources.
OPTIONS = {
    "development": "Build tools, Rust, Python (uv), Node.js and npm",
    "desktop": "COSMIC Terminal and JetBrains Mono",
    "code": "VS Code (Microsoft APT)",
    "brave": "Brave browser (Brave APT)",
    "codex": "Codex CLI",
    "claude": "Claude Code",
    "agy": "Antigravity CLI",
    "containers": "Docker, Compose and Buildx",
    "podman": "Podman and uidmap",
    "network": "Tailscale (vendor APT)",
    "research": "Debugging, benchmarking and media tools",
    "signal": "Signal (Flathub)",
    "obsidian": "Obsidian (Flathub)",
    "onlyoffice": "ONLYOFFICE (Flathub)",
    "shell": "Bash aliases, Starship, zoxide and fzf",
    "cosmic": "COSMIC automatic tiling and active window hint",
}
GROUPS = {
    "development": "Development & desktop",
    "codex": "Agents",
    "containers": "Containers & utilities",
    "signal": "Applications",
    "shell": "Personalization",
}


def title(text: str) -> None:
    color = sys.stdout.isatty() and "NO_COLOR" not in os.environ and os.getenv("TERM") != "dumb"
    print("\n" + (f"\033[1;36m{text}\033[0m" if color else text))


def welcome() -> None:
    title("COSMIKASE    /    Pop!_OS 26.04    /    x86_64")
    print(f"{RELEASE}  ·  Choose, review, then install as your normal account.")


def line(label: str, values: list[str]) -> None:
    if values:
        print(
            textwrap.fill(
                ", ".join(values),
                width=78,
                initial_indent=f"  {label:<15}  ",
                subsequent_indent=" " * 19,
                break_long_words=False,
                break_on_hyphens=False,
            )
        )


def ask(prompt: str) -> str:
    try:
        answer = input(prompt + "  > ").strip().lower()
    except EOFError:
        return "q"
    return "q" if answer in {"q", "quit", "cancel"} else answer


def presets(previous: Selection | None) -> tuple[list[str], bool] | None:
    title("1   Choose a starting point")
    print("  1  Minimal      Git, SSH client, curl, rsync, jq, unzip and certificates")
    print("  2  Developer    Minimal plus build tools, Rust, Python tooling and Node")
    if previous:
        print(f"  3  Previous     {previous.release} · last step {previous.step}")
        line("Saved choices", ["base", *previous.profiles])
    default = "3" if previous else "1"
    while True:
        choice = ask(f"Choose a number [{default}] or q to cancel") or default
        if choice == "q":
            return None
        if previous and choice in {"3", "previous"}:
            return previous.profiles.copy(), True
        if choice in {"1", "minimal", "base"}:
            return [], False
        if choice in {"2", "developer", "development"}:
            return ["development"], False
        print("Choose one of the listed starting points.")


def options(selected: list[str]) -> None:
    for index, (name, label) in enumerate(OPTIONS.items(), 1):
        if name in GROUPS:
            print(f"  {GROUPS[name]}")
        mark = "x" if name in selected else " "
        print(f"  {index:2}  [{mark}]  {name:<12} {label}")


def customize(selected: list[str]) -> list[str] | None:
    while True:
        title("2   Customize your workstation")
        print("  Minimal is included. Deselecting a tool never removes it.")
        options(selected)
        value = ask("Toggle numbers or names, e.g. 3 5. Enter to review, q to cancel")
        if value == "q":
            return None
        if not value:
            return selected
        names = {str(n): name for n, name in enumerate(OPTIONS, 1)}
        changes = {names.get(token, token) for token in value.replace(",", " ").split()}
        if not changes or not changes.issubset(OPTIONS):
            print("Use the numbers or names shown. Your selection is unchanged.")
            continue
        selected = [name for name in OPTIONS if (name in selected) != (name in changes)]


def describe(item: Item) -> str:
    if item.kind == "files":
        return "~/" + FILES[item.name]
    return item.name


def remedy(item: Item) -> str:
    if item.kind == "files":
        choice = "shell" if item.name == "shell" else "cosmic"
        return f"Keep your existing settings by deselecting {choice}."
    if item.kind == "tools":
        choice = "development" if item.name in {"uv", "node", "rust"} else item.name
        return f"Check the existing installation and PATH, or deselect {choice}."
    if item.kind == "vendor":
        return "Check the existing key, package version and APT source."
    if item.kind == "flatpak":
        return "Check duplicate installations and the Flathub remote."
    return "Review this resource before continuing."


def review(
    profiles: list[str], states: dict[Item, str], details: list[str], issues: list[str]
) -> None:
    title("3   Review changes")
    line("Profiles", ["base", *profiles])
    pending = [i for i, status in states.items() if status == "missing"]
    existing = [describe(i) for i, status in states.items() if status == "managed"]
    external = [describe(i) for i, status in states.items() if status == "external"]
    blocked = [i for i, status in states.items() if status == "conflict"]
    conflicts = "conflict" if len(blocked) == 1 else "conflicts"
    print(
        f"  {len(pending)} to add  ·  {len(existing) + len(external)} to reuse  ·  {len(blocked)} {conflicts}"
    )
    for kind, label in (
        ("apt", "APT · sudo"),
        ("vendor", "Vendor · sudo"),
        ("tools", "User tools"),
        ("files", "New files"),
        ("flatpak", "Flathub"),
    ):
        line(label, [describe(i) for i in pending if i.kind == kind])
    tools = {item.name for item in pending if item.kind == "tools"}
    locations = {
        "node": "~/.nvm",
        "rust": "~/.rustup",
        "codex": "~/.local/share/cosmikase",
    }
    paths = [path for name, path in locations.items() if name in tools]
    if tools - {"rust"}:
        paths.append("~/.local/bin")
    if "node" in tools and "codex" not in tools:
        paths.append("~/.local/share/cosmikase")
    line("Tool locations", paths)
    line("Already present", existing)
    line("External", external)
    for item in pending:
        if item.kind == "vendor":
            print(f"  Persistent APT source for {item.name}\n    {apt.CHANNELS[item.name].url}")
    if any(i.kind in {"apt", "vendor"} for i in pending):
        print("  APT may add dependencies, upgrade packages or start services.")
        print("  APT simulates the transaction after refreshing package indexes.")
    if any(i.name in {"docker.io", "tailscale"} for i in pending):
        line("May start", [i.name for i in pending if i.name in {"docker.io", "tailscale"}])
    if any(i.kind == "flatpak" for i in pending):
        print("  Missing applications use the per-user Flathub remote.")
    for detail in details:
        print("  " + detail)
    for item in blocked:
        print(f"  Conflict  {describe(item)}\n    {remedy(item)}")
    for problem in issues:
        print(f"  Blocked   {problem}")
    print(f"  Setup saves your approved choices in ~/{LOCATION}.")


def confirm(blocked: bool) -> str:
    prompt = (
        "Recheck [r], edit [e] or cancel [q]" if blocked else "Install [i], edit [e] or cancel [q]"
    )
    while True:
        choice = ask(prompt)
        if choice in {"", "q", "n", "no"}:
            return "cancel"
        if blocked and choice in {"r", "recheck", "retry"}:
            return "recheck"
        if choice in {"e", "edit"}:
            return "edit"
        if not blocked and choice in {"i", "install", "yes", "y"}:
            return "install"


def complete(states: dict[Item, str], additions: list[Item], external: bool) -> None:
    pending = len(additions)
    title("Setup complete")
    print(
        f"  {len(states)}/{len(states)} resources ready  ·  {pending} added  ·  {len(states) - pending} reused"
    )
    if Path("/run/reboot-required").exists():
        print("  Pop!_OS reports that a restart is required.")
    elif any(i.kind in {"files", "tools"} for i in additions):
        print("  Sign out and back in for the new commands or desktop settings.")
    accounts = {
        "codex": "Codex",
        "claude": "Claude",
        "agy": "Antigravity",
        "tailscale": "Tailscale",
        "org.signal.Signal": "Signal",
        "gh": "GitHub CLI",
    }
    line("Manual sign-in", [accounts[i.name] for i in states if i.name in accounts])
    suffix = " --external-tools FILE" if external else ""
    print(f"  Check commands from this folder\n    ./cosmikase verify --health{suffix}")
    print("  No accounts were enrolled. Unselected software was left in place.")
