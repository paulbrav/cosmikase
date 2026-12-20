"""Synthetic interruption, current state and recovery checks in disposable homes."""

import email.message
import hashlib
import http.client
import io
import os
import shutil
import subprocess
import tarfile
import urllib.error
from pathlib import Path

import pytest

from cosmikase import system, tools
from cosmikase.model import Error


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path / ".local/bin"))
    monkeypatch.delenv("RUSTUP_HOME", raising=False)
    monkeypatch.delenv("NVM_DIR", raising=False)
    monkeypatch.setattr(system, "run", lambda *a, **kw: pytest.fail("unexpected execution"))
    monkeypatch.setattr(system, "download", lambda *a: pytest.fail("unexpected download"))
    return tmp_path


def test_atomic_directory_publication_never_replaces_a_racing_directory(home):
    src = home / "staged"
    dst = home / "existing"
    src.mkdir()
    dst.mkdir()
    before = dst.stat().st_ino
    with pytest.raises(FileExistsError):
        system.publish_directory(src, dst)
    assert dst.stat().st_ino == before
    assert src.is_dir()


@pytest.mark.parametrize("command", ["uv", "uvx", "node", "npm"])
@pytest.mark.parametrize("broken", [False, True])
def test_path_collision_stops_before_install(home, monkeypatch, command, broken):
    other = home / "existing" / command
    other.parent.mkdir()
    if broken:
        other.symlink_to("unknown")
    else:
        other.write_bytes(b"#!/bin/sh\nexit 1\n")
        other.chmod(0o755)
    monkeypatch.setenv("PATH", os.pathsep.join((os.environ["PATH"], str(other.parent))))
    tool = "uv" if command.startswith("uv") else "node"
    assert tools.status(home, tool) == "conflict"
    with pytest.raises(Error, match="Conflicting"):
        tools.install(home, tool)
    assert sorted(home.iterdir()) == [other.parent]
    assert other.is_symlink() if broken else other.read_bytes() == b"#!/bin/sh\nexit 1\n"


@pytest.fixture
def node(home, monkeypatch):
    # Small synthetic archive with exactly the native release layout.
    (home / ".nvm").mkdir()
    nvm = b"synthetic"
    (home / ".nvm/nvm.sh").write_bytes(nvm)
    (home / ".nvm/nvm.sh").chmod(0o755)
    nvm_digest = hashlib.sha256(nvm).hexdigest()
    synthetic = tools.Archive("unused", "unused", (("nvm", ".nvm/nvm.sh", nvm_digest),))
    monkeypatch.setattr(tools, "NVM", synthetic)
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w") as archive:
        for path, name in (("bin/node", "NODE_SHA256"), (tools.NPM_CLI, "NPM_SHA256")):
            payload = name.encode()
            entry = tarfile.TarInfo(f"{tools.NODE_ROOT}/{path}")
            entry.mode = 0o755
            entry.size = len(payload)
            archive.addfile(entry, io.BytesIO(payload))
            monkeypatch.setattr(tools, name, hashlib.sha256(payload).hexdigest())
        link = tarfile.TarInfo(f"{tools.NODE_ROOT}/bin/npm")
        link.type = tarfile.SYMTYPE
        link.linkname = "../" + tools.NPM_CLI
        archive.addfile(link)

    def download(url, digest):
        assert (url, digest) == (tools.NODE_URL, tools.NODE_DIGEST)
        return output.getvalue()

    monkeypatch.setattr(system, "download", download)
    return home / tools.NODE_DIR


def test_interrupted_node_retries_without_touching_other_files(home, node, monkeypatch):
    shell = home / ".bash_aliases"
    shell.write_text("personal")
    legacy = node.parent / "tmp01234567" / tools.NODE_ROOT
    legacy.mkdir(parents=True)
    (legacy / "partial").write_bytes(b"keep")

    def stop(archive, directory, *, filter):
        assert Path(directory).parent == node.parent.parent
        assert filter == "data"
        raise KeyboardInterrupt

    with monkeypatch.context() as scoped:
        scoped.setattr(tarfile.TarFile, "extractall", stop)
        with pytest.raises(KeyboardInterrupt):
            tools.install(home, "node")
    assert not node.exists()
    assert tools.node_status(home) == "missing"
    tools.install(home, "node")
    assert tools.node_status(home) == "ok"
    assert (legacy / "partial").read_bytes() == b"keep"
    assert shell.read_text() == "personal"
    assert (home / ".local/bin/node").resolve() == node / "bin/node"
    assert (home / ".local/bin/npm").resolve() == node / tools.NPM_CLI
    # A missing link in a previous installation can be repaired fully offline.
    monkeypatch.setattr(system, "download", lambda *a: pytest.fail("unexpected download"))
    (home / ".local/bin/npm").unlink()
    assert tools.node_status(home) == "missing"
    tools.install(home, "node")
    assert tools.node_status(home) == "ok"
    (home / ".local/bin/node").unlink()
    (home / ".local/bin/node").symlink_to("other-command")
    assert tools.node_status(home) == "conflict"


