"""Exercise the documented entry point without a real installation."""

import re
import subprocess
import tomllib
from urllib.parse import urlsplit

from cosmikase import RELEASE
from cosmikase.model import ROOT


def run_cli(home, *args):
    return subprocess.run(
        [str(ROOT / "cosmikase"), *args],
        cwd=home,
        env={"HOME": str(home), "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
    )


def test_help_presents_plan_before_install(tmp_path):
    result = run_cli(tmp_path, "--help")
    assert result.returncode == 0
    help_text = " ".join(result.stdout.split())
    assert "read-only" in help_text
    assert help_text.index("./cosmikase plan") < help_text.index("./cosmikase install")
    assert "./cosmikase verify" in help_text
    assert list(tmp_path.iterdir()) == []


def test_preview_preserves_previous_checkout_and_link(tmp_path):
    previous = tmp_path / "previous checkout"
    previous.mkdir()
    target = previous / "aliases"
    target.write_text("# previous settings\n")
    link = tmp_path / ".bash_aliases"
    link.symlink_to(target)
    for args in (["plan"], ["install", "--dry-run"]):
        packages = run_cli(tmp_path, *args, "-p", "containers")
        assert packages.returncode == 0
        assert "apt/docker.io" in packages.stdout
        assert "files/shell" not in packages.stdout
        result = run_cli(tmp_path, *args, "-p", "shell")
        assert result.returncode == 1
        assert any(
            row.split()[:2] == ["conflict", "files/shell"] for row in result.stdout.splitlines()
        )
        assert link.readlink() == target
        assert target.read_text() == "# previous settings\n"
        assert set(tmp_path.iterdir()) == {previous, link}
        assert list(previous.iterdir()) == [target]


def test_default_guide_and_release_point_to_the_shipped_version(tmp_path):
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert "pop26-v" + project["project"]["version"] == RELEASE
    assert run_cli(tmp_path, "--version").stdout.strip() == RELEASE
    guide = (ROOT / "README.md").read_text()
    assert f"cosmikase-{RELEASE}.tar.gz" in guide
    assert "sha256sum -c SHA256SUMS" in guide
    assert f"cd cosmikase-{RELEASE}" in guide
    assert "./cosmikase setup" in guide and "./cosmikase verify --health" in guide
    for doc in (ROOT / "README.md", ROOT / "docs/release.md"):
        assert f"/releases/tag/{RELEASE}" in doc.read_text()
    for doc in (
        ROOT / "README.md",
        *(ROOT / "docs").glob("*.md"),
        *(ROOT / "packaging").glob("*.md"),
    ):
        for href in re.findall(r"\]\(([^)]+)\)", doc.read_text()):
            url = urlsplit(href)
            if url.scheme or not url.path:
                continue
            target = (doc.parent / url.path).resolve()
            assert target.is_relative_to(ROOT) and target.exists(), (doc.name, href)
