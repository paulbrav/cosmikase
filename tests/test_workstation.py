import json
import os
import subprocess

import pytest

from cosmikase import apt, cli, files, flatpak, system, tools
from cosmikase.model import ROOT, Error, Item, expand, load


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "apt = [",
        "apt = 'git'",
        "apt = []",
        "apt = [false]",
        "apt = ['--allow-unauthenticated']",
        "apt = ['git-']",
        "apt = ['git+']",
        "apt = ['git', 'git']",
        "apt = ['brave-browser']",
        "flatpak = ['bad name']",
        "tools = ['shell']",
        "tools = ['chezmoi']",
        "files = ['../.ssh/config']",
        "vendor = ['random']",
        "aptt = ['git']",
        "apt = [1]",
        "apt = [{install='false'}]",
    ],
)
def test_invalid_manifest(tmp_path, bad):
    (tmp_path / "base.toml").write_text(bad)
    with pytest.raises(Error):
        load([], tmp_path)


def test_real_profiles():
    profiles = {p.stem for p in (ROOT / "profiles").glob("*.toml")}
    selection = load(sorted(profiles))
    assert len(selection) == len(set(selection))
    assert all(i.kind == "apt" for i in load([]))
    assert Item("apt", "starship") not in load([])
    assert Item("tools", "chezmoi") not in selection
    assert Item("apt", "tldr") not in selection
    assert Item("tools", "node") not in load(["agents"])
    packages = load(sorted(profiles - {"shell", "cosmic"}))
    assert not any(i.kind == "files" for i in packages)
    assert Item("tools", "rust") in packages
    assert selection.index(Item("tools", "node")) < selection.index(Item("tools", "claude"))
    with pytest.raises(Error):
        load(["../base"])


@pytest.mark.parametrize(
    "profile,extra",
    [
        ("desktop", {"apt/fonts-jetbrains-mono", "apt/cosmic-term"}),
        ("cosmic", {"files/tiling", "files/hint"}),
        ("shell", {"apt/fzf", "apt/zoxide", "apt/starship", "files/shell"}),
        ("code", {"vendor/code"}),
        ("brave", {"vendor/brave-browser"}),
        ("codex", {"tools/codex"}),
        ("claude", {"tools/claude"}),
        ("agy", {"tools/agy"}),
        ("obsidian", {"apt/flatpak", "flatpak/md.obsidian.Obsidian"}),
        ("onlyoffice", {"apt/flatpak", "flatpak/org.onlyoffice.desktopeditors"}),
        ("signal", {"apt/flatpak", "flatpak/org.signal.Signal"}),
    ],
)
def test_independent_additions(profile, extra):
    base = {item.label for item in load([])}
    assert {item.label for item in load([profile])} == base | extra


def test_legacy_groups_expand_once():
    groups = ["base", "agents", "agy", "apps", "agents", "obsidian"]
    individual = ["codex", "claude", "agy", "obsidian", "onlyoffice", "signal"]
    assert expand(groups) == individual
    assert load(groups) == load(individual)
    assert load(["apps"]) == load(individual[3:])
    assert load(["agents"]) == load(individual[:3])


def test_duplicate_declarations_across_profiles(tmp_path):
    for profile in ("base", "extra"):
        (tmp_path / f"{profile}.toml").write_text('apt = ["git"]')
    with pytest.raises(Error, match="Duplicate declaration"):
        load(["extra"], tmp_path)


def test_public_scope():
    paths = {files.source(name) for name in files.FILES}
    assert paths == {p for p in (ROOT / "assets").rglob("*") if p.is_file()}
    assert all(p.is_file() and not p.is_symlink() for p in paths)
    assert all(p.read_text().strip() == "true" for p in paths if p.name != "dot_bash_aliases")


def test_symlink_and_content_conflicts(tmp_path):
    h = tmp_path / "home"
    h.mkdir()
    other = tmp_path / "other"
    other.mkdir()
    (h / ".config").symlink_to(other)
    assert files.status(h, "hint") == "conflict"
    with pytest.raises(Error):
        files.publish(h, files.FILES["hint"], b"true", 0o644)
    assert list(other.iterdir()) == []
    (h / ".bash_aliases").write_text("keep")
    with pytest.raises(Error):
        files.publish(h, ".bash_aliases", b"replacement", 0o644)
    assert (h / ".bash_aliases").read_text() == "keep"