def test_legacy_named_user_runtime_is_preserved(home, node):
    other = node.parent / "tmp-unfinished/bin"
    other.mkdir(parents=True)
    (other / "node").write_text("keep")
    assert tools.node_status(home) == "conflict"
    assert (other / "node").read_text() == "keep"


def example_toolchain(root):
    default = "stable-x86_64-unknown-linux-gnu"
    directory = root / "toolchains" / default / "bin"
    directory.mkdir(parents=True)
    (root / "settings.toml").write_text(f'default_toolchain = "{default}"\n')
    for name in ("rustc", "cargo"):
        shutil.copy("/usr/bin/true", directory / name)
    (directory.parent / "lib").mkdir()
    (directory.parent / "lib/librustc_driver.so").write_bytes(b"example")
    return directory


@pytest.mark.parametrize("truncate", [4, 20, 64, 1024, -1])
def test_rust_requires_intact_elf_and_never_adopts_existing_toolchain(home, truncate):
    directory = example_toolchain(home / ".rustup")
    assert tools.rust_bin(home) == directory
    tools.install(home, "rust")
    assert not tools.rust_verified(home)
    assert not (home / ".rustup/.cosmikase.sha256").exists()
    compiler = directory / "rustc"
    compiler.write_bytes(compiler.read_bytes()[:truncate])
    assert tools.status(home, "rust") == "conflict"
    assert tools.rust_bin(home) is None


@pytest.mark.parametrize("change", ["bin/rustc", "bin/cargo", "lib/librustc_driver.so"])
def test_rust_interruption_receipt_and_drift(home, monkeypatch, change):
    attempts = []

    def bootstrap(*command, env):
        assert command == ("/usr/bin/rustup", "default", "stable")
        root = Path(env["RUSTUP_HOME"])
        assert root.parent.parent == home and root.name == ".rustup"
        attempts.append(root)
        if len(attempts) == 1:
            root.mkdir()
            (root / "settings.toml").touch()
            raise subprocess.CalledProcessError(1, command)
        example_toolchain(root)

    monkeypatch.setattr(system, "run", bootstrap)
    with pytest.raises(subprocess.CalledProcessError):
        tools.install(home, "rust")
    assert not (home / ".rustup").exists()
    assert tools.status(home, "rust") == "missing"
    tools.install(home, "rust")
    assert tools.rust_verified(home)
    assert (home / tools.RUST_RECEIPT).stat().st_mode & 0o777 == 0o600
    directory = tools.rust_bin(home)
    assert directory is not None
    with (directory.parent / change).open("ab") as stream:
        stream.write(b"changed")
    assert not tools.rust_verified(home)
    tools.install(home, "rust")
    assert not tools.rust_verified(home)
    assert len(attempts) == 2


@pytest.mark.parametrize("published", [False, True])
def test_rust_receipt_and_toolchain_are_published_together(home, monkeypatch, published):
    def bootstrap(*command, env):
        example_toolchain(Path(env["RUSTUP_HOME"]))

    publish = system.publish_directory

    def interrupt(staged_root, destination):
        assert destination == home / ".rustup"
        assert not destination.exists()
        assert (staged_root / ".cosmikase.sha256").is_file()
        assert tools.rust_verified(staged_root.parent)
        if published:
            publish(staged_root, destination)
        raise KeyboardInterrupt

    monkeypatch.setattr(system, "run", bootstrap)
    with monkeypatch.context() as scoped:
        scoped.setattr(system, "publish_directory", interrupt)
        with pytest.raises(KeyboardInterrupt):
            tools.install(home, "rust")
    assert (home / ".rustup").exists() == published
    assert tools.rust_verified(home) == published
    tools.install(home, "rust")
    assert tools.rust_verified(home)
    assert sorted(home.iterdir()) == [home / ".rustup"]


