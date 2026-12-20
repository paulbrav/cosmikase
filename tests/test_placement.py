"""Placement uses one shared manual CLI and the verified dispatcher from #20."""

import importlib
import os
import subprocess
import sys
import time
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from cosmikase.model import ROOT


@pytest.fixture
def case(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(ROOT)
    policy = importlib.import_module("proof.dispatch.place")
    core = policy.dispatch
    source = core.source("a" * 40, "42")
    env = {"arch": "x86_64", "policy": policy.POLICY, "implementation": core.implementation()}
    plan = core.describe(env, source)
    grant = {
        "workload": core.WORKLOAD,
        "host": "disposable-kvm",
        "policy": policy.POLICY,
        "job": plan["job"],
        "snapshot": core.digest(core.encode(source)),
        "guest_approved": True,
        "local_approved": True,
        "sampled_at": int(time.monotonic()),
        "available_mib": 128,
        "cpus": 1,
    }
    options = Namespace(
        action="run",
        mode="auto",
        client="codex",
        workload="sum-v1",
        job=grant["job"],
        repo=tmp_path,
        edit=None,
    )
    calls = []

    def transfer(args):
        calls.append(args.action)
        if args.action == "plan":
            return plan
        assert args.action == "submit" and args.job == grant["job"]
        return {"launches": 1, "state": "running"}

    def local(answer):
        assert answer == "42"
        calls.append("local")
        return {"state": "passed"}

    monkeypatch.setattr(policy, "PRIVATE", tmp_path)
    monkeypatch.setattr(policy, "approval", lambda: grant.copy())
    monkeypatch.setattr(core, "capture", lambda *_: (source, "42"))
    monkeypatch.setattr(core, "dispatch", transfer)
    monkeypatch.setattr(policy, "local", local)
    reader, writer = os.pipe2(os.O_NONBLOCK)
    try:
        os.write(writer, b"1")
        monkeypatch.setattr(
            policy, "permitted", lambda snapshot, consume: policy.available(reader, consume=consume)
        )
        yield Namespace(policy=policy, options=options, grant=grant, plan=plan, calls=calls)
    finally:
        os.close(reader)
        os.close(writer)


def test_disabled_by_default_without_inspecting_source(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-B",
            str(ROOT / "proof/dispatch/place.py"),
            "run",
            "--client",
            "agy",
            "--job",
            "e" * 64,
            "--repo",
            str(tmp_path / "missing"),
            "--workload",
            "sum-v1",
        ],
        capture_output=True,
        timeout=10,
    )
    assert result.returncode == 2 and b"delegation disabled" in result.stderr
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("client", ["codex", "claude", "agy"])
def test_one_shared_placement_per_client(case, client):
    case.options.client = client
    case.options.action = "plan"
    assert case.policy.place(case.options)["destination"] == "guest"
    assert not list(case.options.repo.iterdir())
    case.options.action = "run"
    result = case.policy.place(case.options)
    assert result["client"] == client and result["state"] == "running"
    assert case.policy.place(case.options)["state"] == "blocked"
    assert case.calls == ["plan", "plan", "submit"]


@pytest.mark.parametrize(
    "change",
    [
        {"workload": "deploy"},
        {"host": "other"},
        {"policy": "relaxed"},
        {"extra": True},
        {"sampled_at": 2**40},
        {"available_mib": "200"},
        {"guest_approved": 1},
        {"cpus": True},
        {"cpus": -1},
        {"snapshot": "e" * 64},
        {"job": "e" * 64},
    ],
)
def test_bad_operator_evidence_is_denied_before_transfer(case, change):
    case.grant.update(change)
    with pytest.raises(case.policy.dispatch.Refused):
        case.policy.place(case.options)
    assert not case.calls


def test_unsupported_client_workload_or_mode_cannot_authorize(case):
    for change in [{"client": "bot"}, {"workload": "deploy"}, {"mode": "custom"}]:
        with pytest.raises(case.policy.dispatch.Refused):
            case.policy.place(Namespace(**(vars(case.options) | change)))
    assert not case.calls


@pytest.mark.parametrize(
    "change",
    [
        {"policy": "relaxed"},
        {"implementation": "e" * 64},
        {"arch": "different"},
    ],
)
def test_incompatible_guest_refused_before_submission(case, change):
    case.plan["environment"].update(change)
    with pytest.raises(case.policy.dispatch.Refused):
        case.policy.place(case.options)
    assert case.calls == ["plan"]


