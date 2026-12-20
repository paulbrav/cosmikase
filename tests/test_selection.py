"""Setup's only memory is the user's selection and an interrupted step, never success."""

import json
from dataclasses import replace

import pytest

from cosmikase import selection
from cosmikase.model import Error, Item
from cosmikase.selection import LOCATION, Selection

CHOICE = Selection(["claude"], [], ["tools/claude"])


def test_private_record_and_repeat(tmp_path):
    assert selection.read(tmp_path) is None
    assert not list(tmp_path.iterdir())
    path = tmp_path / LOCATION
    with selection.locked(tmp_path):
        selection.save(tmp_path, CHOICE)
        initial = path.stat()
        assert initial.st_mode & 0o777 == 0o600
        selection.save(tmp_path, CHOICE)
        assert path.stat().st_ino == initial.st_ino
        with pytest.raises(Error, match="running"), selection.locked(tmp_path):
            pytest.fail("locked twice")
    with selection.locked(tmp_path):
        selection.save(tmp_path, replace(CHOICE, step="complete"))
    assert selection.read(tmp_path) == replace(CHOICE, step="complete")
    assert list(path.parent.iterdir()) == [path]


@pytest.mark.parametrize("part", [".local", ".local/state", ".local/state/cosmikase", LOCATION])
def test_state_never_writes_through_link(tmp_path, part):
    path = tmp_path / part
    path.parent.mkdir(parents=True, exist_ok=True)
    other = tmp_path / "other"
    other.mkdir()
    path.symlink_to(other)
    with pytest.raises(Error, match="Check"):
        selection.read(tmp_path)
    with pytest.raises(Error, match="Check"), selection.locked(tmp_path):
        selection.save(tmp_path, CHOICE)
    assert path.is_symlink() and not list(other.iterdir())


@pytest.mark.parametrize(
    "change",
    [
        {"profiles": ["../../anything"]},
        {"profiles": ["claude", "claude"]},
        {"profiles": "shell"},
        {"step": "\033[2J"},
        {"other": 123},
        {"release": ""},
        {"external": 1},
        {"changes": [None]},
    ],
)
def test_malformed_selection_preserved(tmp_path, change):
    path = tmp_path / LOCATION
    with selection.locked(tmp_path):
        selection.save(tmp_path, CHOICE)
        path.write_text(json.dumps({**json.loads(path.read_text()), **change}))
        data = path.read_bytes()
        with pytest.raises(Error, match="Check"):
            selection.save(tmp_path, CHOICE)
        assert path.read_bytes() == data


def test_preserve_foreign_and_shared_files(tmp_path):
    path = tmp_path / LOCATION
    path.parent.mkdir(parents=True)
    path.write_text("unrelated\n")
    for mode in (0o600, 0o644):
        path.chmod(mode)
        with pytest.raises(Error, match="Check"):
            selection.read(tmp_path)
    path.chmod(0o600)
    (tmp_path / "outside").hardlink_to(path)
    with pytest.raises(Error, match="Check"):
        selection.read(tmp_path)
    assert path.read_text() == "unrelated\n"


def test_atomic_failure(tmp_path, monkeypatch):
    def fail(*args):
        raise OSError("disk full")

    with selection.locked(tmp_path):
        selection.save(tmp_path, CHOICE)
        monkeypatch.setattr(selection.os, "replace", fail)
        with pytest.raises(OSError, match="disk full"):
            selection.save(tmp_path, replace(CHOICE, step="complete"))
        assert selection.read(tmp_path) == CHOICE
    assert list((tmp_path / LOCATION).parent.iterdir()) == [tmp_path / LOCATION]


def test_intent_tracks_pending_changes_across_retries():
    git, claude = Item("apt", "git"), Item("tools", "claude")
    retry = selection.intent(CHOICE, ["claude"], {git: "missing", claude: "managed"})
    assert retry.changes == ["tools/claude", "apt/git"]
    finished = selection.intent(retry, ["claude"], {git: "managed", claude: "managed"})
    assert finished == replace(retry, step="complete")
    assert selection.intent(finished, ["claude"], {claude: "missing"}) == CHOICE
    selected = selection.intent(None, ["agents", "claude"], {claude: "external"})
    assert selected.profiles == ["codex", "claude", "agy"]
    with pytest.raises(Error, match="external-tools"):
        selected.require_pins([claude], set())


def test_unreadable_selection_never_falls_back_to_base(tmp_path, monkeypatch):
    from pathlib import Path

    with selection.locked(tmp_path):
        selection.save(tmp_path, CHOICE)
    lstat = Path.lstat

    def inaccessible(path):
        if path == tmp_path / LOCATION:
            raise PermissionError
        return lstat(path)

    monkeypatch.setattr(Path, "lstat", inaccessible)
    with pytest.raises(Error, match="Check"):
        selection.read(tmp_path)
