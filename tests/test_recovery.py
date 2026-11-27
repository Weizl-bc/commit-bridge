from bridge.instance import InstanceLock
from bridge.service import Service
from bridge.scheduler import Scheduler
from bridge.packages import archive, extract
from test_workflow import pair, selection, commit, command, transfer
import io
import pytest


def test_instance_lock(tmp_path):
    first, second = InstanceLock(tmp_path), InstanceLock(tmp_path)
    first.acquire()
    with pytest.raises(RuntimeError):
        second.acquire()
    first.release()
    second.acquire()
    second.release()


def test_offline_and_restart(pair):
    a, b, ar, br, remote = pair
    sha = commit(br, "offline")
    task = b.create("upload", selection(pair))
    Scheduler(b).tick()
    assert b.store.get("task", task["id"])["items"][0]["status"] == "waiting"
    restarted = Service(b.root)
    transfer(a, restarted)
    assert command(remote, "rev-parse", "main") == sha
    assert restarted.store.get("task", task["id"])["items"][0]["status"] == "pushed"


def test_frozen_commit_and_new_branch(pair):
    a, b, ar, br, remote = pair
    sha = commit(br, "selected")
    task = b.create("upload", [{**selection(pair)[0], "target": "feature/new"}])
    newer = commit(br, "after-click")
    transfer(a, b)
    assert command(remote, "rev-parse", "feature/new") == sha
    assert command(br, "rev-parse", "main") == newer


def test_local_ahead_and_duplicate_manual_import(pair):
    a, b, ar, br, remote = pair
    commit(br, "ahead")
    task = a.create("update", selection(pair), manual=True)
    path = a.zip(task["id"])
    with path.open("rb") as stream:
        result = b.import_zip(stream, True)
    assert result["items"][0]["status"] == "ahead"
    with path.open("rb") as stream:
        assert b.import_zip(stream, True)["id"] == result["id"]
    assert len(b.store.all("task")) == 1


def test_invalid_zip_cleans_staging(tmp_path):
    service = Service(tmp_path)
    with pytest.raises(ValueError):
        service.import_zip(io.BytesIO(b"invalid"))
    assert not list(tmp_path.glob("tmp*"))


def test_a_exports_remote_branch_without_local_branch(pair):
    a, b, ar, br, remote = pair
    command(ar, "push", "origin", "main:refs/heads/develop")
    task = a.create("update", [{"key": selection(pair)[0]["key"], "target": "develop"}], manual=True)
    assert task["items"][0]["status"] == "received"
    assert task["items"][0]["sha"] == command(remote, "rev-parse", "develop")
