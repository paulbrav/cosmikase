"""All launch inputs are synthetic. No desktop, account or provider process required."""

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

from cosmikase import agent_profile as agents
from cosmikase import cli, external, system, tools

ELF = b"\x7fELF\x02\x01" + bytes(12) + b"\x3e\x00"
OUTPUT = {"codex": b"codex-cli 0.179.0\n", "claude": b"2.1.353 (Claude Code)\n", "agy": b"1.6.1\n"}


def executable(path, content=ELF):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(content)
    path.chmod(0o755)
    return path


@pytest.fixture
def login(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path / ".local/bin"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / ".local/share"))
    monkeypatch.setenv("XDG_DATA_DIRS", str(tmp_path / "usr/share"))
    monkeypatch.setattr(system, "target", lambda: True)
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("unexpected launch"))
    return tmp_path


def test_missing_after_login(login, capsys):
    assert cli.main(["agent-check", "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert set(report["installation"]) == set(OUTPUT)
    assert {v["health"] for v in report["installation"].values()} == {"missing-from-path"}
    assert not list(login.iterdir())


def test_wrappers_duplicates_and_broken_links(login, monkeypatch):
    private = b"#!/bin/sh\necho marker\n"
    wrapper = executable(login / ".local/bin/agy", private)
    assert agents.check_cli(login, "agy", None).health == "unapproved-wrapper"
    other = executable(login / "bin/agy")
    monkeypatch.setenv("PATH", os.pathsep.join(map(str, [wrapper.parent, other.parent])))
    assert agents.check_cli(login, "agy", None).health == "duplicate"
    assert wrapper.read_bytes() == private
    (other.parent / "claude").symlink_to("no-such-target")
    assert agents.check_cli(login, "claude", None).health == "invalid-entry"


def test_managed_checks_are_separate_from_sign_in(login, monkeypatch, capsys):
    for name in OUTPUT:
        executable(login / ".local/bin" / name)
    monkeypatch.setattr(tools, "status", lambda *a: "ok")
    monkeypatch.setenv("SECRET_MARKER", "private")
    launches = []

    def version(args, **kwargs):
        binary, flag = args
        assert flag == "--version" and kwargs["timeout"] > 0
        if binary.name == "codex":
            assert binary == login / tools.CODEX_ROOT / "bin/codex"
        assert kwargs["env"]["HOME"] != str(login)
        assert kwargs["env"]["HOME"] == kwargs["cwd"]
        assert "SECRET_MARKER" not in kwargs["env"]
        assert kwargs["stdin"] == subprocess.DEVNULL
        launches.append(binary.name)
        return subprocess.CompletedProcess(args, 0, OUTPUT[binary.name], b"private")

    monkeypatch.setattr(subprocess, "run", version)
    assert cli.main(["agent-check", "--json"]) == 0
    assert sorted(launches) == sorted(OUTPUT)
    output = capsys.readouterr().out
    assert "private" not in output and str(login) not in output
    report = json.loads(output)
    assert report["installation"]["codex"]["provider"] == "managed-wrapper"
    assert report["sign_in"] == dict.fromkeys(OUTPUT, "manual-unchecked")
    assert cli.main(["agent-check", "--desktop", "antigravity"]) == 1
    assert "missing-entry" in capsys.readouterr().out


def test_revalidate_an_approved_wrapper_and_its_binary(login, monkeypatch):
    wrapper = executable(login / ".local/bin/agy", b"#!/bin/sh\nexit 7\n")
    native = executable(login / "vendor/agy")
    pin = external.Approval(
        version="1.6.2",
        binary=str(native),
        sha256=hashlib.sha256(native.read_bytes()).hexdigest(),
        wrapper=str(wrapper),
        wrapper_sha256=hashlib.sha256(wrapper.read_bytes()).hexdigest(),
    )
    launches = []

    def version(binary, name):
        launches.append(binary)
        return "1.6.2"

    monkeypatch.setattr(agents, "_version", version)
    assert agents.check_cli(login, "agy", pin) == agents.Check("ready", "external-wrapper", "1.6.2")
    wrapper.write_bytes(b"changed")
    assert agents.check_cli(login, "agy", pin).health == "conflict"
    assert launches == [native]


def test_version_drift_and_failure(login, monkeypatch, capsys):
    executable(login / ".local/bin/agy")
    monkeypatch.setattr(tools, "status", lambda *a: "ok")
    reply = subprocess.CompletedProcess(["agy"], 0, b"1.6.2", b"")
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: reply)
    assert agents.check_cli(login, "agy", None).health == "version-changed"
    reply.stdout = b"1.6.1\nprivate"
    assert cli.main(["agent-check"]) == 1
    output = capsys.readouterr().out
    assert "launch-failed" in output and "private" not in output

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("private", 15)

    monkeypatch.setattr(subprocess, "run", timeout)
    assert agents.check_cli(login, "agy", None).health == "launch-failed"


def test_unsupported_and_root_never_launch(login, monkeypatch):
    executable(login / ".local/bin/agy")
    monkeypatch.setattr(tools, "status", lambda *a: "ok")
    monkeypatch.setattr(system, "target", lambda: False)
    assert cli.main(["agent-check"]) == 1
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    assert cli.main(["agent-check"]) == 2


def launcher(path: Path, binary: Path | str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"[Desktop Entry]\nType=Application\nName=Application\nExec={binary} %U\n")


def test_missing_changed_and_duplicate_update_channels(login, monkeypatch):
    executable(login / "usr/lib/chatgpt/ChatGPT")
    wrapper = executable(login / "usr/lib/chatgpt/codex-launcher", b"#!/bin/sh\nexit 1\n")
    command = login / "usr/bin/chatgpt"
    command.parent.mkdir()
    command.symlink_to(wrapper)
    monkeypatch.setenv("PATH", str(command.parent))
    monkeypatch.setattr(
        agents, "CHATGPT_LAUNCHER_SHA256", hashlib.sha256(wrapper.read_bytes()).hexdigest()
    )
    entry = login / "usr/share/applications/chatgpt.desktop"
    launcher(entry, "chatgpt")
    monkeypatch.setattr(system, "installed", lambda: {"chatgpt": "26.1215.41732"})
    assert agents.check_desktop(login, "chatgpt", login).health == "check-channel"
    key = login / agents.CHATGPT_KEY
    key.parent.mkdir(parents=True)
    key.write_bytes(b"synthetic")
    monkeypatch.setattr(agents, "CHATGPT_KEY_SHA256", hashlib.sha256(key.read_bytes()).hexdigest())
    channel = login / "etc/apt/sources.list.d/chatgpt.sources"
    channel.parent.mkdir(parents=True)
    channel.write_text(
        f"X-Repolib-Name: ChatGPT\nTypes: deb\nURIs: {agents.CHATGPT_REPO}\nSuites: stable\n"
        f"Components: main\nArchitectures: amd64\nSigned-By: /{agents.CHATGPT_KEY}\n"
    )
    assert agents.check_desktop(login, "chatgpt", login).health == "ready"
    executable(login / "bin/chatgpt")
    monkeypatch.setenv("PATH", os.pathsep.join([str(command.parent), str(login / "bin")]))
    assert agents.check_desktop(login, "chatgpt", login).health == "check-launcher"
    monkeypatch.setenv("PATH", str(command.parent))
    key.write_bytes(b"changed")
    assert agents.check_desktop(login, "chatgpt", login).health == "check-channel"
    key.write_bytes(b"synthetic")
    channel.with_name("another.sources").write_bytes(channel.read_bytes())
    assert agents.check_desktop(login, "chatgpt", login).health == "check-channel"
    launcher(login / ".local/share/applications/chatgpt.desktop", "chatgpt")
    assert agents.check_desktop(login, "chatgpt", login).health == "duplicate"


@pytest.mark.parametrize(
    "extra",
    ["Hidden=true", "NoDisplay=true", "DBusActivatable=true", "TryExec=other", "Exec=sh -c true"],
)
def test_bad_launcher(login, extra):
    binary = executable(login / agents.AG_APP / "antigravity-app")
    entry = login / ".local/share/applications/antigravity-app.desktop"
    launcher(entry, binary)
    entry.write_text(entry.read_text() + extra + "\n")
    assert not agents._valid_entry(entry, str(binary))


def test_reviewed_antigravity_app_and_changed_payload(login, monkeypatch):
    binary = executable(login / agents.AG_APP / "antigravity-app")
    entry = login / ".local/share/applications/antigravity-app.desktop"
    launcher(entry, binary)
    archive = binary.parent / "resources/app.asar"
    archive.parent.mkdir()
    archive.write_bytes(b"reviewed")
    monkeypatch.setattr(agents, "AG_BINARY_SHA256", hashlib.sha256(binary.read_bytes()).hexdigest())
    monkeypatch.setattr(agents, "AG_ASAR_SHA256", hashlib.sha256(archive.read_bytes()).hexdigest())
    assert agents.check_desktop(login, "antigravity") == agents.Check(
        "ready", "manual-archive", "2.42.0"
    )
    archive.write_bytes(b"updated")
    assert agents.check_desktop(login, "antigravity").health == "check-archive"
