"""Post-login checks with a synthetic PATH and no real account or process."""

import hashlib
import os
import subprocess
from pathlib import Path

import pytest

from cosmikase import agent_profile, external, health, system, tools
from cosmikase.model import Item

GIT = Item("apt", "git")
NODE = Item("tools", "node")
RUST = Item("tools", "rust")
UV = Item("tools", "uv")
AGY = Item("tools", "agy")


def executable(path: Path, content=b"test"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    path.chmod(0o755)
    return path


@pytest.fixture
def home(monkeypatch, tmp_path):
    (tmp_path / ".local/bin").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", f"{tmp_path}/.local/bin:/usr/bin:/bin")
    monkeypatch.setenv("SECRET_MARKER", "private")
    monkeypatch.setenv("NODE_OPTIONS", "private")
    monkeypatch.delenv("RUSTUP_TOOLCHAIN", raising=False)
    monkeypatch.delenv("RUSTUP_HOME", raising=False)
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    monkeypatch.setattr(system, "target", lambda: True)
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("unexpected launch"))
    return tmp_path


@pytest.mark.parametrize("fault", ["root", "target", "missing", "conflict"])
def test_blocked_probes_never_launch(home, monkeypatch, fault):
    monkeypatch.setattr(os, "geteuid", lambda: 0 if fault == "root" else 1000)
    monkeypatch.setattr(system, "target", lambda: fault != "target")
    state = fault if fault in ("missing", "conflict") else "managed"
    report = health.check(home, {GIT: state, NODE: state, Item("files", "shell"): state}, {})
    assert set(report) == {"git", "node", "npm"}
    assert "ready" not in report.values()


def test_missing_or_shadowed_git_is_not_executed(home, monkeypatch):
    monkeypatch.setenv("PATH", str(home / ".local/bin"))
    assert health.check(home, {GIT: "managed"}, {}) == {"git": health.LOGIN}
    executable(home / ".local/bin/git", b"#!/bin/sh\necho private")
    assert health.check(home, {GIT: "managed"}, {}) == {"git": health.SHADOWED}


def test_version_probe_uses_private_temporary_home(home, monkeypatch):
    launches = []

    def run(args, **kwargs):
        assert args == [Path("/usr/bin/git"), "--version"]
        env = kwargs["env"]
        assert kwargs["stdin"] == kwargs["stderr"] == subprocess.DEVNULL
        assert 0 < kwargs["timeout"] <= 15 and kwargs["check"]
        assert kwargs["cwd"] == env["HOME"] != str(home)
        assert env["PATH"] == "/usr/bin:/bin"
        assert "SECRET_MARKER" not in env and "NODE_OPTIONS" not in env
        launches.append(Path(kwargs["cwd"]))
        assert launches[0].is_dir()
        return subprocess.CompletedProcess(args, 0, b"git version 2.52.1\n")

    monkeypatch.setattr(subprocess, "run", run)
    assert health.check(home, {GIT: "managed"}, {}) == {"git": "ready"}
    assert len(launches) == 1 and not launches[0].exists()


@pytest.mark.parametrize("failure", ["timeout", "output", "exit", "unavailable"])
def test_probe_failure_never_leaks_output(home, monkeypatch, failure, capsys):
    def run(args, **kwargs):
        if failure == "timeout":
            raise subprocess.TimeoutExpired("private", 10)
        if failure == "exit":
            raise subprocess.CalledProcessError(1, "private")
        if failure == "unavailable":
            raise OSError("private")
        return subprocess.CompletedProcess(args, 0, b"git version 2.52.1\nprivate\n")

    monkeypatch.setattr(subprocess, "run", run)
    report = health.check(home, {GIT: "managed"}, {})
    assert report["git"] != "ready" and "private" not in str(report)
    assert capsys.readouterr() == ("", "")


def test_only_selected_agent_uses_existing_private_approval(home, monkeypatch):
    pin = external.Approval("1.6.2", "0" * 64)
    checked = []

    def agent(root, name, approval):
        assert root == home and approval == pin
        checked.append(name)
        return agent_profile.Check("ready")

    monkeypatch.setattr(agent_profile, "check_cli", agent)
    result = health.check(home, {AGY: "external"}, {"agy": pin, "claude": pin})
    assert result == {"agy": "ready"} and checked == ["agy"]


