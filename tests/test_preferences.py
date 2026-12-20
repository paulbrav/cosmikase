"""Preference rehearsals use only disposable homes and synthetic Git sources."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

import preferences

ITEM = "skills/sample"
PROVIDERS = ["--provider", "claude", "--provider", "codex"]
INCLUDE = """\
source "$HOME/.local/share/cosmikase/preferences/dotfiles/current/aliases.bash"
export OVERRIDE=private
"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    folder = tmp_path / "test home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setattr(preferences.os, "geteuid", lambda: 1000)
    return folder


def revision(repo, path, text):
    def git(*cmd):
        return subprocess.check_output(
            ["/usr/bin/git", *cmd],
            cwd=repo,
            env={
                "PATH": "/usr/bin:/bin",
                "GIT_CONFIG_GLOBAL": "/dev/null",
                "GIT_CONFIG_NOSYSTEM": "1",
            },
            text=True,
        ).strip()

    repo.mkdir(exist_ok=True)
    git("init", "-q")
    file = repo / path
    file.parent.mkdir(parents=True, exist_ok=True)
    if file.is_symlink():
        file.unlink()
    if isinstance(text, Path):
        file.symlink_to(text)
    else:
        file.write_text(text)
    git("add", "--", path)
    git("-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-qm", "edit")
    return git("rev-parse", "HEAD")


def run(action, resource, commit, repo=None, providers=()):
    args = [action, resource, "--revision", commit, *providers]
    if repo is not None:
        args.extend(["--source", str(repo)])
    return preferences.main(args)


def state(home):
    """Include inode and mtime to catch unnecessary rewrites, even with equal bytes."""
    return {
        str(x.relative_to(home)): (
            x.lstat().st_ino,
            x.lstat().st_mtime_ns,
            os.readlink(x) if x.is_symlink() else x.read_bytes() if x.is_file() else None,
        )
        for x in home.rglob("*")
    }


def test_independent_pins_no_privileged_operations(home, tmp_path, monkeypatch):
    dots = tmp_path / "local dotfiles"
    skills = tmp_path / "local skills"
    first = revision(dots, "dotfiles/aliases.bash", "export DEMO=yes OVERRIDE=common\n")
    second = revision(dots, "dotfiles/aliases.bash", "export DEMO=changed\n")
    one = revision(skills, f"{ITEM}/SKILL.md", "first")
    two = revision(skills, f"{ITEM}/SKILL.md", "second")
    (skills / ITEM / "SKILL.md").write_text("uncommitted")
    (home / ".bashrc").write_text("edited")
    (home / ".bash_aliases").write_text('source "$HOME/.bash_aliases.local"\n')
    (home / ".bash_aliases.local").write_text(INCLUDE)
    original = state(home)

    assert run("plan", "dotfiles", first, dots) == 0
    assert run("plan", ITEM, one, skills, PROVIDERS) == 0
    assert state(home) == original
    assert run("activate", "dotfiles", first, dots) == 0
    assert run("verify", "dotfiles", first) == 0
    assert run("verify", "dotfiles", second) == 1
    assert (
        subprocess.check_output(
            [
                "/bin/bash",
                "--noprofile",
                "--norc",
                "-c",
                'source "$HOME/.bash_aliases"; echo "$DEMO $OVERRIDE"',
            ],
            env={"HOME": str(home)},
        )
        == b"yes private\n"
    )

    # Only read-only Git commands may run during a skill update.
    checked = subprocess.check_output

    def git_only(cmd, **kwargs):
        assert cmd[:2] == ["/usr/bin/git", "--git-dir=.git"]
        assert cmd[2] in {"cat-file", "ls-tree", "rev-parse"}
        assert kwargs["env"]["GIT_ALLOW_PROTOCOL"] == ""
        return checked(cmd, **kwargs)

    monkeypatch.setattr(subprocess, "check_output", git_only)
    assert run("activate", ITEM, one, skills, PROVIDERS) == 0
    linked = [home / folder / ITEM for folder in [".agents", ".claude", ".codex"]]
    assert all(path.is_symlink() and (path / "SKILL.md").read_text() == "first" for path in linked)
    before = state(home)
    assert run("activate", ITEM, one, skills, PROVIDERS) == 0
    assert run("verify", ITEM, one, providers=PROVIDERS) == 0
    assert state(home) == before
    assert run("activate", ITEM, two, skills) == 0
    assert all((path / "SKILL.md").read_text() == "second" for path in linked)
    assert run("verify", "dotfiles", first) == 0
    skills.rename(tmp_path / "unavailable")
    stable = state(home)
    assert run("activate", ITEM, one, skills) == 2
    assert state(home) == stable
    assert run("rollback", ITEM, one, providers=PROVIDERS) == 0
    assert all((path / "SKILL.md").read_text() == "first" for path in linked)
    final = state(home)
    assert run("rollback", ITEM, one, providers=PROVIDERS) == 0
    assert state(home) == final
    for name in [*original, ".claude/skills/sample", ".codex/skills/sample"]:
        assert final[name] == before[name]


