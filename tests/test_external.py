"""Synthetic ownership tests. No tool execution, package changes or real user state."""

import hashlib
import json
import os
from pathlib import Path

import pytest

from cosmikase import apt, cli, external, sources, system, tools
from cosmikase.model import Error, Item

ELF = b"\x7fELF\x02\x01" + bytes(12) + b"\x3e\x00" + b"synthetic"
CLAUDE = Item("tools", "claude")


def write(path: Path, data: bytes) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(0o755)
    return hashlib.sha256(data).hexdigest()


def snapshot(root):
    return {
        p.relative_to(root): (
            p.lstat().st_mtime_ns,
            p.lstat().st_mode,
            p.readlink() if p.is_symlink() else p.read_bytes() if p.is_file() else None,
        )
        for p in root.rglob("*")
    }


@pytest.fixture
def home(tmp_path, monkeypatch):
    def reject(*args, **kwargs):
        pytest.fail("unexpected provider action")

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("NVM_DIR", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path / ".local/bin"))
    monkeypatch.setattr(system, "target", lambda: True)
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    monkeypatch.setattr(system, "installed", lambda: {})
    monkeypatch.setattr(cli, "load", lambda _: [CLAUDE])
    for module, attr in [
        (apt, "install"),
        (tools, "install"),
        (system, "download"),
        (system, "run"),
    ]:
        monkeypatch.setattr(module, attr, reject)
    return tmp_path


