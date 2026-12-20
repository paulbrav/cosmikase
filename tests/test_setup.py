"""Exercise the complete setup flow in empty homes with synthetic package providers."""

import io
import json
import os
import sys
from dataclasses import replace

import pytest

from cosmikase import apt, cli, external, flatpak, preflight, selection, system, tools, ui
from cosmikase.model import ROOT, load


def saved_choice(home) -> selection.Selection:
    choice = selection.read(home)
    assert choice is not None
    return choice


@pytest.fixture
def workstation(tmp_path, monkeypatch):
    installed = {i.name: "1" for i in load([])}
    logs = []
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    monkeypatch.setattr(system, "installed", lambda: installed.copy())
    monkeypatch.setattr(system, "target", lambda: True)
    monkeypatch.setattr(system, "run", lambda *a, **kw: pytest.fail("unexpected system command"))
    monkeypatch.setattr(system, "download", lambda *a: pytest.fail("unexpected download"))
    monkeypatch.setattr(preflight, "_packages", lambda: [])
    monkeypatch.setattr(preflight, "_reachable", lambda url: logs.append(("network", url)) or True)
    monkeypatch.setattr(external, "status", lambda *args: None)
    monkeypatch.setattr(
        tools, "status", lambda home, name: "ok" if name in installed else "missing"
    )
    monkeypatch.setattr(
        apt.Channel, "state", lambda self, name: "ok" if name in installed else "missing"
    )
    monkeypatch.setattr(apt.Channel, "offers", lambda *args: True)
    monkeypatch.setattr(
        flatpak,
        "observe",
        lambda names: {name: "ok" if name in installed else "missing" for name in names},
    )

    def add(kind, names):
        logs.append((kind, names))
        installed.update(dict.fromkeys(names, "1"))

    monkeypatch.setattr(
        apt, "install", lambda packages, vendors, **kw: add("apt", packages + vendors)
    )
    monkeypatch.setattr(tools, "install", lambda home, name: add("tools", [name]))
    monkeypatch.setattr(flatpak, "install", lambda names: add("flatpak", names))
    return installed, logs


def interact(monkeypatch, answers, *args):
    monkeypatch.setattr(sys, "stdin", io.StringIO(answers))
    return cli.main(["setup", *args])


def test_menu_matches_the_profiles(capsys):
    assert {p.stem for p in (ROOT / "profiles").glob("*.toml")} == {"base", *ui.OPTIONS}
    assert cli.main(["profiles"]) == 0
    output = capsys.readouterr().out
    for name in ui.OPTIONS:
        assert name in output
    assert "chezmoi" not in output


@pytest.mark.parametrize(
    "answers", ["", "q\n", "2\nq\n", "2\n5\n\nq\n", "1\ncode\n\ni\nn\n", "1\n\n\n"]
)
def test_cancel_before_network_or_writes(workstation, monkeypatch, answers, tmp_path):
    assert interact(monkeypatch, answers) == 130
    assert workstation[1] == [] and not list(tmp_path.iterdir())


def test_interactive_developer(workstation, monkeypatch, tmp_path, capsys):
    aliases = tmp_path / ".bash_aliases"
    aliases.write_text("existing\n")
    # Invalid input changes nothing, even if some tokens are valid.
    assert interact(monkeypatch, "9\n2\n3 bogus\n5\n\ni\n") == 0
    assert aliases.read_text() == "existing\n"
    assert not (tmp_path / ".config").exists()
    saved = saved_choice(tmp_path)
    assert saved.profiles == ["development", "codex"]
    assert saved.step == "complete"
    assert "tools/codex" in saved.changes
    assert not set(workstation[0]).intersection(
        {"claude", "agy", "code", "brave-browser", "chezmoi"}
    )
    report = capsys.readouterr().out
    assert "Manual sign-in" in report and "Codex" in report and "verify --health" in report
    assert "Already present  " in report
    assert cli.main(["verify", "--json"]) == 0
    verified = json.loads(capsys.readouterr().out)
    assert verified["profiles"] == ["base", "development", "codex"]
    assert "tools/codex" in verified["resources"] and "tools/claude" not in verified["resources"]


def test_edit_conflict_preserves_user_files(workstation, tmp_path, monkeypatch, capsys):
    aliases = tmp_path / ".bash_aliases"
    aliases.write_text("my settings\n")
    assert interact(monkeypatch, "1\nshell code\n\ne\nshell\n\ni\ny\n") == 0
    output = capsys.readouterr().out
    assert "deselecting shell" in output
    assert apt.CHANNELS["code"].url in output
    assert saved_choice(tmp_path).profiles == ["code"]
    assert "code" in workstation[0] and "brave-browser" not in workstation[0]
    assert aliases.read_text() == "my settings\n"


