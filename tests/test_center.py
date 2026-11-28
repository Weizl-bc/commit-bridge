import threading
import uuid
import pytest
from bridge.center.workspace import Workspace
from bridge.center.catalog import identity
from test_workflow import pair, command, commit


def centers(pair):
    a, b, ar, br, remote = pair
    left = Workspace(a, threading.RLock())
    right = Workspace(b, threading.RLock())
    left.tick()
    right.tick()
    left.tick()
    return left, right, ar, br, remote


def request(center, project_id, kind="sync", **extra):
    return center.jobs.request({"requestId": uuid.uuid4().hex, "projectId": project_id, "type": kind, **extra})


def pump(a, b, count=6):
    for _ in range(count):
        b.tick()
        a.tick()
    b.tick()


def test_shared_center_real_worktree_push_and_fixed_commit(pair):
    a, b, ar, br, remote = centers(pair)
    project_id = identity(str(remote))
    assert a.catalog.all()[0]["id"] == b.catalog.all()[0]["id"]
    assert a.catalog.binding(project_id)["path"] != b.catalog.binding(project_id)["path"]
    sha = commit(br, "center upload")
    job = request(b, project_id)
    commit(br, "later developer change")
    pump(a, b)
    result = b.jobs.get(job["id"])
    assert result["status"] == "completed"
    assert result["sha"] == sha
    assert command(remote, "rev-parse", "main") == command(ar, "rev-parse", "HEAD") == sha
    assert (ar / "code.txt").read_text() == "center upload"
    assert command(br, "rev-parse", "HEAD") != sha


def test_selected_commit_preserves_other_staged_files_and_idempotency(pair):
    a, b, ar, br, remote = centers(pair)
    command(br, "config", "user.name", "Test")
    command(br, "config", "user.email", "test@example.com")
    (br / "selected.txt").write_text("include")
    (br / "other.txt").write_text("preserve staged")
    command(br, "add", "other.txt")
    payload = {"requestId": uuid.uuid4().hex, "projectId": identity(str(remote)), "type": "sync",
               "files": ["selected.txt"], "message": "feat: selected files", "note": "checked"}
    job = b.jobs.request(payload)
    assert b.jobs.request(payload)["id"] == job["id"]
    pump(a, b)
    sha = command(br, "rev-parse", "HEAD")
    assert b.jobs.request(payload)["id"] == job["id"]
    assert command(br, "log", "-1", "--format=%s") == "feat: selected files"
    assert command(br, "diff", "--cached", "--name-only") == "other.txt"
    assert (ar / "selected.txt").read_text() == "include"
    assert not (ar / "other.txt").exists()
    assert command(remote, "rev-parse", "main") == sha


def test_receive_pending_then_apply_without_refetch(pair):
    a, b, ar, br, remote = centers(pair)
    sha = commit(ar, "center remote update")
    command(ar, "push", "origin", "main")
    (br / "keep.txt").write_text("unsaved")
    old = command(br, "rev-parse", "HEAD")
    job = request(b, identity(str(remote)), "fetch")
    pump(a, b)
    blocked = b.jobs.get(job["id"])
    assert blocked["status"] == "blocked" and blocked["reason"] == "devDirty"
    assert command(br, "rev-parse", "HEAD") == old
    (br / "keep.txt").unlink()
    b.jobs.retry(job["id"])
    assert b.jobs.get(job["id"])["status"] == "completed"
    assert command(br, "rev-parse", "HEAD") == sha


def test_branch_mismatch_dirty_relay_and_retry_keeps_request(pair):
    a, b, ar, br, remote = centers(pair)
    sha = commit(br, "safe relay update")
    (ar / "keep.txt").write_text("unsaved relay")
    job = request(b, identity(str(remote)))
    pump(a, b)
    assert b.jobs.get(job["id"])["reason"] == "relayDirty"
    assert (ar / "code.txt").read_text() == "initial"
    (ar / "keep.txt").unlink()
    b.jobs.retry(job["id"])
    pump(a, b)
    assert b.jobs.get(job["id"])["status"] == "completed"
    assert command(remote, "rev-parse", "main") == sha


def test_cancel_waiting_before_relay_changes_any_files(pair):
    a, b, ar, br, remote = centers(pair)
    initial = command(remote, "rev-parse", "main")
    commit(br, "cancel pending")
    job = request(b, identity(str(remote)))
    b.tick()
    b.jobs.cancel(job["id"])
    b.tick()
    pump(a, b)
    assert b.jobs.get(job["id"])["status"] == "cancelled"
    assert command(remote, "rev-parse", "main") == command(ar, "rev-parse", "HEAD") == initial


def test_divergence_requires_real_merge_not_ui_mark_complete(pair):
    a, b, ar, br, remote = centers(pair)
    commit(br, "local divergence")
    sha = commit(ar, "remote divergence")
    command(ar, "push", "origin", "main")
    job = request(b, identity(str(remote)), "fetch")
    pump(a, b)
    assert b.jobs.get(job["id"])["reason"] == "conflict"
    b.jobs.retry(job["id"])
    assert b.jobs.get(job["id"])["status"] == "blocked"
    command(br, "-c", "user.name=Test", "-c", "user.email=test@example.com", "merge", "--strategy=ours", "--no-edit", sha)
    b.jobs.retry(job["id"])
    assert b.jobs.get(job["id"])["status"] == "completed"