def test_clean_host_installs_only_once(home, monkeypatch, capsys):
    calls = []
    entry = ".local/bin/claude"
    archive = tools.Archive(
        "unused", "unused", (("claude", entry, hashlib.sha256(ELF).hexdigest()),)
    )
    monkeypatch.setitem(tools.ARCHIVES, "claude", archive)

    def install(root, name):
        calls.append(name)
        write(root / entry, ELF)

    monkeypatch.setattr(tools, "install", install)
    assert cli.main(["plan", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["resources"] == {CLAUDE.label: "missing"}
    assert list(home.iterdir()) == []
    assert cli.main(["install"]) == 0
    before = snapshot(home)
    assert cli.main(["install"]) == 0
    capsys.readouterr()
    assert cli.main(["verify", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["resources"] == {CLAUDE.label: "managed"}
    assert snapshot(home) == before
    assert calls == ["claude"]


def test_cli_reports_every_state_and_refuses_changes(home, monkeypatch, capsys):
    cli_path = home / ".local/bin/claude"
    digest = write(cli_path, ELF)
    pins = home / "private.toml"
    pins.write_text(f'[claude]\nversion="2.1.400"\nbinary="{cli_path}"\nsha256="{digest}"\n')
    flags = ["--external-tools", str(pins)]
    (home / ".local/bin/codex").symlink_to(home / "broken")
    selected = [Item("apt", "git"), CLAUDE, Item("tools", "codex"), Item("tools", "uv")]
    monkeypatch.setattr(cli, "load", lambda _: selected)
    monkeypatch.setattr(system, "installed", lambda: {"git": "1"})
    before = snapshot(home)
    assert cli.main(["plan", *flags, "--json"]) == 1
    expected = {
        "apt/git": "managed",
        "tools/claude": "external",
        "tools/codex": "conflict",
        "tools/uv": "missing",
    }
    assert json.loads(capsys.readouterr().out)["resources"] == expected
    assert cli.main(["plan", *flags]) == 1
    output = capsys.readouterr().out
    for name, state in expected.items():
        assert f"{state:9} {name}" in output
    assert "2/4 resources ready" in output
    assert str(home) not in output and digest not in output
    assert cli.main(["verify", *flags]) == 1
    assert cli.main(["install", *flags]) == 2
    assert snapshot(home) == before


def test_explicit_symlink_revalidates_target_and_bytes(home):
    binary = home / "provider/claude-2.1.400"
    entry = home / ".local/bin/claude"
    entry.parent.mkdir(parents=True)
    entry.symlink_to(binary)
    digest = write(binary, ELF)
    pins = home / "private.toml"
    pins.write_text(f'[claude]\nversion="2.1.400"\nbinary="{binary}"\nsha256="{digest}"\n')
    flags = ["--external-tools", str(pins)]
    before = snapshot(home)
    assert cli.main(["plan"]) == 1
    assert cli.main(["verify", *flags]) == 0
    for _ in range(2):
        assert cli.main(["install", *flags]) == 0
    assert snapshot(home) == before
    binary.write_bytes(ELF + b"changed")
    assert cli.main(["verify", *flags]) == 1
    binary.write_bytes(ELF)
    copy = home / "same-contents"
    write(copy, ELF)
    entry.unlink()
    entry.symlink_to(copy)
    assert cli.main(["verify", *flags]) == 1
    copy.unlink()
    assert cli.main(["install", *flags]) == 2
    assert entry.is_symlink()


def test_unrecognized_path_wrapper_requires_separate_review(home, monkeypatch):
    command = home / "private/bin/claude"
    binary = home / "provider/claude"
    wrapper = write(command, b'#!/bin/sh\nexec "$HOME/provider/claude" "$@"\n')
    digest = write(binary, ELF)
    monkeypatch.setenv("PATH", str(command.parent))
    assert cli.main(["plan"]) == 1
    assert cli.main(["install"]) == 2
    pins = home / "private.toml"
    flags = ["--external-tools", str(pins)]
    pins.write_text(f'[claude]\nversion="2.1.400"\nbinary="{binary}"\nsha256="{digest}"\n')
    assert cli.main(["plan", *flags]) == 1
    with pins.open("a") as stream:
        stream.write(f'wrapper="{command}"\nwrapper_sha256="{wrapper}"\n')
    before = snapshot(home)
    assert cli.main(["install", *flags]) == 0
    assert snapshot(home) == before
    binary.write_bytes(ELF + b"changed")
    assert cli.main(["verify", *flags]) == 1
    binary.write_bytes(ELF)
    command.write_text("#!/bin/sh\nexit 0\n")
    assert cli.main(["verify", *flags]) == 1


@pytest.mark.parametrize(
    ("version", "payload"),
    [
        ("2.1.352", ELF),
        ("3.0.0", ELF),
        ("2.1.400", b"#!/bin/sh\nexit 0\n"),
        ("2.1.400", ELF[:18] + b"\xb7\x00"),
    ],
)
def test_incompatible_version_or_binary_is_not_approved(home, version, payload):
    binary = home / ".local/bin/claude"
    digest = write(binary, payload)
    approval = external.Approval(version, digest, binary=str(binary))
    assert cli.observe([CLAUDE], home, {"claude": approval}) == {CLAUDE: "conflict"}


@pytest.mark.parametrize(
    "invalid",
    [
        "",
        "[unknown]",
        "[claude",
        "claude=1",
        "[claude]\nversion = '2.1.400'",
        "[claude]\nversion='older'\nbinary='/bin/test'\nsha256='" + "a" * 64 + "'",
        "[claude]\nversion='2.1.400'\nbinary='../test'\nsha256='" + "a" * 64 + "'",
        "[claude]\nversion='2.1.400'\nbinary='/bin/test'\nsha256='bad'",
        "[claude]\nversion='2.1.400'\nbinary='/bin/test'\nsha256='"
        + "a" * 64
        + "'\nwrapper='/bin/private'",
    ],
)
def test_bad_approvals_fail_closed(home, invalid):
    path = home / "private.toml"
    path.write_text(invalid)
    assert cli.main(["install", "--external-tools", str(path)]) == 2
    link = home / "link.toml"
    link.symlink_to(path)
    with pytest.raises(Error):
        external.load(link)


def test_nvm_review_does_not_add_a_hook_or_change_default(home, monkeypatch):
    root = home / ".nvm/versions/node/v24.25.0"
    nvm = write(home / ".nvm/nvm.sh", b"synthetic nvm")
    alias = home / ".nvm/alias/default"
    write(alias, b"v24.25.0\n")
    node = write(root / "bin/node", ELF)
    npm = write(root / "lib/node_modules/npm/bin/npm-cli.js", b"synthetic npm")
    (root / "bin/npm").symlink_to("../lib/node_modules/npm/bin/npm-cli.js")
    monkeypatch.setattr(cli, "load", lambda _: [Item("tools", "node")])
    pins = home / "private.toml"
    pins.write_text(
        f'[node]\nversion="24.25.0"\nsha256="{node}"\nnvm_sha256="{nvm}"\nnpm_sha256="{npm}"\n'
    )
    flags = ["--external-tools", str(pins)]
    before = snapshot(home)
    assert cli.main(["verify"]) == 1
    assert cli.main(["verify", *flags]) == 0
    for _ in range(2):
        assert cli.main(["install", *flags]) == 0
    assert snapshot(home) == before
    with monkeypatch.context() as scoped:
        scoped.setenv("NVM_DIR", str(home / "other"))
        assert cli.main(["verify", *flags]) == 1
    with monkeypatch.context() as scoped:
        write(home / "other/node", ELF)
        scoped.setenv("PATH", str(home / "other"))
        assert cli.main(["verify", *flags]) == 1
    alias.write_text("lts/*\n")
    assert cli.main(["verify", *flags]) == 1
    alias.write_text("v24.25.0\n")
    (root / "bin/npm").unlink()
    assert cli.main(["verify", *flags]) == 1


@pytest.fixture
def channels(home, monkeypatch):
    keydir = home / "etc/apt/keyrings"
    sourcesdir = home / "etc/apt/sources.list.d"
    sourcesdir.mkdir(parents=True)
    monkeypatch.setattr(sources, "KEYRINGS", (keydir,))
    monkeypatch.setattr(apt.Channel, "key", lambda self, name: keydir / f"managed-{name}.gpg")
    monkeypatch.setattr(
        apt.Channel, "source", lambda self, name: sourcesdir / f"managed-{name}.sources"
    )
    records = []
    calls = []
    for name in ("brave-browser", "tailscale"):
        original = apt.CHANNELS[name]
        key = keydir / f"{name}.gpg"
        digest = write(key, b"synthetic-" + name.encode())
        channel = apt.Channel(original.url, original.suite, original.key_url, digest)
        monkeypatch.setitem(apt.CHANNELS, name, channel)
        if name == "brave-browser":
            (sourcesdir / "brave.sources").write_text(
                f"Types: deb\nURIs: {channel.url}\nSuites: stable\nComponents: main\n"
                f"Architectures: amd64 arm64\nSigned-By: {key}\n"
            )
        else:
            (sourcesdir / "tailscale.list").write_text(
                f"# synthetic\ndeb [signed-by={key}] {channel.url} {channel.suite} main\n"
            )
        records.append(Item("vendor", name))

    def run(*args, **kwargs):
        name = args[-1]
        channel = apt.CHANNELS[name]
        assert args == (
            "/usr/bin/apt-cache",
            "-o",
            "Dir::Cache::pkgcache=",
            "-o",
            "Dir::Cache::srcpkgcache=",
            "madison",
            name,
        )
        calls.append(name)
        return f"  {name} | 1.2.3 | {channel.url}/ {channel.suite}/main amd64 Packages\n"

    monkeypatch.setattr(system, "run", run)
    monkeypatch.setattr(system, "installed", lambda: {i.name: "1.2.3" for i in records})
    monkeypatch.setattr(cli, "load", lambda _: records)
    return keydir, sourcesdir, records, calls


def test_external_channels_only_read_local_indexes(home, channels):
    keydir, _, records, calls = channels
    before = snapshot(home)
    assert cli.observe(records, home) == dict.fromkeys(records, "external")
    for _ in range(2):
        assert cli.main(["install"]) == 0
    assert calls == ["brave-browser", "tailscale"] * 3
    assert snapshot(home) == before
    (keydir / "brave-browser.gpg").write_text("wrong key")
    before = snapshot(home)
    assert cli.main(["install", "--allow-vendor-repos"]) == 2
    assert snapshot(home) == before


@pytest.mark.parametrize(
    "extra",
    [
        "Trusted: yes",
        "Allow-Insecure: yes",
        "Signed-By: /other/key.asc",
        "Architectures: arm64",
        "URIs: https://other.invalid",
        "Types: deb-src",
        "Suites: wrong",
        "Enabled: maybe",
    ],
)
def test_external_source_options_fail_closed(home, channels, extra):
    _, directory, _, _ = channels
    with (directory / "brave.sources").open("a") as stream:
        stream.write(extra + "\n")
    assert cli.main(["plan"]) == 1


@pytest.mark.parametrize("change", ["duplicate", "trusted", "http", "symlink", "keylink", "mixed"])
def test_external_channel_ambiguity_preserves_user_files(home, channels, change):
    keydir, directory, _, _ = channels
    entry = directory / "tailscale.list"
    if change == "duplicate":
        (directory / "duplicate.list").write_bytes(entry.read_bytes())
    elif change == "trusted":
        entry.write_text(entry.read_text().replace("signed-by=", "trusted=yes signed-by="))
    elif change == "http":
        entry.write_text(entry.read_text().replace("https:", "http:"))
    elif change in ("symlink", "keylink"):
        original = entry if change == "symlink" else keydir / "tailscale.gpg"
        original.symlink_to(original.rename(home / "preserved"))
    else:
        (keydir / "managed-tailscale.gpg").write_bytes((keydir / "tailscale.gpg").read_bytes())
    before = snapshot(home)
    assert cli.main(["install", "--allow-vendor-repos"]) == 2
    assert snapshot(home) == before


@pytest.mark.parametrize(
    "output",
    [
        "",
        "tailscale | 1.2.3 | https://other.invalid resolute/main amd64 Packages",
        "tailscale | 1.2.4 | https://pkgs.tailscale.com/stable/ubuntu resolute/main amd64 Packages",
    ],
)
def test_no_unambiguous_local_provenance(home, channels, monkeypatch, output):
    monkeypatch.setattr(system, "run", lambda *args, **kwargs: output)
    item = Item("vendor", "tailscale")
    assert cli.observe([item], home) == {item: "conflict"}
    monkeypatch.setattr(system, "installed", lambda: {})
    assert cli.observe([item], home) == {item: "conflict"}


def test_unselected_nvm_runtime_is_preserved(home, monkeypatch):
    monkeypatch.setattr(cli, "load", lambda _: [Item("tools", "node")])
    write(home / ".nvm/versions/node/v22.0.0/bin/node", ELF)
    before = snapshot(home)
    assert cli.main(["plan"]) == 1
    assert cli.main(["install"]) == 2
    assert snapshot(home) == before


def test_invalid_provider_status_fails_without_changes(home, monkeypatch):
    monkeypatch.setattr(tools, "status", lambda *_: "unknown")
    assert cli.main(["plan"]) == 2
    assert cli.main(["install"]) == 2
    assert list(home.iterdir()) == []


@pytest.mark.parametrize("metadata", ["directory", "gitfile", "broken-link"])
def test_git_nvm_requires_approval_even_for_matching_runtime(home, monkeypatch, metadata):
    root = home / tools.NODE_DIR
    nvm = write(home / ".nvm/nvm.sh", b"synthetic nvm")
    write(home / ".nvm/alias/default", f"{tools.NODE}\n".encode())
    node = write(root / "bin/node", ELF)
    npm = write(root / "lib/node_modules/npm/bin/npm-cli.js", b"synthetic npm")
    (root / "bin/npm").symlink_to("../lib/node_modules/npm/bin/npm-cli.js")

    # Substitute synthetic bytes only for the three pinned upstream artifacts.
    digests = {
        ".nvm/nvm.sh": nvm,
        tools.NODE_DIR + "/bin/node": node,
        tools.NODE_DIR + "/lib/node_modules/npm/bin/npm-cli.js": npm,
    }
    inspect = tools.files.inspect
    monkeypatch.setattr(
        tools.files,
        "inspect",
        lambda base, relative, expected, executable=False: inspect(
            base, relative, digests.get(relative, expected), executable
        ),
    )
    assert tools.node_status(home) == "missing"  # interrupted managed setup, only hook absent
    git = home / ".nvm/.git"
    if metadata == "directory":
        git.mkdir()
    elif metadata == "gitfile":
        git.write_text("gitdir: ../elsewhere\n")
    else:
        git.symlink_to(home / "absent")
    monkeypatch.setattr(cli, "load", lambda _: [Item("tools", "node")])
    pins = home / "private.toml"
    pins.write_text(
        f'[node]\nversion="{tools.NODE[1:]}"\nsha256="{node}"\nnvm_sha256="{nvm}"\nnpm_sha256="{npm}"\n'
    )
    before = snapshot(home)
    assert cli.main(["plan"]) == 1
    assert cli.main(["install"]) == 2
    assert cli.main(["install", "--external-tools", str(pins)]) == 0
    assert not (home / tools.NVM_PROFILE).exists()
    assert snapshot(home) == before


def test_symlink_loop_in_approved_binary_is_a_conflict(home):
    wrapper = home / ".local/bin/claude"
    digest = write(wrapper, b"synthetic wrapper")
    binary = home / "loop"
    binary.symlink_to(binary)
    pin = external.Approval("2.1.400", "0" * 64, str(binary), str(wrapper), digest)
    assert external.status(home, "claude", pin) == "conflict"


def test_symlink_loop_in_approved_node_is_a_conflict(home):
    write(home / ".local/bin/node", ELF)
    node = home / tools.NODE_DIR / "bin/node"
    node.parent.mkdir(parents=True)
    node.symlink_to(node)
    pin = external.Approval(tools.NODE[1:], "0" * 64)
    assert external.status(home, "node", pin) == "conflict"


def test_symlink_loop_in_signing_key_is_a_conflict(home, channels):
    keydir, _, _, _ = channels
    key = keydir / "brave-browser.gpg"
    key.unlink()
    key.symlink_to(key)
    assert cli.main(["plan"]) == 1


def test_uv_approval_requires_a_matching_native_pair(home, monkeypatch):
    uv = home / "provider/bin/uv"
    uvx = home / "provider/bin/uvx"
    private = home / "private.toml"
    uv_digest = write(uv, ELF + b"uv")
    uvx_digest = write(uvx, ELF + b"uvx")
    private.write_text(
        f'[uv]\nversion="0.11.15"\nbinary="{uv}"\nsha256="{uv_digest}"\n'
        f'uvx_binary="{uvx}"\nuvx_sha256="{uvx_digest}"\n'
    )
    selection = [Item("tools", "uv")]
    monkeypatch.setenv("PATH", str(uv.parent))
    before = snapshot(home)
    assert cli.observe(selection, home)[selection[0]] == "conflict"
    approvals = external.load(private)
    assert cli.observe(selection, home, approvals)[selection[0]] == "external"
    assert snapshot(home) == before
    other = home / ".local/bin/uvx"
    write(other, ELF + b"uvx")
    assert cli.observe(selection, home, approvals)[selection[0]] == "conflict"
    other.unlink()
    uvx.write_bytes(ELF + b"changed")
    assert cli.observe(selection, home, approvals)[selection[0]] == "conflict"
    uvx.unlink()
    assert cli.observe(selection, home, approvals)[selection[0]] == "conflict"
    private.write_text(f'[uv]\nversion="0.11.15"\nbinary="{uv}"\nsha256="{uv_digest}"\n')
    with pytest.raises(Error):
        external.load(private)


def test_resume_does_not_adopt_disappearing_external_tool(home, monkeypatch):
    from cosmikase import preflight, selection, setup

    monkeypatch.setattr(setup, "load", lambda _: [CLAUDE])
    monkeypatch.setattr(preflight, "check", lambda *a, **kw: [])
    program = home / "provider/claude"
    digest = write(program, ELF)
    local = home / ".local/bin/claude"
    local.parent.mkdir(parents=True)
    local.symlink_to(program)
    pins = home / "reviewed.toml"
    text = f'[claude]\nversion="2.1.400"\nbinary="{program}"\nsha256="{digest}"\n'
    pins.write_text(text)
    flags = ["--external-tools", str(pins)]
    assert cli.main(["setup", "--yes", "-p", "claude", *flags]) == 0
    assert cli.main(["verify", *flags]) == 0
    local.unlink()
    program.unlink()
    pins.write_text(text.replace("claude", "codex").replace("2.1.400", "0.180.1"))
    before = snapshot(home)
    assert cli.main(["setup", "--resume", "--yes", *flags]) == 2
    assert cli.main(["verify", *flags]) == 2
    assert snapshot(home) == before
    saved = selection.read(home)
    assert saved and saved.external == ["claude"]
