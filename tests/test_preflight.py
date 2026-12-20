"""Setup may inspect an ordinary home without writing or contacting a provider."""

import os
import subprocess
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

from cosmikase import preflight
from cosmikase.model import Item

GIT = Item("apt", "git")
CODE = Item("vendor", "code")
NODE = Item("tools", "node")
CLAUDE = Item("tools", "claude")
SIGNAL = Item("flatpak", "org.signal.Signal")


@pytest.fixture(autouse=True)
def local(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Unexpected system or network activity")

    monkeypatch.setattr(preflight.system, "target", lambda: True)
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    monkeypatch.setattr(preflight.socket, "create_connection", unexpected)
    monkeypatch.setattr(preflight.subprocess, "run", unexpected)
    monkeypatch.setattr(preflight, "getproxies", lambda: {})
    monkeypatch.setattr(preflight.shutil, "disk_usage", lambda path: SimpleNamespace(free=2**34))
    monkeypatch.setattr(preflight.sources, "matching", lambda *args: iter(()))


def test_unsupported_user_and_missing_home_are_actionable(tmp_path, monkeypatch):
    monkeypatch.setattr(preflight.system, "target", lambda: False)
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    issues = preflight.check(tmp_path / "missing", {GIT: "missing"}, online=True)
    assert "Pop!_OS 26.04" in issues[0]
    assert "without sudo" in issues[1]
    assert "home directory" in issues[2]


def test_offline_summary_and_check_are_read_only(tmp_path):
    states = {CLAUDE: "missing", NODE: "missing", Item("tools", "rust"): "missing"}
    assert preflight.check(tmp_path, states) == []
    lines = preflight.summary(tmp_path, states)
    assert "16,384 MiB free" in lines[0]
    assert "after approval" in lines[-1]
    assert list(tmp_path.iterdir()) == []


def test_unselected_conflicts_and_managed_packages_need_no_probes(tmp_path):
    (tmp_path / ".nvm").symlink_to(tmp_path / "previous")
    states = {GIT: "managed", CODE: "external", Item("files", "shell"): "missing"}
    assert preflight.check(tmp_path, states, online=True) == []
    assert not any("Network" in line for line in preflight.summary(tmp_path, states))
    states[NODE] = "missing"
    assert any(".nvm/" in issue for issue in preflight.check(tmp_path, states, online=True))
    assert not (tmp_path / "previous").exists()


def test_existing_state_directory_and_unwritable_ancestor(tmp_path, monkeypatch):
    state_dir = tmp_path / ".local/state/cosmikase"
    state_dir.mkdir(parents=True)
    assert preflight.check(tmp_path, {}) == []
    monkeypatch.setattr(os, "access", lambda path, mode: path != state_dir)
    assert ".local/state/cosmikase" in preflight.check(tmp_path, {})[0]


def test_low_home_and_system_space_block_before_network(tmp_path, monkeypatch):
    monkeypatch.setattr(preflight, "_packages", lambda: [])
    monkeypatch.setattr(
        preflight.shutil,
        "disk_usage",
        lambda path: SimpleNamespace(free=1 if path in {tmp_path, "/var"} else 2**34),
    )
    issues = preflight.check(tmp_path, {GIT: "missing", NODE: "missing"}, online=True)
    assert "home" in issues[0]
    assert "system" in issues[1]


def test_unavailable_space_is_actionable(tmp_path, monkeypatch):
    def unavailable(path):
        raise OSError("private detail")

    monkeypatch.setattr(preflight.shutil, "disk_usage", unavailable)
    assert "mounted" in preflight.summary(tmp_path, {})[0]
    assert "mounted" in preflight.check(tmp_path, {})[0]


def test_lock_presence_alone_is_not_a_package_operation(tmp_path, monkeypatch):
    lock = tmp_path / "lock"
    lock.touch()
    st = lock.stat()
    key = f"{os.major(st.st_dev):02x}:{os.minor(st.st_dev):02x}:{st.st_ino}"
    monkeypatch.setattr(preflight, "LOCKS", (lock, tmp_path / "absent"))
    monkeypatch.setattr(Path, "read_text", lambda path: f"1: POSIX WRITE 7 {key}0 0 EOF")
    assert not preflight._busy()
    monkeypatch.setattr(Path, "read_text", lambda path: f"1: POSIX WRITE 7 {key} 0 EOF")
    monkeypatch.setattr(os, "access", lambda *args: True)
    assert "Wait" in preflight.check(tmp_path, {CODE: "missing"}, online=True)[0]


@pytest.mark.parametrize("output", [b"", b"pending configuration", None])
def test_package_audit_is_unprivileged_and_redacted(tmp_path, monkeypatch, output):
    def audit(args, **opts):
        assert args == ["/usr/bin/dpkg", "--audit"]
        assert opts["timeout"] == 30
        assert opts["check"] and opts["capture_output"]
        if output is None:
            raise subprocess.TimeoutExpired(args, 30)
        return subprocess.CompletedProcess(args, 0, output)

    monkeypatch.setattr(os, "access", lambda *args: True)
    monkeypatch.setattr(preflight, "_busy", lambda: False)
    monkeypatch.setattr(subprocess, "run", audit)
    issues = preflight.check(tmp_path, {GIT: "missing"})
    if output == b"":
        assert issues == []
    else:
        assert "dpkg --audit" in issues[0]
        assert "pending configuration" not in issues[0]


def test_only_missing_providers_and_active_public_mirror_are_checked(tmp_path, monkeypatch):
    calls = []

    def connection(address, *, timeout):
        assert timeout == 3
        calls.append(address)
        return nullcontext()

    monkeypatch.setattr(preflight.socket, "create_connection", connection)
    monkeypatch.setattr(preflight, "_packages", lambda: [])
    monkeypatch.setattr(
        preflight.sources,
        "matching",
        lambda *args: iter([{"uris": "https://apt.pop-os.org/ubuntu http://private.invalid/"}]),
    )
    states = {
        NODE: "missing",
        CODE: "missing",
        CLAUDE: "missing",
        Item("tools", "codex"): "missing",
        Item("tools", "rust"): "missing",
        Item("tools", "agy"): "external",
        SIGNAL: "managed",
    }
    assert preflight.check(tmp_path, states, online=True) == []
    assert sorted(calls) == [
        ("apt.pop-os.org", 443),
        ("codeload.github.com", 443),
        ("nodejs.org", 443),
        ("packages.microsoft.com", 443),
        ("registry.npmjs.org", 443),
        ("static.rust-lang.org", 443),
    ]


def test_conflicts_prevent_network_and_custom_apt_mirror_is_left_to_apt(tmp_path, monkeypatch):
    monkeypatch.setattr(preflight, "_packages", lambda: [])
    assert preflight.check(tmp_path, {GIT: "missing"}, online=True) == []
    preflight.check(tmp_path, {CLAUDE: "missing", NODE: "conflict"}, online=True)


@pytest.mark.parametrize("recovers", [True, False])
def test_provider_timeout_retries_without_exposing_proxy_settings(tmp_path, monkeypatch, recovers):
    calls = []

    def connection(address, *, timeout):
        calls.append(address)
        if len(calls) == 1 or not recovers:
            raise TimeoutError("private detail")
        return nullcontext()

    monkeypatch.setattr(preflight, "getproxies", lambda: {"https": "http://user@proxy.invalid:99"})
    monkeypatch.setattr(preflight, "proxy_bypass", lambda host: False)
    monkeypatch.setattr(preflight.socket, "create_connection", connection)
    monkeypatch.setattr(preflight.time, "sleep", lambda delay: None)
    issues = preflight.check(tmp_path, {SIGNAL: "missing"}, online=True)
    assert calls == [("proxy.invalid", 99)] * 2
    if recovers:
        assert issues == []
    else:
        assert "dl.flathub.org" in issues[0]
        assert "private detail" not in issues[0]
        assert "proxy.invalid" not in issues[0]


def test_inaccessible_directory_is_reported_on_python_312(tmp_path, monkeypatch):
    def inaccessible(path):
        raise PermissionError("private detail")

    monkeypatch.setattr(Path, "is_symlink", inaccessible)
    issues = preflight.check(tmp_path, {SIGNAL: "missing"}, online=True)
    assert ".local/state/cosmikase" in " ".join(issues)
    assert "private detail" not in " ".join(issues)


def test_read_only_system_only_blocks_package_changes(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "access", lambda *args: True)
    monkeypatch.setattr(os, "statvfs", lambda path: SimpleNamespace(f_flag=os.ST_RDONLY))
    assert preflight.check(tmp_path, {GIT: "managed"}) == []
    assert "read-only" in preflight.check(tmp_path, {GIT: "missing"}, online=True)[0]


def test_source_errors_do_not_print_private_configuration(tmp_path, monkeypatch):
    def broken(*args):
        raise ValueError("private detail")

    monkeypatch.setattr(preflight, "_packages", lambda: [])
    monkeypatch.setattr(preflight.sources, "matching", broken)
    issues = preflight.check(tmp_path, {CODE: "missing"}, online=True)
    assert "APT" in issues[0]
    assert "private detail" not in issues[0]


def test_space_budget_accounts_for_new_payloads(tmp_path, monkeypatch):
    monkeypatch.setattr(
        preflight.shutil, "disk_usage", lambda path: SimpleNamespace(free=1700 * preflight.MIB)
    )
    state = {Item("tools", name): "missing" for name in ("rust", "node", "uv", "codex")}
    assert preflight.check(tmp_path, state)
    (tmp_path / preflight.tools.CODEX_ROOT).mkdir(parents=True)
    assert not preflight.check(tmp_path, state)
