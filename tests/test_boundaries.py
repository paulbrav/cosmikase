"""Regressions from independent reviews of the first Pop 26 implementation."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from cosmikase import apt, cli, files, flatpak, system, tools
from cosmikase.model import ROOT, Error, Item


def test_selected_python_runs_entrypoint(tmp_path):
    run = subprocess.run(
        [sys.executable, "-I", "-B", str(ROOT / "src/main.py"), "plan", "--json"],
        check=True,
        cwd=tmp_path,
        env={"HOME": str(tmp_path)},
        capture_output=True,
        text=True,
    )
    resources = json.loads(run.stdout)["resources"]
    assert "apt/git" in resources
    assert "tools/chezmoi" not in resources


@pytest.mark.parametrize("location", [".rustup", ".rustup/settings.toml", ".rustup/toolchains"])
def test_linked_rust_conflict(tmp_path, location):
    linked = tmp_path / location
    linked.parent.mkdir(parents=True, exist_ok=True)
    linked.symlink_to(tmp_path / "external")
    with pytest.raises(Error):
        tools.install(tmp_path, "rust")
    assert not (tmp_path / "external").exists()


@pytest.mark.parametrize("default", ["1", '"../.."', '"stable-x86_64-unknown-linux-gnu"'])
def test_rust_malformed_or_empty(tmp_path, default):
    root = tmp_path / ".rustup"
    (root / "toolchains/stable-x86_64-unknown-linux-gnu/bin/rustc").mkdir(parents=True)
    (root / "settings.toml").write_text("default_toolchain = " + default)
    assert tools.status(tmp_path, "rust") == "conflict"


@pytest.mark.parametrize(
    "tool,path",
    [
        ("codex", ".local/bin/codex"),
        ("claude", ".local/bin/claude"),
        ("node", tools.NODE_DIR + "/bin/npm"),
        ("node", ".nvm"),
    ],
)
def test_unowned_user_tool(tmp_path, tool, path):
    collision = tmp_path / path
    collision.parent.mkdir(parents=True, exist_ok=True)
    collision.symlink_to(tmp_path / "missing-target")
    with pytest.raises(Error, match="Conflicting"):
        tools.install(tmp_path, tool)
    assert collision.is_symlink()


def test_source_link_refused(monkeypatch, tmp_path):
    monkeypatch.setattr(files, "ROOT", tmp_path)
    src = tmp_path / "assets"
    src.mkdir()
    (tmp_path / "private").write_text("private")
    (src / "dot_bash_aliases").symlink_to(tmp_path / "private")
    with pytest.raises(Error, match="Invalid source"):
        files.status(tmp_path, "shell")


@pytest.mark.parametrize(
    "ext,contents,active",
    [
        ("list", "deb [signed-by=/some/key] https://example.org/apt/ stable main", True),
        ("list", "# deb https://example.org/apt/ stable main", False),
        ("sources", "Types: deb\nURIs: https://example.org/apt\nSuites: stable", True),
        ("sources", "Types: deb\nURIs:https://example.org/apt\nSuites: stable", True),
        ("sources", "Types: deb\nURIs:\n https://example.org/apt/\nSuites: stable", True),
        ("sources", "Types: deb\nURIs: https://example.org/apt\nEnabled: no", False),
    ],
)
def test_duplicate_sources(tmp_path, ext, contents, active):
    directory = tmp_path / "sources.list.d"
    directory.mkdir()
    (directory / f"other.{ext}").write_text(contents)
    assert apt.duplicate("https://example.org/apt", directory / "ours.sources", tmp_path) == active


def test_existing_package_without_source(monkeypatch, tmp_path):
    monkeypatch.setattr(apt.Channel, "state", lambda *args: "missing")
    monkeypatch.setattr(system, "installed", lambda: {"code": "1"})
    item = Item("vendor", "code")
    assert cli.observe([item], tmp_path) == {item: "conflict"}


@pytest.mark.parametrize(
    "url,options,scope,origin,result",
    [
        ("https://example.org", "", "user", "flathub", "conflict"),
        (flatpak.URL, "no-gpg-verify", "user", "flathub", "conflict"),
        (flatpak.URL, "disabled", "user", "flathub", "conflict"),
        (flatpak.URL, "", "user", "elsewhere", "conflict"),
        (flatpak.URL, "", "user", "flathub", "ok"),
        (flatpak.URL, "", "system", "flathub", "external"),
        (flatpak.URL, "", "both", "flathub", "conflict"),
    ],
)
def test_flatpak_trust(monkeypatch, url, options, scope, origin, result):
    monkeypatch.setattr(flatpak, "BIN", str(Path(sys.executable)))

    def run(binary, action, mode, *args, **kwargs):
        if action == "remotes":
            return f"flathub\t{url}\t{options}\n"
        if mode == f"--{scope}" or scope == "both":
            return f"org.test.App\t{origin}\n"
        return ""

    monkeypatch.setattr(system, "run", run)
    assert flatpak.observe(["org.test.App"]) == {"org.test.App": result}


def test_no_unsafe_legacy_files(tmp_path):
    (tmp_path / ".local/bin").mkdir(parents=True)
    (tmp_path / ".local/bin/codex").mkdir()
    assert tools.status(tmp_path, "codex") == "conflict"
