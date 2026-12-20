"""Private setup intent. Always inspect installed resources again, even after completion."""

import fcntl
import json
import os
import re
import stat
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from . import RELEASE
from .external import MINIMUM
from .model import Error, Item, expand

LOCATION = ".local/state/cosmikase/selection.json"
INVALID = f"Check ~/{LOCATION} privately before continuing. Keep a backup of unfamiliar files."


@dataclass(frozen=True)
class Selection:
    profiles: list[str]
    external: list[str]
    changes: list[str]
    step: str = "preflight"
    release: str = RELEASE

    def require_pins(self, items: list[Item], supplied: set[str]) -> None:
        tools = {item.name for item in items if item.kind == "tools"}
        missing = sorted(tools.intersection(self.external) - supplied)
        if missing:
            raise Error(
                "Supply --external-tools FILE with the reviewed sections for "
                + ", ".join(missing)
                + ". Approvals are never saved."
            )


def _path(home: Path) -> Path:
    path = home
    for part in LOCATION.split("/")[:-1]:
        path /= part
        try:
            if not stat.S_ISDIR(path.lstat().st_mode):
                raise Error(INVALID)
        except FileNotFoundError:
            break
        except OSError as exc:
            raise Error(INVALID) from exc
    return home / LOCATION


def read(home: Path) -> Selection | None:
    path = _path(home)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise Error(INVALID) from exc
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
        or info.st_nlink != 1
        or info.st_size > 65_536
    ):
        raise Error(INVALID)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.keys() != Selection.__annotations__.keys():
            raise Error(INVALID)
        entry = Selection(**data)
        if (
            not isinstance(entry.external, list)
            or not all(isinstance(t, str) and t in MINIMUM for t in entry.external)
            or len(set(entry.external)) != len(entry.external)
            or not isinstance(entry.profiles, list)
            or not all(
                isinstance(p, str) and re.fullmatch(r"[a-z][a-z0-9-]*", p) for p in entry.profiles
            )
            or expand(entry.profiles) != entry.profiles
            or not isinstance(entry.changes, list)
            or not all(
                isinstance(c, str) and re.fullmatch(r"[a-z]+/[A-Za-z0-9_+.-]+", c)
                for c in entry.changes
            )
            or not isinstance(entry.step, str)
            or not re.fullmatch(r"[a-z][a-z0-9./_-]*", entry.step)
            or not isinstance(entry.release, str)
            or not re.fullmatch(r"[A-Za-z0-9._-]+", entry.release)
        ):
            raise Error(INVALID)
    except (ValueError, TypeError, RecursionError) as exc:
        raise Error(INVALID) from exc
    return entry


def save(home: Path, selection: Selection) -> None:
    """Atomically replace only our validated private record while holding the directory lock."""
    path = _path(home)
    if read(home) == selection:
        return
    with tempfile.NamedTemporaryFile(
        dir=path.parent, mode="w", encoding="utf-8", delete_on_close=False
    ) as temp:
        json.dump(asdict(selection), temp, indent=2, sort_keys=True)
        temp.write("\n")
        temp.flush()
        os.fsync(temp.fileno())
        os.replace(temp.name, path)


@contextmanager
def locked(home: Path) -> Generator[None, None, None]:
    """Prevent concurrent setup sessions from racing, with no persistent lock file."""
    directory = _path(home).parent
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Error("Another setup is running. Wait for it to finish, then retry.") from exc
        yield
    finally:
        os.close(fd)


def intent(previous: Selection | None, profiles: list[str], states: dict[Item, str]) -> Selection:
    missing = [item.label for item, state in states.items() if state == "missing"]
    external = [i.name for i, state in states.items() if state == "external" and i.kind == "tools"]
    chosen = Selection(expand(profiles), external, missing)
    if (
        previous is not None
        and previous.release == RELEASE
        and previous.profiles == chosen.profiles
        and previous.external == external
    ):
        if not missing:
            return replace(previous, step="complete")
        if previous.step != "complete":
            chosen = replace(chosen, changes=list(dict.fromkeys([*previous.changes, *missing])))
    return chosen if missing else replace(chosen, step="complete")
