"""Publish optional files offline and test actual binary downloads only by request."""

import os
from pathlib import Path

import pytest

from cosmikase import agent_profile, files, health, system, tools
from cosmikase.model import Error, Item, load


def test_publish_selected_assets(tmp_path, monkeypatch):
    monkeypatch.setattr(system, "run", lambda *a, **kw: pytest.fail("unexpected command"))
    monkeypatch.setattr(system, "download", lambda *a, **kw: pytest.fail("unexpected download"))
    for path in [
        ".ssh/config",
        ".cursor/mcp.json",
        ".bashrc",
        ".config/Code/User/settings.json",
        ".local/bin/chezmoi",
    ]:
        p = tmp_path / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("marker")
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    files.apply(tmp_path, ["shell"])
    shell = tmp_path / ".bash_aliases"
    assert shell.read_bytes() == files.source("shell").read_bytes()
    initial = shell.stat()
    assert files.status(tmp_path, "tiling") == "missing"
    files.apply(tmp_path, list(files.FILES))
    assert shell.stat().st_ino == initial.st_ino
    assert shell.stat().st_mtime_ns == initial.st_mtime_ns
    assert all(files.status(tmp_path, n) == "ok" for n in files.FILES)
    assert all(p.read_bytes() == b for p, b in before.items())
    assert not (tmp_path / ".config/chezmoi").exists()


def test_cosmic_preferences_and_shell_are_independent(tmp_path):
    shell = tmp_path / ".bash_aliases"
    shell.write_text("personal aliases")
    files.apply(tmp_path, ["tiling", "hint"])
    assert files.status(tmp_path, "tiling") == "ok"
    assert files.status(tmp_path, "hint") == "ok"
    with pytest.raises(Error, match="Refusing to replace"):
        files.apply(tmp_path, ["shell"])
    assert shell.read_text() == "personal aliases"


@pytest.mark.skipif(
    os.getenv("COSMIKASE_TOOL_TEST") != "1", reason="requires verified runtime downloads"
)
def test_user_tools(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / ".local/bin"))
    for name in ("uv", "node", "codex", "claude", "agy"):
        tools.install(tmp_path, name)
        assert tools.status(tmp_path, name) == "ok"
    env = system.clean_env(tmp_path)
    assert not (tmp_path / ".bash_aliases").exists()
    login = env | {"PATH": f"{tmp_path}/.local/bin:/usr/bin:/bin"}
    assert system.run("node", "--version", capture=True, env=login).strip() == tools.NODE
    assert system.run("npm", "--version", capture=True, env=login).strip()
    assert system.run(
        "/bin/bash",
        "-c",
        'export NVM_DIR="$HOME/.nvm"; . "$NVM_DIR/nvm.sh"; node -v; npm -v',
        env=env,
        capture=True,
    ).startswith(tools.NODE)
    assert Path(tmp_path / ".local/bin/uv").is_file()
    monkeypatch.setattr(system, "target", lambda: True)
    checks = health.check(tmp_path, {Item("tools", n): "managed" for n in ("node", "uv")}, {})
    assert checks == dict.fromkeys(("node", "npm", "uv", "uvx"), "ready")
    for name in agent_profile.VERSIONS:
        assert agent_profile.check_cli(tmp_path, name, None).health == "ready"


def test_agy_profile_and_wrapper_preservation(tmp_path):
    assert Item("tools", "agy") in load(["agents"])
    assert Item("tools", "agy") not in load([])
    entry = tmp_path / ".local/bin/agy"
    entry.parent.mkdir(parents=True)
    marker = b"#!/bin/sh\nexit 1\n"
    entry.write_bytes(marker)
    entry.chmod(0o755)
    with pytest.raises(Error, match="Conflicting"):
        tools.install(tmp_path, "agy")
    assert entry.read_bytes() == marker