def test_never_auto_authorize_vendor(workstation, tmp_path):
    assert cli.main(["setup", "--yes", "-p", "code"]) == 2
    assert not list(tmp_path.iterdir()) and not workstation[1]
    assert cli.main(["setup", "--yes", "-p", "code", "--allow-vendor-repos"]) == 0
    del workstation[0]["code"]
    assert cli.main(["setup", "--yes", "--resume"]) == 2


def test_explicit_args_and_review_required(workstation, tmp_path):
    assert cli.main(["setup", "--yes"]) == 2
    assert cli.main(["setup", "--resume"]) == 2
    for flags in (["--yes", "--dry-run"], ["--resume", "-p", "shell"], ["--y", "-p", "shell"]):
        with pytest.raises(SystemExit) as exc:
            cli.execute(["setup", *flags])
        assert exc.value.code == 2
    assert not list(tmp_path.iterdir()) and not workstation[1]


def test_dry_run_and_wrong_target_never_touch_state(workstation, tmp_path, monkeypatch):
    assert cli.main(["setup", "--dry-run", "-p", "development"]) == 0
    monkeypatch.setattr(system, "target", lambda: False)
    assert cli.main(["setup", "--dry-run"]) == 1
    assert cli.main(["setup", "--yes", "-p", "base"]) == 2
    assert not list(tmp_path.iterdir()) and not workstation[1]


def test_local_failure_before_network_or_state(workstation, tmp_path, monkeypatch):
    monkeypatch.setattr(preflight, "_packages", lambda: ["package transaction busy"])
    assert cli.main(["setup", "--yes", "-p", "development"]) == 2
    assert not list(tmp_path.iterdir()) and not workstation[1]


