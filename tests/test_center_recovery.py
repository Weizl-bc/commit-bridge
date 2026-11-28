import threading
import pytest
from bridge.center.catalog import identity
from bridge.center.workspace import Workspace
from bridge.center.mailbox import Mailbox
from bridge.center.details import local_changes
from test_workflow import pair, command, commit
from test_center import centers, pump, request


def test_offline_snapshot_survives_workspace_restart(pair, tmp_path):
    a, b, ar, br, remote = centers(pair)
    shared = b.store.settings()["share"]
    b.store.configure("B", str(tmp_path / "unavailable"))
    sha = commit(br, "offline fixed commit")
    job = request(b, identity(str(remote)))
    b.tick()
    assert b.jobs.get(job["id"])["status"] == "waiting"
    commit(br, "later local commit")
    b.store.configure("B", shared)
    restarted = Workspace(pair[1], threading.RLock())
    pump(a, restarted)
    assert restarted.jobs.get(job["id"])["status"] == "completed"
    assert command(ar, "rev-parse", "HEAD") == command(remote, "rev-parse", "main") == sha
    assert command(br, "rev-parse", "HEAD") != sha


def test_push_rejection_retries_same_commit_without_duplicate(pair):
    a, b, ar, br, remote = centers(pair)
    command(br, "config", "user.name", "QA")
    command(br, "config", "user.email", "qa@example.invalid")
    (br / "selected.txt").write_text("preserved commit")
    hook = remote / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8", newline="\n")
    job = request(b, identity(str(remote)), files=["selected.txt"], message="selected once")
    pump(a, b)
    failed = b.jobs.get(job["id"])
    assert failed["status"] == "failed" and failed["step"] == 3
    sha = failed["sha"]
    count = command(br, "rev-list", "--count", "main")
    hook.unlink()
    b.jobs.retry(job["id"])
    pump(a, b)
    assert b.jobs.get(job["id"])["status"] == "completed"
    assert command(remote, "rev-parse", "main") == sha
    assert command(br, "rev-list", "--count", "main") == count


def test_completed_receipt_outbox_recovers_after_restart(pair, monkeypatch):
    a, b, ar, br, remote = centers(pair)
    sha = commit(br, "receipt outage")
    job = request(b, identity(str(remote)))
    original = Mailbox.send
    outage = [True]
    def send(mailbox, bucket, source):
        from bridge.packages import validate
        packet = validate(source)
        if bucket == "results" and packet["job"]["status"] == "completed" and outage[0]:
            raise OSError("receipt channel temporarily unavailable")
        return original(mailbox, bucket, source)
    monkeypatch.setattr(Mailbox, "send", send)
    with pytest.raises(OSError):
        pump(a, b)
    assert command(remote, "rev-parse", "main") == sha
    assert a.jobs.get(job["id"])["receiptPending"]
    outage[0] = False
    restarted = Workspace(pair[0], threading.RLock())
    pump(restarted, b, count=2)
    assert b.jobs.get(job["id"])["status"] == "completed"
    assert not restarted.jobs.get(job["id"])["receiptPending"]


def test_bootstrap_existing_remote_branch_and_fresh_pending_count(pair):
    a, b, ar, br, remote = centers(pair)
    project_id = identity(str(remote))
    command(ar, "switch", "-c", "release/existing")
    sha = commit(ar, "release existing")
    command(ar, "push", "origin", "release/existing")
    project = a.catalog.get(project_id)
    a.catalog.save({**project, "branch": "release/existing"})
    b.try_sync()
    job = request(b, project_id, "fetch", checkout=True)
    pump(a, b)
    assert b.jobs.get(job["id"])["status"] == "completed"
    assert command(br, "symbolic-ref", "--short", "HEAD") == "release/existing"
    assert command(br, "rev-parse", "HEAD") == sha
    assert local_changes(b, project_id)["ahead"] == 0
