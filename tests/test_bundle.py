"""Build and exercise the same Git archive users download, outside the checkout."""

import json
import re
import runpy
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

from cosmikase.model import ROOT

ENV = {"PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"}


def build(root, out, *args):
    subprocess.run(
        ["make", "bundle", f"OUT={out}", *args],
        cwd=root,
        env=ENV,
        check=True,
        text=True,
        capture_output=True,
    )
    (archive,) = out.glob("cosmikase-pop26-v*.tar.gz")
    return archive


def test_unpacked_release(tmp_path):
    out = tmp_path / "release folder"
    archive = build(ROOT, out)
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=out, check=True)
    prefix = archive.name.removesuffix(".tar.gz")
    root = out / prefix
    with tarfile.open(archive) as bundle:
        for entry in bundle:
            assert entry.isfile() and entry.name.startswith(f"{prefix}/")
            assert entry.mode == (0o755 if entry.name == f"{prefix}/cosmikase" else 0o644)
        bundle.extractall(out, filter="data")

    tracked = subprocess.check_output(
        [
            "git",
            "ls-tree",
            "-r",
            "--name-only",
            "HEAD",
            "--",
            "profiles",
            "assets",
            "src/cosmikase",
        ],
        cwd=ROOT,
        env=ENV,
        text=True,
    )
    expected = {
        "cosmikase",
        "LICENSE",
        "README.md",
        "RECOVERY.md",
        "src/main.py",
        *tracked.splitlines(),
    }
    assert {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()} == expected
    for document in ["README.md", "RECOVERY.md"]:
        links = re.findall(r"\]\(([^)]+)\)", (root / document).read_text())
        assert links
        for link in links:
            target = (root / link).resolve()
            assert target.is_relative_to(root) and target.is_file(), link

    home = tmp_path / "empty home"
    home.mkdir()

    def preview(*args, expected=0):
        result = subprocess.run(
            ["./cosmikase", *args],
            cwd=root,
            env={**ENV, "HOME": str(home)},
            input="",
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == expected, (result.stdout, result.stderr)
        assert list(home.iterdir()) == []
        return result.stdout + result.stderr if expected else result.stdout

    base = json.loads(preview("plan", "--json"))
    assert "files/shell" not in base["resources"]
    assert "tools/chezmoi" not in base["resources"]
    shell = json.loads(preview("plan", "--json", "-p", "shell"))
    assert shell["resources"]["files/shell"] == "missing"
    assert "--resume" in preview("setup", "--help")
    assert "--health" in preview("verify", "--help")
    if not base["supported"]:
        for profile in ("base", "development"):
            report = preview("setup", "--dry-run", "-p", profile, expected=1)
            assert "Use Pop!_OS 26.04 x86_64 for installation." in report
            assert "Preview only" in report
    assert preview("--version").strip() == prefix.removeprefix("cosmikase-")


def test_bundle_uses_only_allowlisted_git_blobs(tmp_path):
    # Exercise the manifest with synthetic inputs in a separate repository.
    repo = tmp_path / "checkout"
    repo.mkdir()

    def git(*args):
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", *args],
            cwd=repo,
            env=ENV,
            check=True,
        )

    git("init", "--template=")
    builder = ROOT / "packaging/bundle.py"
    for name in runpy.run_path(str(builder))["SOURCES"]:
        target = repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("committed\n")
    (repo / "cosmikase").chmod(0o755)
    (repo / "src/cosmikase/__init__.py").write_text('RELEASE = "pop26-v9.0.0"\n')
    shutil.copyfile(builder, repo / "packaging/bundle.py")
    shutil.copyfile(ROOT / "Makefile", repo / "Makefile")
    for extra in ("assets/private", "src/cosmikase/private.py", "profiles/private.toml"):
        (repo / extra).write_text("excluded\n")
    git("add", ".")
    git("commit", "-m", "Fixture")
    first = build(repo, tmp_path / "first", "VERSION=pop26-v9.0.0")
    assert first.name == "cosmikase-pop26-v9.0.0.tar.gz"
    (repo / "LICENSE").write_text("staged\n")
    git("add", "LICENSE")
    (repo / "packaging/README.md").write_text("uncommitted\n")
    (repo / "profiles/local.toml").write_text("untracked\n")
    second = build(repo, tmp_path / "second")
    assert first.read_bytes() == second.read_bytes()
    assert build(repo, second.parent) == second
    with tarfile.open(second) as archive:
        names = [Path(entry.name).name for entry in archive]
        assert not any(name.startswith(("private", "local")) for name in names)
    second.write_bytes(b"previous release")
    with pytest.raises(subprocess.CalledProcessError) as failure:
        build(repo, second.parent)
    assert "preserve the existing files" in failure.value.stderr
    assert second.read_bytes() == b"previous release"
    with pytest.raises(subprocess.CalledProcessError) as failure:
        build(repo, tmp_path / "wrong", "VERSION=pop26-v9.0.1")
    assert "HEAD declares pop26-v9.0.0" in failure.value.stderr
    (repo / "LICENSE").unlink()
    (repo / "LICENSE").symlink_to("cosmikase")
    git("add", "LICENSE")
    git("commit", "-m", "Replace an input with a symlink")
    with pytest.raises(subprocess.CalledProcessError) as failure:
        build(repo, tmp_path / "linked")
    assert "regular file" in failure.value.stderr