def test_rust_receipt_required_and_shadowed_command_not_run(home, monkeypatch):
    directory = home / ".rustup/toolchains/stable-x86_64-unknown-linux-gnu/bin"
    for name in ("rustc", "cargo"):
        executable(directory / name)
        (home / ".local/bin" / name).symlink_to(directory / name)
    monkeypatch.setattr(tools, "rust_bin", lambda _: directory)
    monkeypatch.setattr(tools, "rust_verified", lambda _: False)
    assert "ready" not in health.check(home, {RUST: "managed"}, {}).values()
    monkeypatch.setattr(tools, "rust_verified", lambda _: True)
    monkeypatch.setenv("RUSTUP_TOOLCHAIN", "nightly")
    assert "ready" not in health.check(home, {RUST: "managed"}, {}).values()
    monkeypatch.delenv("RUSTUP_TOOLCHAIN")
    wrapper = home / ".local/bin/cargo"
    wrapper.unlink()
    executable(wrapper, b"#!/bin/sh\necho private")

    def run(args, **kwargs):
        assert args == [directory / "rustc", "--version"]
        return subprocess.CompletedProcess(args, 0, b"rustc 1.95.0 (e08c 2026-01-01)")

    monkeypatch.setattr(subprocess, "run", run)
    assert health.check(home, {RUST: "managed"}, {}) == {
        "rustc": "ready",
        "cargo": health.SHADOWED,
    }


def test_revalidate_uv_pair_and_do_not_fallback_on_bad_pin(home, monkeypatch):
    digest = hashlib.sha256(b"test").hexdigest()
    members = tuple((name, f".local/bin/{name}", digest) for name in ("uv", "uvx"))
    monkeypatch.setitem(tools.ARCHIVES, "uv", tools.Archive("unused", "unused", members))
    for _, filename, _ in members:
        executable(home / filename)
    pin = external.Approval("0.11.15", "0" * 64)
    monkeypatch.setattr(external, "status", lambda *a: "conflict")
    report = health.check(home, {UV: "external"}, {"uv": pin})
    assert report == {"uv": health.CHANGED, "uvx": health.CHANGED}

    def run(args, **kwargs):
        return subprocess.CompletedProcess(args, 0, f"{args[0].name} 0.11.15 (x86_64)".encode())

    monkeypatch.setattr(subprocess, "run", run)
    assert health.check(home, {UV: "managed"}, {}) == {"uv": "ready", "uvx": "ready"}
    (home / ".local/bin/uvx").write_text("changed")
    assert "ready" not in health.check(home, {UV: "managed"}, {}).values()


def test_approved_uv_pair_checks_version_and_path(home, monkeypatch):
    synthetic = b"\x7fELF\x02\x01" + bytes(12) + b"\x3e\x00" + b"test"
    digest = hashlib.sha256(synthetic).hexdigest()
    uv, uvx = [executable(home / "vendor" / n, synthetic) for n in ("uv", "uvx")]
    for path in (uv, uvx):
        (home / ".local/bin" / path.name).symlink_to(path)
    pin = external.Approval(
        "0.11.16", digest, binary=str(uv), uvx_binary=str(uvx), uvx_sha256=digest
    )
    launched = []

    def run(args, **kwargs):
        launched.append(args[0])
        result = b"uv 0.11.16" if args[0] == uv else b"uvx 0.11.17"
        return subprocess.CompletedProcess(args, 0, result)

    monkeypatch.setattr(subprocess, "run", run)
    result = health.check(home, {UV: "external"}, {"uv": pin})
    assert launched == [uv, uvx]
    assert result["uv"] == "ready" and result["uvx"] != "ready"
    uvx.write_text("changed")
    assert "ready" not in health.check(home, {UV: "external"}, {"uv": pin}).values()
    assert launched == [uv, uvx]


@pytest.mark.parametrize("change", ["none", "dependency", "link", "path", "version"])
def test_npm_requires_expected_dependencies_and_an_approved_node(home, monkeypatch, change):
    root = home / tools.NODE_DIR
    node = executable(root / "bin/node")
    npm = root / "lib/node_modules/npm"
    script = executable(npm / "bin/npm-cli.js")
    dependency = executable(npm / "lib/cli.js")
    (home / ".local/bin/node").symlink_to(node)
    visible = home / ".local/bin/npm"
    visible.symlink_to(script)
    data = hashlib.sha256(b"test").digest()
    digest = hashlib.sha256(b"bin/npm-cli.js\0" + data + b"lib/cli.js\0" + data)
    monkeypatch.setattr(health, "NPM_TREE", digest.hexdigest())
    monkeypatch.setattr(tools, "status", lambda *a: "ok")
    if change == "dependency":
        dependency.write_text("changed")
    if change == "link":
        dependency.unlink()
        dependency.symlink_to(script)
    if change == "path":
        visible.unlink()
        executable(visible)
    calls = []

    def run(args, **kwargs):
        assert args[0] == node and args[-1] == "--version"
        assert kwargs["env"]["NPM_CONFIG_OFFLINE"] == "true"
        calls.append(args)
        if len(calls) == 1:
            actual = "v0.0.0" if change == "version" else tools.NODE
            return subprocess.CompletedProcess(args, 0, actual.encode())
        assert args[-2] == script and "--permission" in args
        assert f"--allow-fs-read={npm}" in args
        return subprocess.CompletedProcess(args, 0, b"11.21.3\n")

    monkeypatch.setattr(subprocess, "run", run)
    result = health.check(home, {NODE: "managed"}, {})
    assert (result["node"] == "ready") == (change != "version")
    assert (result["npm"] == "ready") == (change == "none")
    assert len(calls) == (2 if change == "none" else 1)