def test_evidence_must_be_fresh_after_check(case, monkeypatch):
    def slow_plan(_):
        case.calls.append("plan")
        case.grant["sampled_at"] -= 30
        return case.plan

    monkeypatch.setattr(case.policy.dispatch, "dispatch", slow_plan)
    with pytest.raises(case.policy.dispatch.Refused, match="changed"):
        case.policy.place(case.options)
    with pytest.raises(case.policy.dispatch.Refused):
        case.policy.place(case.options)
    assert case.calls == ["plan"]


@pytest.mark.parametrize(
    "change",
    [
        {"available_mib": 127},
        {"cpus": 0},
        {"guest_approved": False},
    ],
)
def test_manual_override_cannot_expand_authorization(case, change):
    case.grant.update(change)
    case.options.mode = "guest"
    with pytest.raises(case.policy.dispatch.Refused):
        case.policy.place(case.options)
    case.options.mode = "auto"
    assert case.policy.place(case.options)["destination"] == "local"
    assert case.calls == ["local"]


def test_local_only_never_contacts_guest(case):
    case.options.mode = "local"
    case.grant["local_approved"] = False
    with pytest.raises(case.policy.dispatch.Refused):
        case.policy.place(case.options)
    case.grant["local_approved"] = True
    assert case.policy.place(case.options)["state"] == "passed"
    assert case.calls == ["local"]


def test_offline_before_launch_allows_only_approved_fallback(case, monkeypatch):
    def offline(args):
        assert args.action == "plan"
        raise ConnectionRefusedError

    monkeypatch.setattr(case.policy.dispatch, "dispatch", offline)
    case.grant["local_approved"] = False
    with pytest.raises(case.policy.dispatch.Refused):
        case.policy.place(case.options)
    case.grant["local_approved"] = True
    decision = case.policy.place(case.options)
    assert decision["reason"] == "guest offline before submission"
    assert case.policy.place(case.options)["state"] == "blocked"
    assert case.calls == ["local"]


def test_acknowledgement_loss_never_replays_locally_or_remotely(case, monkeypatch):
    def dropped(args):
        case.calls.append(args.action)
        if args.action == "plan":
            return case.plan
        assert args.job == case.options.job
        raise TimeoutError

    monkeypatch.setattr(case.policy.dispatch, "dispatch", dropped)
    outcome = case.policy.place(case.options)
    assert outcome["state"] == "unknown" and outcome["job"] == case.options.job
    assert outcome["recovery"] == "check status with this job ID"
    for mode in ("local", "guest", "auto"):
        case.options.mode = mode
        case.options.client = "claude"
        assert case.policy.place(case.options)["state"] == "blocked"
    assert case.calls == ["plan", "submit"]


def test_simultaneous_clients_share_one_claim(case, monkeypatch):
    waiting = Barrier(2)
    dispatch = case.policy.dispatch.dispatch

    def together(options):
        if options.action == "plan":
            waiting.wait(timeout=5)
        return dispatch(options)

    monkeypatch.setattr(case.policy.dispatch, "dispatch", together)
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(case.policy.place, [case.options, case.options]))
    assert {r["state"] for r in replies} == {"running", "blocked"}
    assert case.calls.count("submit") == 1


def test_no_fallback_after_gate_loss(case, monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(case.policy, "permitted", missing)
    with pytest.raises(FileNotFoundError):
        case.policy.place(case.options)
    assert not case.calls


def test_closed_operator_pipe_aborts_even_with_unread_byte(case):
    r, w = os.pipe2(os.O_NONBLOCK)
    try:
        os.write(w, b"1")
        os.close(w)
        assert not case.policy.available(r, consume=True)
    finally:
        os.close(r)


def test_callers_cannot_supply_their_own_grant_or_ordinary_gate(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(ROOT)
    policy = importlib.import_module("proof.dispatch.place")
    monkeypatch.setattr(policy, "ROOT", tmp_path)
    grant = tmp_path / "approval.toml"
    grant.write_text("guest_approved = true\n")
    with pytest.raises(policy.dispatch.Refused, match="operator approval"):
        policy.approval()
    fake = tmp_path / ("a" * 64)
    fake.write_bytes(b"1")
    with pytest.raises(policy.dispatch.Refused, match="operator gate"):
        policy.permitted(fake.name, consume=True)
    link = tmp_path / ("b" * 64)
    link.symlink_to(fake)
    with pytest.raises(OSError):
        policy.permitted(link.name, consume=True)