def test_verify_remembers_selection_and_checks_drift(workstation, tmp_path, capsys):
    installed, logs = workstation
    assert cli.main(["setup", "--yes", "-p", "agents"]) == 0
    assert cli.main(["verify"]) == 0
    record = tmp_path / selection.LOCATION
    before = record.stat()
    logs.clear()
    assert cli.main(["setup", "--resume", "--yes"]) == 0
    assert not logs and before.st_ino == record.stat().st_ino
    del installed["agy"]
    capsys.readouterr()
    assert cli.main(["verify", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["resources"]["tools/agy"] == "missing"
    assert cli.main(["verify", "-p", "base"]) == 0
    assert cli.main(["setup", "--resume", "--dry-run"]) == 0
    assert before.st_ino == record.stat().st_ino and not logs
    assert cli.main(["setup", "--resume", "--yes"]) == 0
    assert [names for kind, names in logs if kind == "tools"] == [["agy"]]


def test_scripted_install_remembers_explicit_profiles(workstation):
    assert cli.main(["install", "-p", "codex"]) == 0
    del workstation[0]["codex"]
    assert cli.main(["verify"]) == 1


@pytest.mark.parametrize("exception,expected", [(KeyboardInterrupt, 130), (OSError, 2)])
def test_interrupt_and_resume_skip_completed_phases(
    workstation, tmp_path, monkeypatch, exception, expected, capsys
):
    installed, logs = workstation
    with monkeypatch.context() as patch:
        install = tools.install

        def stop(home, name):
            if name == "node":
                raise exception()
            return install(home, name)

        patch.setattr(tools, "install", stop)
        assert cli.main(["setup", "--yes", "-p", "development", "-p", "obsidian"]) == expected
    assert saved_choice(tmp_path).step == "tools/node"
    assert "setup --resume" in capsys.readouterr().err
    assert "uv" in installed and "md.obsidian.Obsidian" not in installed
    assert cli.main(["verify"]) == 1
    assert cli.main(["setup", "--resume", "--yes"]) == 0
    assert cli.main(["verify"]) == 0
    assert sum(kind == "apt" for kind, _ in logs) == 1
    assert logs.count(("tools", ["uv"])) == 1
    assert logs[-1] == ("flatpak", ["md.obsidian.Obsidian"])
    assert saved_choice(tmp_path).step == "complete"


def test_optional_app_failure_leaves_core_ready(workstation, monkeypatch):
    installed, logs = workstation
    with monkeypatch.context() as patch:

        def fail(names):
            raise OSError("interrupted")

        patch.setattr(flatpak, "install", fail)
        assert cli.main(["setup", "--yes", "-p", "codex", "-p", "signal"]) == 2
    assert "codex" in installed and cli.main(["verify"]) == 1
    logs.clear()
    assert cli.main(["setup", "--yes", "--resume"]) == 0
    assert [k for k, _ in logs if k != "network"] == ["flatpak"]


def test_provider_cannot_claim_success_without_verification(workstation, tmp_path, monkeypatch):
    monkeypatch.setattr(apt, "install", lambda *args, **kw: None)
    assert cli.main(["setup", "--yes", "-p", "desktop"]) == 1
    assert saved_choice(tmp_path).step == "verify"
    assert cli.main(["verify"]) == 1


def test_preflight_disconnect_saves_intent_only(workstation, tmp_path, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(preflight, "_reachable", lambda url: False)
        assert cli.main(["setup", "--yes", "-p", "codex"]) == 2
    assert saved_choice(tmp_path).step == "preflight"
    assert not workstation[1]
    assert cli.main(["setup", "--resume", "--yes"]) == 0


def test_approval_is_not_retained(workstation, tmp_path, monkeypatch):
    def read(path):
        return {"codex": external.Approval(version="0.1.0", sha256="sensitive")} if path else {}

    monkeypatch.setattr(external, "load", read)
    monkeypatch.setattr(
        external, "status", lambda home, name, approval: "external" if approval else None
    )
    assert cli.main(["setup", "--yes", "-p", "codex", "--external-tools", "private-pins"]) == 0
    contents = (tmp_path / selection.LOCATION).read_text()
    assert "sensitive" not in contents and "private-pins" not in contents
    assert cli.main(["verify"]) == 2
    assert cli.main(["setup", "--resume", "--yes"]) == 2
    assert cli.main(["verify", "--external-tools", "private-pins"]) == 0


def test_recipe_change_requires_another_review(workstation, tmp_path):
    assert cli.main(["setup", "--yes", "-p", "base"]) == 0
    with selection.locked(tmp_path):
        selection.save(tmp_path, replace(saved_choice(tmp_path), release="earlier"))
    assert cli.main(["setup", "--resume", "--yes"]) == 2
    assert saved_choice(tmp_path).release == "earlier"


def test_changed_review_rejected(workstation, tmp_path, monkeypatch):
    def confirm(blocked):
        workstation[0].pop("git")
        return "install"

    monkeypatch.setattr(ui, "confirm", confirm)
    assert cli.main(["setup", "-p", "base"]) == 2
    assert selection.read(tmp_path) is None and not workstation[1]


def test_login_health_reports_selected_only(workstation, monkeypatch, capsys):
    assert cli.main(["setup", "--yes", "-p", "codex"]) == 0
    capsys.readouterr()

    def check(home, states, approvals):
        assert "tools/claude" not in [item.label for item in states]
        return {"git": "ready", "codex": "Sign out and back in."}

    monkeypatch.setattr(cli.health, "check", check)
    assert cli.main(["verify", "--health", "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["health"] == {"git": "ready", "codex": "Sign out and back in."}
    assert cli.main(["verify"]) == 0


def test_package_lock_recheck(workstation, monkeypatch):
    attempts = [["Wait for package updates."], [], []]
    monkeypatch.setattr(preflight, "_packages", lambda: attempts.pop(0))
    assert interact(monkeypatch, "r\ni\n", "-p", "desktop") == 0
    assert "cosmic-term" in workstation[0] and not attempts


def test_unrelated_approval_not_required(workstation, monkeypatch, tmp_path):
    monkeypatch.setattr(
        external,
        "load",
        lambda path: (
            {"claude": external.Approval(version="2.1.400", sha256="a" * 64)} if path else {}
        ),
    )
    assert cli.main(["setup", "--yes", "-p", "base", "--external-tools", "other"]) == 0
    assert not saved_choice(tmp_path).external
    assert cli.main(["verify"]) == 0
    assert cli.main(["setup", "--resume", "--yes"]) == 0


def test_no_repeated_login_prompt_when_rerun_changes_nothing(workstation, capsys):
    assert cli.main(["setup", "--yes", "-p", "codex"]) == 0
    first = capsys.readouterr().out
    assert "~/.local/share/cosmikase" in first and "~/.local/bin" in first
    assert cli.main(["setup", "--yes", "--resume"]) == 0
    second = capsys.readouterr().out
    assert "0 added" in second and "Sign out" not in second


@pytest.mark.parametrize("interactive", [True, False])
def test_interactive_apt_retains_provider_confirmation(workstation, monkeypatch, interactive):
    seen = []

    def install(packages, vendors, *, interactive):
        seen.append(interactive)
        workstation[0].update(dict.fromkeys(packages, "1"))

    monkeypatch.setattr(apt, "install", install)
    args = ["-p", "desktop"]
    if not interactive:
        args.append("--yes")
    assert interact(monkeypatch, "i\n", *args) == 0
    assert seen == [interactive]


@pytest.mark.parametrize("interactive", [True, False])
def test_apt_simulates_before_either_install_mode(monkeypatch, interactive):
    calls = []
    monkeypatch.setattr(system, "run", lambda *a, **kw: calls.append(a))
    apt.install(["git"], [], interactive=interactive)
    assert "--simulate" in calls[-3]
    assert "--no-remove" in calls[-2]
    assert ("-y" in calls[-2]) is not interactive
    assert calls[-1] == (apt.SUDO, "-k")
