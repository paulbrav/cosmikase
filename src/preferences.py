"""Activate one reviewed, local Git tree for an ordinary account, outside provisioning."""

import argparse
import fcntl
import hashlib
import os
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

REVISION = r"[a-f0-9]{40}(?:[a-f0-9]{24})?"
STATE = Path(".local/share/cosmikase/preferences")
Tree = dict[str, tuple[int, bytes]]


class Conflict(Exception):
    """The requested operation cannot preserve the user's files."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise Conflict(message)


def read_tree(source: Path, revision: str, resource: str) -> Tree:
    """Read committed bytes only. Never checkout, run filters, source files, or fetch."""

    def git(*args: str) -> bytes:
        return subprocess.check_output(
            ["/usr/bin/git", "--git-dir=.git", *args],
            cwd=source,
            stderr=subprocess.DEVNULL,
            env={
                "PATH": "/usr/bin:/bin",
                "GIT_ALLOW_PROTOCOL": "",
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": "/dev/null",
                "GIT_NO_REPLACE_OBJECTS": "1",
                "GIT_NO_LAZY_FETCH": "1",
                "GIT_OPTIONAL_LOCKS": "0",
            },
        )

    require(
        git("rev-parse", "--verify", revision + "^{commit}").strip() == revision.encode(),
        "Expected a full commit ID",
    )
    entries = git("ls-tree", "-rz", revision, "--", resource)
    tree: Tree = {}
    for entry in entries.split(b"\0")[:-1]:
        header, path = entry.decode().split("\t", 1)
        mode, kind, oid = header.split()
        require(kind == "blob" and mode in {"100644", "100755"}, "Links and submodules refused")
        require(path.startswith(resource + "/"), "Unexpected Git tree")
        name = path[len(resource) + 1 :]
        for part in name.split("/"):
            require(
                bool(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. -]*", part))
                and part not in {"AGENTS.md", "CLAUDE.md"},
                "Unsupported name in selected tree",
            )
        tree[name] = (0o500 if mode == "100755" else 0o400, git("cat-file", "blob", oid))
    minimum = "aliases.bash" if resource == "dotfiles" else "SKILL.md"
    require(minimum in tree and bool(tree[minimum][1].strip()), f"Missing or empty {minimum}")
    return tree


def digest(tree: Tree, destination: Path) -> str:
    # Include the resource and requested commit so a moved version cannot pass rollback.
    owner, name, revision = destination.parts[-3:]
    checksum = hashlib.sha256(f"{owner}/{name}/{revision}\0".encode())
    for name, (mode, data) in sorted(tree.items()):
        checksum.update(f"{name}\0{mode}\0{len(data)}\0".encode())
        checksum.update(data)
    return checksum.hexdigest()


def directory(path: Path) -> None:
    """Refuse even dangling symlinks before reading or creating descendants."""
    for parent in [*reversed(path.parents), path]:
        require(
            not parent.is_symlink() and (not parent.exists() or parent.is_dir()),
            "Linked or conflicting parent directory",
        )


def snapshot(path: Path, *, staged_for: Path | None = None) -> Tree:
    files = path / "files"
    checksum = path / "sha256"
    directory(files)
    require(
        files.is_dir() and not checksum.is_symlink() and checksum.is_file(),
        "Missing or invalid snapshot",
    )
    tree: Tree = {}
    for folder, dirs, names in files.walk(on_error=raise_error):
        for name in dirs + names:
            child = folder / name
            mode = child.lstat().st_mode
            if stat.S_ISDIR(mode):
                continue
            require(stat.S_ISREG(mode), "Unexpected file type in snapshot")
            tree[str(child.relative_to(files))] = (stat.S_IMODE(mode), child.read_bytes())
    require(
        bool(tree) and digest(tree, staged_for or path) == checksum.read_text(), "Snapshot changed"
    )
    return tree


def raise_error(error: OSError) -> None:
    raise error


def store(path: Path, tree: Tree) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        stage = Path(tmp)
        for name, (mode, data) in tree.items():
            file = stage / "files" / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
            file.chmod(mode)
        (stage / "sha256").write_text(digest(tree, path))
        require(snapshot(stage, staged_for=path) == tree, "Staged content mismatch")
        require(not path.is_symlink() and not path.exists(), "Snapshot already exists")
        stage.rename(path)


def points_to(link: Path, target: Path) -> bool:
    return link.is_symlink() and os.readlink(link) in (
        str(target),
        os.path.relpath(target, link.parent),
    )


def active_revision(link: Path, base: Path) -> str | None:
    directory(link.parent)
    if not link.is_symlink():
        require(not link.exists(), "Unowned destination")
        return None
    revision = link.readlink().parent.name
    require(
        bool(re.fullmatch(REVISION, revision)) and points_to(link, base / revision / "files"),
        "Unowned link",
    )
    snapshot(base / revision)
    return revision


def missing_links(home: Path, link: Path, providers: list[str]) -> list[Path]:
    missing = []
    for provider in sorted(set(providers)):
        parent = home / f".{provider}" / "skills"
        directory(parent.parent)
        if points_to(parent, link.parent):
            continue
        directory(parent)
        alias = parent / link.name
        if not points_to(alias, link):
            require(not alias.is_symlink() and not alias.exists(), "Provider link conflict")
            missing.append(alias)
    return missing


def execute(home: Path, args: argparse.Namespace) -> str:
    resource = args.resource
    revision = args.revision
    require(bool(re.fullmatch(REVISION, revision)), "Supply the full lowercase commit ID")
    require(
        bool(re.fullmatch(r"dotfiles|skills/[a-z0-9][a-z0-9-]*", resource)),
        "Select dotfiles or skills/NAME",
    )
    base = home / STATE / resource
    directory(base)
    target = base / revision
    if resource == "dotfiles":
        require(not args.provider, "Only skills can have provider links")
        link = base / "current"
    else:
        link = home / ".agents" / resource
    current = active_revision(link, base)
    missing = missing_links(home, link, args.provider)
    directory(target)
    saved = snapshot(target) if target.exists() else None
    if args.action in {"plan", "activate"}:
        require(args.source is not None, "Specify --source for the local checkout")
        tree = read_tree(args.source, revision, resource)
        require(saved is None or saved == tree, "Snapshot differs from committed source")
    else:
        require(args.source is None, "Verification and rollback use local snapshots")
        if saved is None or current is None:
            raise Conflict("No installed revision")
        tree = saved
    if current == revision and not missing:
        return "ready"
    if args.action == "plan":
        return f"would activate {resource} at {revision}, add {len(missing)} provider links"
    require(args.action != "verify", "Active revision or provider links differ")
    require(args.action != "rollback" or not missing, "Missing provider link")
    if saved is None:
        store(target, tree)
    if current != revision:
        link.parent.mkdir(parents=True, exist_ok=True)
        relative = os.path.relpath(target / "files", link.parent)
        if current is None:
            link.symlink_to(relative)
        else:
            with tempfile.TemporaryDirectory(dir=link.parent) as tmp:
                replacement = Path(tmp) / "new"
                replacement.symlink_to(relative)
                require(active_revision(link, base) == current, "Active link changed")
                replacement.replace(link)
    for alias in missing:
        alias.parent.mkdir(parents=True, exist_ok=True)
        alias.symlink_to(os.path.relpath(link, alias.parent))
    require(
        active_revision(link, base) == revision and not missing_links(home, link, args.provider),
        "Activation verification failed",
    )
    return f"active {resource} at {revision}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=["plan", "activate", "verify", "rollback"])
    parser.add_argument("resource", help="dotfiles or skills/NAME")
    parser.add_argument("--source", type=Path, help="local Git checkout for plan and activate")
    parser.add_argument("--revision", required=True, help="full commit ID")
    parser.add_argument("--provider", action="append", default=[], choices=["claude", "codex"])
    args = parser.parse_args(argv)
    try:
        require(os.geteuid() != 0, "Run as the ordinary user")
        home = Path.home().resolve(strict=True)
        fd = os.open(home, os.O_DIRECTORY | os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            print(execute(home, args))
        finally:
            os.close(fd)
    except Conflict as error:
        print(error, file=sys.stderr)
        return 1
    except (ValueError, OSError, subprocess.CalledProcessError):
        print("Check local source, revision, permissions and concurrent updates", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