def test_existing_aliases_remain_intact(home, tmp_path):
    repo = tmp_path / "repo"
    pin = revision(repo, f"{ITEM}/SKILL.md", "synthetic")
    (home / ".claude/skills").mkdir(parents=True)
    (home / ".codex").mkdir()
    (home / ".claude" / ITEM).symlink_to(home / ".agents" / ITEM)
    (home / ".codex/skills").symlink_to("../.agents/skills")
    original = state(home)
    assert run("activate", ITEM, pin, repo, PROVIDERS) == 0
    assert all((home / base / ITEM / "SKILL.md").is_file() for base in (".claude", ".codex"))
    assert original.items() <= state(home).items()


@pytest.mark.parametrize(
    "conflict",
    [
        ".agents/skills/sample",
        ".claude/skills/sample",
        ".codex/skills",
        ".local/share/cosmikase",
        ".agents",
    ],
)
@pytest.mark.parametrize("kind", ["file", "link", "broken"])
def test_user_conflicts_refused_before_writing(home, tmp_path, conflict, kind):
    repo = tmp_path / "repo"
    pin = revision(repo, f"{ITEM}/SKILL.md", "synthetic")
    collision = home / conflict
    collision.parent.mkdir(parents=True, exist_ok=True)
    external = tmp_path / "external"
    if kind == "file":
        collision.write_text("edited")
    else:
        collision.symlink_to(external)
        if kind == "link":
            external.mkdir()
    before = state(home)
    assert run("activate", ITEM, pin, repo, PROVIDERS) == 1
    assert state(home) == before
    assert not external.exists() or not list(external.iterdir())


def test_refuse_changes_to_activated_or_saved_snapshots(home, tmp_path):
    repo = tmp_path / "repo"
    one = revision(repo, f"{ITEM}/SKILL.md", "first")
    two = revision(repo, f"{ITEM}/SKILL.md", "second")
    assert run("activate", ITEM, one, repo) == 0
    previous = (home / ".agents" / ITEM / "SKILL.md").resolve()
    assert run("activate", ITEM, two, repo) == 0
    previous.chmod(0o600)
    previous.write_text("edited by user")
    before = state(home)
    assert run("rollback", ITEM, one) == 1
    assert state(home) == before
    (home / ".agents" / ITEM / "extra").symlink_to(tmp_path / "private")
    before = state(home)
    assert run("activate", ITEM, two, repo) == 1
    assert run("verify", ITEM, two) == 1
    assert state(home) == before


def test_deny_unpinned_selections_and_unsafe_sources(home, tmp_path):
    repo = tmp_path / "repo"
    pin = revision(repo, f"{ITEM}/SKILL.md", "demo")
    assert run("activate", ITEM, "HEAD", repo) == 1
    assert run("activate", ITEM, pin[:8], repo) == 1
    assert run("activate", "skills/../sample", pin, repo) == 1
    assert run("activate", "skills/missing", pin, repo) == 1
    assert run("activate", "dotfiles", pin, repo) == 1
    assert run("activate", ITEM, "f" * 40, repo) == 2
    assert run("rollback", ITEM, pin) == 1
    linked = revision(repo, f"{ITEM}/link", tmp_path / "private")
    assert run("activate", ITEM, linked, repo) == 1
    instructions = revision(repo, f"{ITEM}/AGENTS.md", "project instructions")
    assert run("activate", ITEM, instructions, repo) == 1
    assert not list(home.iterdir())


def test_isolated_python_entrypoint(home, tmp_path):
    repo = tmp_path / "repo"
    pin = revision(repo, "dotfiles/aliases.bash", "false")
    result = subprocess.run(
        [
            sys.executable,
            "-IB",
            preferences.__file__,
            "plan",
            "dotfiles",
            "--source",
            str(repo),
            "--revision",
            pin,
        ],
        env={"HOME": str(home)},
        capture_output=True,
        text=True,
    )
    if os.getuid() == 0:
        assert result.returncode == 1
    else:
        assert result.returncode == 0
        assert pin in result.stdout
    assert not list(home.iterdir())


def test_dotfile_failure_retry_and_rollback(home, tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    first = revision(repo, "dotfiles/aliases.bash", "first")
    second = revision(repo, "dotfiles/aliases.bash", "second")
    assert run("activate", "dotfiles", first, repo) == 0
    active = home / preferences.STATE / "dotfiles/current/aliases.bash"

    def interrupted(link, target):
        raise OSError("interrupted switch")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", interrupted)
        assert run("activate", "dotfiles", second, repo) == 2
    assert active.read_text() == "first"
    assert run("activate", "dotfiles", second, repo) == 0
    assert active.read_text() == "second"
    repo.rename(tmp_path / "offline")
    assert run("rollback", "dotfiles", first) == 0
    assert active.read_text() == "first"
    root = home / preferences.STATE / "dotfiles"
    (root / second).rename(root / ("f" * 40))
    assert run("rollback", "dotfiles", "f" * 40) == 1
    assert active.read_text() == "first"


def test_approved_assets_preserve_executable_and_do_not_run(home, tmp_path):
    repo = tmp_path / "repo"
    revision(repo, f"{ITEM}/SKILL.md", "synthetic")
    asset = repo / ITEM / "scripts/action"
    asset.parent.mkdir()
    asset.touch(mode=0o700)
    pin = revision(repo, f"{ITEM}/scripts/action", '#!/bin/bash\ntouch "$HOME/ran"\n')
    assert run("activate", ITEM, pin, repo) == 0
    copied = home / ".agents" / ITEM / "scripts/action"
    assert os.access(copied, os.X_OK)
    assert not (home / "ran").exists()
