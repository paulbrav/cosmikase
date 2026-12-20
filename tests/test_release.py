"""Exercise the documented entry point without a real installation."""

import subprocess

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
