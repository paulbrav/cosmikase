"""Synthetic checks for the manual proof. Use only temporary fixtures, system Git and Python."""

import importlib
import json
import socket
import subprocess
from argparse import Namespace

import pytest

from cosmikase.model import ROOT


@pytest.fixture
def dispatch(monkeypatch):
    monkeypatch.syspath_prepend(ROOT)
    module = importlib.import_module("proof.dispatch.main")
    # Only the separate disposable-guest rehearsal can prove enforcement.
    monkeypatch.setattr(module, "enforceable", lambda: True)
    return module


def git(repo, *args):
    subprocess.run(
        ["/usr/bin/git", "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid", *args],
        cwd=repo,
        env={"GIT_CONFIG_NOSYSTEM": "1", "HOME": str(repo)},
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "synthetic repo"
    repo.mkdir()
    git(repo, "init", "--object-format=sha1", "-b", "main")
    (repo / "input.txt").write_bytes(b"42\n")
    git(repo, "add", "input.txt")
    git(repo, "commit", "-m", "Synthetic")
    (repo / ".git/info/exclude").write_text("sentinel\n")
    (repo / "sentinel").write_bytes(b"IGNORE-ME")
    return repo


def test_only_selected_edit_crosses_the_boundary(dispatch, repo):
    snap, answer = dispatch.capture(repo, None)
    assert answer == "42"
    with pytest.raises(dispatch.Refused):
        dispatch.capture(repo, "input.txt")
    (repo / "input.txt").write_bytes(b"41\n")
    before = {path: path.read_bytes() for path in repo.rglob("*") if path.is_file()}
    with pytest.raises(dispatch.Refused):
        dispatch.capture(repo, None)
    edited, answer = dispatch.capture(repo, "input.txt")
    assert answer == "41"
    assert edited["revision"] == snap["revision"]
    assert edited["input_sha256"] != snap["input_sha256"]
    assert b"IGNORE-ME" not in dispatch.encode(edited)
    assert before == {path: path.read_bytes() for path in repo.rglob("*") if path.is_file()}


@pytest.mark.parametrize("case", ["bytes", "symlink", "hardlink", "staged", "tree", "mode"])
def test_refuses_ambiguous_or_sensitive_content(dispatch, repo, case):
    path = repo / "input.txt"
    if case == "bytes":
        path.write_bytes(b"41\nIGNORE-ME")
    elif case == "symlink":
        path.unlink()
        path.symlink_to(repo / "sentinel")
    elif case == "hardlink":
        (repo / "linked").hardlink_to(path)
    elif case == "staged":
        path.write_bytes(b"41\n")
        git(repo, "add", "input.txt")
        path.write_bytes(b"42\n")
    elif case == "tree":
        git(repo, "add", "-f", "sentinel")
        git(repo, "commit", "-m", "Extra tracked file")
    else:
        path.chmod(0o755)
    with pytest.raises(dispatch.Refused):
        dispatch.capture(repo, None)


@pytest.mark.parametrize("change", ["policy", "implementation", "workload", "extra"])
def test_policy_refusal_before_transfer(dispatch, tmp_path, monkeypatch, change):
    channel = tmp_path / "private"
    tmp_path.chmod(0o700)
    receiver = dispatch.Receiver(tmp_path / "guest")
    calls = []

    def exchange(sock, *args):
        calls.append(args)
        return {**receiver.environment, change: "unapproved"}

    monkeypatch.setattr(dispatch, "exchange", exchange)
    with socket.socket(socket.AF_UNIX) as sock:
        sock.bind(str(channel))
        sock.listen()
        with pytest.raises(dispatch.Refused, match="incompatible"):
            dispatch.dispatch(Namespace(channel=channel, action="submit"))
    assert calls == [("hello",)]
    assert not list(receiver.root.iterdir())


def test_missing_channel_stops_before_capture(dispatch, tmp_path):
    with pytest.raises(FileNotFoundError):
        dispatch.dispatch(Namespace(channel=tmp_path / "missing", action="submit"))


def test_staged_snapshot_identity_and_cancel(dispatch, tmp_path):
    receiver = dispatch.Receiver(tmp_path / "guest")
    revision = "e" * 40
    job = dispatch.describe(receiver.environment, dispatch.source(revision, "41"))["job"]
    with pytest.raises(dispatch.Refused):
        receiver.handle(["submit", job, revision, "42"])
    with pytest.raises(dispatch.Refused):
        receiver.handle(["submit", job, revision, "41", "--extra"])
    assert not list(receiver.root.iterdir())
    first = receiver.handle(["stage", job, revision, "41"])
    assert first["state"] == "staged"
    assert receiver.handle(["status", job]) == first
    assert receiver.handle(["cancel", job])["state"] == "cancelled"
    assert receiver.handle(["run", job])["launches"] == 0
    assert receiver.handle(["submit", job, revision, "41"])["launches"] == 0
    assert not (receiver.root / "work").exists()


def test_unexpected_worker_loss_is_terminal(dispatch, tmp_path, monkeypatch):
    monkeypatch.setattr(dispatch, "guard_command", lambda mode: ["/usr/bin/sleep", "5"])
    receiver = dispatch.Receiver(tmp_path / "guest")
    revision = "e" * 40
    job = dispatch.describe(receiver.environment, dispatch.source(revision, "42"))["job"]
    running = receiver.handle(["submit", job, revision, "42"])
    assert receiver.active
    receiver.active.kill()
    receiver.active.wait(timeout=5)
    assert running["state"] == "running"
    result = receiver.handle(["status", job])
    assert result["state"] == "lost"
    assert result["launches"] == 1
    assert receiver.handle(["run", job]) == result
    assert not (receiver.root / "work").exists()


def test_corrupt_record_cannot_launch_or_change_failure_to_success(dispatch, tmp_path):
    receiver = dispatch.Receiver(tmp_path / "guest")
    revision = "e" * 40
    job = dispatch.describe(receiver.environment, dispatch.source(revision, "41"))["job"]
    original = receiver.handle(["stage", job, revision, "41"])
    record = receiver.root / job
    record.write_text(json.dumps({**original, "source": dispatch.source(revision, "42")}))
    with pytest.raises(dispatch.Refused):
        receiver.handle(["run", job])
    assert receiver.active is None
    bad = {**original, "state": "passed", "exit_code": 1, "log": "FAIL"}
    record.write_text(json.dumps(bad))
    with pytest.raises(dispatch.Refused):
        receiver.handle(["status", job])


def test_transfer_is_an_allowlist_and_changed_snapshot_is_refused(
    dispatch, repo, tmp_path, monkeypatch
):
    channel = tmp_path / "channel"
    tmp_path.chmod(0o700)
    receiver = dispatch.Receiver(tmp_path / "guest")
    calls = []

    def exchange(sock, *args):
        calls.append(args)
        return receiver.handle(list(args))

    monkeypatch.setattr(dispatch, "exchange", exchange)
    (repo / "untracked").write_bytes(b"PRIVATE")
    (repo / "input.txt").write_bytes(b"41\n")
    options = Namespace(channel=channel, action="plan", repo=repo, edit="input.txt")
    with socket.socket(socket.AF_UNIX) as sock:
        sock.bind(str(channel))
        sock.listen()
        planned = dispatch.dispatch(options)
        options.job = planned["job"]
        options.action = "stage"
        dispatch.dispatch(options)
        assert calls == [
            ("hello",),
            ("hello",),
            ("stage", options.job, planned["source"]["revision"], "41"),
        ]
        (repo / "input.txt").write_bytes(b"42\n")
        options.edit = None
        calls.clear()
        with pytest.raises(dispatch.Refused, match="snapshot"):
            dispatch.dispatch(options)
        assert calls == [("hello",)]


def test_busy_worker_and_retry_never_launch_twice(dispatch, tmp_path, monkeypatch):
    monkeypatch.setattr(dispatch, "guard_command", lambda mode: ["/usr/bin/sleep", "5"])
    receiver = dispatch.Receiver(tmp_path / "guest")
    revision = "a" * 40
    first = dispatch.describe(receiver.environment, dispatch.source(revision, "42"))["job"]
    second = dispatch.describe(receiver.environment, dispatch.source(revision, "41"))["job"]
    receiver.handle(["submit", first, revision, "42"])
    try:
        running = receiver.active
        assert running and receiver.handle(["submit", first, revision, "42"])["launches"] == 1
        assert receiver.active is running
        with pytest.raises(dispatch.Refused, match="busy"):
            receiver.handle(["submit", second, revision, "41"])
        assert not (receiver.root / second).exists()
    finally:
        receiver.poll(cancel=True)
    assert receiver.handle(["status", first])["state"] == "cancelled"
    assert not (receiver.root / "work").exists()


@pytest.mark.parametrize(
    "changes",
    [
        {"state": "staged", "launches": 1},
        {"state": "running", "launches": 0},
        {"state": "running", "launches": True},
        {"state": "staged", "launches": 0, "log": "FAIL"},
        {"state": "cancelled", "launches": 0, "exit_code": 0},
        {"state": "lost", "launches": 1, "exit_code": None},
    ],
)
def test_only_exact_state_records_are_valid(dispatch, changes):
    identity = dispatch.describe({}, dispatch.source("a" * 40, "41"))
    with pytest.raises(dispatch.Refused):
        dispatch.verified({**identity, **changes}, identity["job"], {})


@pytest.mark.parametrize("answer", ["41", "42"])
def test_terminal_result_matches_frozen_input(dispatch, answer):
    identity = dispatch.describe({}, dispatch.source("b" * 40, answer))
    code = int(answer == "41")
    log = "FAIL" if code else "PASS"
    record = {
        **identity,
        "state": "failed" if code else "passed",
        "launches": 1,
        "exit_code": code,
        "log": log,
        "output_sha256": dispatch.digest((log + "\n").encode()),
    }
    assert dispatch.verified(record, identity["job"], {}) == record
    for replacement in [{"launches": 0}, {"log": "unexpected"}, {"output_sha256": "c" * 64}]:
        with pytest.raises(dispatch.Refused):
            dispatch.verified({**record, **replacement}, identity["job"], {})
    opposite = dispatch.describe({}, dispatch.source("b" * 40, "42" if code else "41"))
    with pytest.raises(dispatch.Refused, match="contradicts"):
        dispatch.verified({**record, **opposite}, opposite["job"], {})


def test_replaying_a_valid_old_record_or_removing_it_never_restarts(
    dispatch, tmp_path, monkeypatch
):
    monkeypatch.setattr(dispatch, "guard_command", lambda mode: ["/usr/bin/sleep", "5"])
    receiver = dispatch.Receiver(tmp_path / "guest")
    revision = "a" * 40
    job = dispatch.describe(receiver.environment, dispatch.source(revision, "42"))["job"]
    receiver.handle(["stage", job, revision, "42"])
    path = receiver.root / job
    old = path.read_bytes()
    receiver.handle(["submit", job, revision, "42"])
    receiver.poll(cancel=True)
    path.write_bytes(old)
    with pytest.raises(dispatch.Refused, match="stale"):
        receiver.handle(["run", job])
    path.unlink()
    with pytest.raises(dispatch.Refused):
        receiver.handle(["submit", job, revision, "42"])
    assert receiver.active is None


def test_guard_absence_or_change_prevents_guest_start(dispatch, tmp_path, monkeypatch):
    root = tmp_path / "jobs"
    monkeypatch.setattr(dispatch, "enforceable", lambda: False)
    with pytest.raises(dispatch.Refused, match="policy unavailable"):
        dispatch.Receiver(root)
    replacement = tmp_path / "policy.py"
    replacement.write_text("raise SystemExit(0)")
    monkeypatch.setattr(dispatch, "GUARD", replacement)
    with pytest.raises(dispatch.Refused, match="unapproved policy"):
        dispatch.Receiver(root)
    assert not root.exists()


def test_unapproved_endpoints_and_workloads_never_launch(dispatch, tmp_path):
    receiver = dispatch.Receiver(tmp_path / "guest")
    for option in ["allow", "deny", "shell", "network", "another-workload"]:
        with pytest.raises(dispatch.Refused):
            dispatch.guard_command(option)
        with pytest.raises(dispatch.Refused):
            receiver.handle([option, "b" * 64])
    with pytest.raises(dispatch.Refused, match="unknown job"):
        receiver.handle(["run", "a" * 64])
    assert not list(receiver.root.iterdir())
    assert receiver.active is None


def test_unexpected_output_is_discarded_before_recording(dispatch, tmp_path, monkeypatch):
    secret = "MOCK-CREDENTIAL"
    monkeypatch.setattr(dispatch, "guard_command", lambda mode: ["/usr/bin/printf", secret])
    receiver = dispatch.Receiver(tmp_path / "guest")
    revision = "e" * 40
    job = dispatch.describe(receiver.environment, dispatch.source(revision, "42"))["job"]
    receiver.handle(["submit", job, revision, "42"])
    assert receiver.active
    receiver.active.wait(timeout=5)
    record = receiver.handle(["result", job])
    assert record["state"] == "lost" and record["log"] == ""
    assert secret not in json.dumps(record)
    assert secret not in (receiver.root / job).read_text()
    assert not (receiver.root / "work").exists()