def test_atomic_create_and_drift(tmp_path):
    target = tmp_path / ".bash_aliases"
    for _ in range(2):
        files.publish(tmp_path, ".bash_aliases", files.source("shell").read_bytes(), 0o644)
    assert files.status(tmp_path, "shell") == "ok"
    target.write_text("private")
    assert files.status(tmp_path, "shell") == "conflict"


def test_no_system_actions_on_conflict(monkeypatch, tmp_path):
    monkeypatch.setattr(system, "run", lambda *a, **kw: pytest.fail("unexpected mutation"))
    for extra in [{Item("files", "shell"): "conflict"}, {Item("vendor", "code"): "missing"}]:
        with pytest.raises(Error):
            cli.apply({Item("apt", "git"): "missing", **extra}, tmp_path, False)


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(system, "target", lambda: True)
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    monkeypatch.setattr(cli, "load", lambda args: [Item("apt", "git")])
    monkeypatch.setattr(system, "installed", lambda: {})
    monkeypatch.setattr(system, "run", lambda *a, **kw: pytest.fail("real action"))
    return tmp_path


def test_retry_drift_and_verification(isolated, monkeypatch):
    calls = []
    packages = {}

    def install(names, vendors, *, interactive):
        assert not interactive
        calls.append(names)
        if len(calls) == 1:
            raise subprocess.CalledProcessError(1, "apt")
        if len(calls) > 2:
            packages.update(dict.fromkeys(names, "1.0"))

    monkeypatch.setattr(apt, "install", install)
    monkeypatch.setattr(system, "installed", lambda: packages)
    assert cli.main(["install"]) == 2
    assert cli.main(["install"]) == 1
    assert cli.main(["install"]) == 0
    assert cli.main(["install"]) == 0
    assert cli.main(["verify"]) == 0
    packages.clear()
    assert cli.main(["verify"]) == 1
    assert cli.main(["install"]) == 0
    assert calls == [["git"]] * 4


def test_wrong_host_and_root(isolated, monkeypatch):
    monkeypatch.setattr(system, "target", lambda: False)
    assert cli.main(["plan"]) == 0
    assert cli.main(["install"]) == 2
    assert cli.main(["verify"]) == 1
    monkeypatch.setattr(system, "target", lambda: True)
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    assert cli.main(["install"]) == 2


def test_cli_preview_does_not_bootstrap(tmp_path):
    for args in [["cosmikase", "plan", "--json"], ["install.sh", "--dry-run"]]:
        result = subprocess.run(
            [str(ROOT / args[0]), *args[1:]],
            cwd=tmp_path,
            env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"},
            capture_output=True,
            text=True,
            check=True,
        )
        if args[0] == "cosmikase":
            assert "files/shell" not in json.loads(result.stdout)["resources"]
    assert list(tmp_path.iterdir()) == []


def test_apt_scope(monkeypatch):
    calls = []

    def run(*cmd, **kwargs):
        calls.append(cmd)
        if "--simulate" in cmd:
            raise subprocess.CalledProcessError(100, cmd)

    monkeypatch.setattr(system, "run", run)
    with pytest.raises(subprocess.CalledProcessError):
        apt.install(["git"], [])
    assert calls[-1] == (apt.SUDO, "-k")
    assert "--no-remove" in calls[-2]
    assert not any("-y" in call for call in calls)


def test_download_digest(monkeypatch):
    import io

    class Fake(io.BytesIO):
        def geturl(self):
            return "https://example.org/"

    monkeypatch.setattr(system.urllib.request, "urlopen", lambda *a, **kw: Fake(b"wrong"))
    with pytest.raises(Error, match="Checksum"):
        system.download("https://example.org/", "a" * 64)


def test_no_execution_from_home(tmp_path):
    exe = tmp_path / ".local/bin/uv"
    exe.parent.mkdir(parents=True)
    exe.write_text("#!/bin/sh\nexit 0\n")
    exe.chmod(0o755)
    assert tools.status(tmp_path, "uv") == "conflict"


def test_flatpak_package_observed(monkeypatch, tmp_path):
    monkeypatch.setattr(flatpak, "observe", lambda names: {"org.foo.Bar": "ok"})
    monkeypatch.setattr(system, "installed", lambda: {})
    item = Item("flatpak", "org.foo.Bar")
    assert cli.observe([item], tmp_path) == {item: "managed"}


def test_apt_exact_status(monkeypatch):
    monkeypatch.setattr(
        system,
        "run",
        lambda *cmd, **kwargs: (
            "installed\tgit\t1\tamd64\nconfig-files\told\t1\tall\ninstalled\tfoo\t1\ti386\n"
        ),
    )
    assert system.installed() == {"git": "1"}