def test_rust_receipt_failure_leaves_no_partial_installation(home, monkeypatch):
    def bootstrap(*command, env):
        example_toolchain(Path(env["RUSTUP_HOME"]))

    def fail(stage, relative, data, mode):
        assert stage.parent == home and relative == ".rustup/.cosmikase.sha256"
        raise OSError("full")

    monkeypatch.setattr(system, "run", bootstrap)
    with monkeypatch.context() as scoped:
        scoped.setattr(tools.files, "publish", fail)
        with pytest.raises(OSError, match="full"):
            tools.install(home, "rust")
    assert not list(home.iterdir())
    assert tools.status(home, "rust") == "missing"
    tools.install(home, "rust")
    assert tools.rust_verified(home)


URL = "https://example.invalid/release"


class Response(io.BytesIO):
    def geturl(self):
        return URL


def test_retries_connection_failure_and_interrupted_download(monkeypatch):
    delays = []
    monkeypatch.setattr(system.time, "sleep", delays.append)

    def fetch(url, timeout):
        assert url == URL
        if not delays:
            raise urllib.error.URLError(ConnectionResetError())
        if len(delays) == 1:
            raise http.client.IncompleteRead(b"wrong")
        return Response(b"verified")

    monkeypatch.setattr(system.urllib.request, "urlopen", fetch)
    assert system.download(URL, hashlib.sha256(b"verified").hexdigest()) == b"verified"
    assert delays == [1, 2]


@pytest.mark.parametrize(("code", "delays"), [(404, []), (503, [1, 2])])
def test_download_retries_are_bounded(monkeypatch, code, delays):
    seen = []
    monkeypatch.setattr(system.time, "sleep", seen.append)

    def fetch(url, timeout):
        raise urllib.error.HTTPError(url, code, "test", email.message.Message(), None)

    monkeypatch.setattr(system.urllib.request, "urlopen", fetch)
    with pytest.raises(Error, match="Download failed"):
        system.download(URL, "f" * 64)
    assert seen == delays


def test_never_retry_bad_checksums(monkeypatch):
    monkeypatch.setattr(system.time, "sleep", lambda _: pytest.fail("unexpected retry"))
    monkeypatch.setattr(system.urllib.request, "urlopen", lambda *a, **kw: Response(b"wrong"))
    with pytest.raises(Error, match="Checksum"):
        system.download(URL, "0" * 64)


def test_bad_redirect_is_not_retried(monkeypatch):
    monkeypatch.setattr(system.time, "sleep", lambda _: pytest.fail("unexpected retry"))
    monkeypatch.setattr(Response, "geturl", lambda _: "http://example.invalid/untrusted")
    monkeypatch.setattr(system.urllib.request, "urlopen", lambda *a, **kw: Response(b"wrong"))
    with pytest.raises(Error, match="non-HTTPS"):
        system.download(URL, "0" * 64)


def test_malformed_http_response_is_actionable(monkeypatch):
    def fetch(url, timeout):
        raise http.client.BadStatusLine("invalid response")

    monkeypatch.setattr(system.time, "sleep", lambda _: pytest.fail("unexpected retry"))
    monkeypatch.setattr(system.urllib.request, "urlopen", fetch)
    with pytest.raises(Error, match="Download failed"):
        system.download(URL, "0" * 64)


def test_only_probe_missing_downloads(home, node, monkeypatch):
    from cosmikase import preflight
    from cosmikase.model import Item

    monkeypatch.setattr(system, "target", lambda: True)
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    needed = {Item("tools", "node"): "missing"}
    urls = []
    monkeypatch.setattr(preflight, "_reachable", lambda address: urls.append(address) or True)
    assert preflight.check(home, needed, online=True) == []
    assert urls == ["https://nodejs.org"]
    urls.clear()
    tools.install(home, "node")
    (home / ".local/bin/npm").unlink()
    assert tools.node_status(home) == "missing"
    assert preflight.check(home, needed, online=True) == []
    assert not urls


def test_repair_codex_launcher_without_downloading_again(home, monkeypatch):
    from cosmikase import preflight
    from cosmikase.model import Item

    target = tools.CODEX_ROOT + "/bin/codex"
    data = b"verified"
    archive = tools.Archive(URL, "unused", (("codex", target, hashlib.sha256(data).hexdigest()),))
    monkeypatch.setitem(tools.ARCHIVES, "codex", archive)
    tools.files.publish(home, target, data, 0o755)
    assert tools.status(home, "codex") == "missing"
    assert preflight._providers(home, [Item("tools", "codex")]) == set()
    tools.install(home, "codex")
    assert tools.status(home, "codex") == "ok"
