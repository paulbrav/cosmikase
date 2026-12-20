"""Opt-in real binary tests, without sudo or touching the current home."""

import os
from pathlib import Path

import pytest

from cosmikase import agent_profile, files, system, tools


@pytest.mark.skipif(
    os.getenv("COSMIKASE_RENDER_TEST") != "1", reason="requires verified release download"
)
def test_render(tmp_path):
    for path in [".ssh/config", ".cursor/mcp.json", ".bashrc", ".config/Code/User/settings.json"]:
        p = tmp_path / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("marker")
    tools.install(tmp_path, "chezmoi")
    assert tools.status(tmp_path, "chezmoi") == "ok"
    before = {
        p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file() and ".local" not in p.parts
    }
    files.apply(tmp_path, ["shell"])
    assert files.status(tmp_path, "tiling") == "missing"
    files.apply(tmp_path, list(files.FILES))
    assert all(files.status(tmp_path, n) == "ok" for n in files.FILES)
    assert all(p.read_bytes() == b for p, b in before.items())
    assert not (tmp_path / ".config/chezmoi").exists()


@pytest.mark.skipif(
    os.getenv("COSMIKASE_TOOL_TEST") != "1", reason="requires verified runtime downloads"
)
def test_user_tools(tmp_path, monkeypatch):
    for name in ("uv", "node", "codex", "claude", "agy"):
        tools.install(tmp_path, name)
        assert tools.status(tmp_path, name) == "ok"
    env = system.clean_env(tmp_path)
    assert system.run(
        "/bin/bash",
        "-c",
        'export NVM_DIR="$HOME/.nvm"; . "$NVM_DIR/nvm.sh"; node -v; npm -v',
        env=env,
        capture=True,
    ).startswith(tools.NODE)
    assert Path(tmp_path / ".local/bin/uv").is_file()
    monkeypatch.setenv("PATH", str(tmp_path / ".local/bin"))
    for name in agent_profile.VERSIONS:
        assert agent_profile.check_cli(tmp_path, name, None).health == "ready"


def test_agy_profile_and_wrapper_preservation(tmp_path):
    from cosmikase.model import Error, Item, load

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
