import json
import subprocess
from pathlib import Path
import pytest
from bridge.git import Git, project_id
from bridge.packages import validate
from bridge.scheduler import Scheduler
from bridge.service import Service


def command(path, *args):
    result = subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def commit(path, text):
    (path / "code.txt").write_text(text)
    command(path, "add", ".")
    command(path, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-m", text)
    return command(path, "rev-parse", "HEAD")


@pytest.fixture
def pair(tmp_path):
    remote = tmp_path / "remote.git"
    remote.mkdir()
    command(remote, "init", "--bare", "--initial-branch=main")
    a_repo, b_repo = tmp_path / "a-repo", tmp_path / "b-repo"
    command(tmp_path, "clone", str(remote), str(a_repo))
    commit(a_repo, "initial")
    command(a_repo, "push", "origin", "main")
    command(tmp_path, "clone", str(remote), str(b_repo))
    shared = tmp_path / "shared"
    shared.mkdir()
    a, b = Service(tmp_path / "a"), Service(tmp_path / "b")
    for service, role, repo in ((a, "A", a_repo), (b, "B", b_repo)):
        service.store.put("settings", "local", {"role": role, "share": str(shared)})
        service.store.put("repo", project_id(str(remote)), {"key": project_id(str(remote)), "alias": "code", "path": str(repo), "update": "main"})
    return a, b, a_repo, b_repo, remote


def transfer(a, b):
    Scheduler(b).tick()
    Scheduler(a).tick()
    Scheduler(b).tick()


def selection(pair):
    return [{"key": pair[0].store.all("repo")[0]["key"], "source": "main", "target": "main"}]


def test_upload_and_idempotency(pair):
    a, b, ar, br, remote = pair
    sha = commit(br, "from B")
    task = b.create("upload", selection(pair))
    transfer(a, b)
    assert command(remote, "rev-parse", "main") == sha
    assert b.store.get("task", task["id"])["items"][0]["status"] == "pushed"
    transfer(a, b)
    assert command(remote, "rev-parse", "main") == sha
    assert command(ar, "rev-parse", "HEAD") != sha


@pytest.mark.parametrize("dirty,other,expected", [(False, False, "updated"), (True, False, "pending"), (False, True, "pending")])
def test_update_and_pending(pair, dirty, other, expected):
    a, b, ar, br, remote = pair
    sha = commit(ar, "from A")
    command(ar, "push", "origin", "main")
    if other:
        command(br, "switch", "-c", "feature")
    if dirty:
        (br / "untracked.txt").write_text("keep")
    task = b.create("update", selection(pair))
    transfer(a, b)
    result = b.store.get("task", task["id"])
    assert result["items"][0]["status"] == expected
    assert result["items"][0]["sha"] == sha
    if expected == "pending":
        if dirty:
            (br / "untracked.txt").unlink()
        if other:
            command(br, "switch", "main")
        assert b.retry(task["id"], selection(pair)[0]["key"])["items"][0]["status"] == "updated"
    assert command(br, "rev-parse", "main") == sha


def test_manual_both_directions(pair):
    a, b, ar, br, remote = pair
    sha = commit(br, "manual B")
    upload = b.create("upload", selection(pair), manual=True)
    archive = b.zip(upload["id"])
    with open(archive, "rb") as stream:
        assert a.import_zip(stream)["id"] == upload["id"]
    with open(archive, "rb") as stream:
        result = a.import_zip(stream, True)
    assert result["items"][0]["status"] == "pushed"
    assert command(remote, "rev-parse", "main") == sha
    command(ar, "pull", "--ff-only")
    sha = commit(ar, "manual A")
    command(ar, "push", "origin", "main")
    update = a.create("update", selection(pair), manual=True)
    archive = a.zip(update["id"])
    with open(archive, "rb") as stream:
        result = b.import_zip(stream, True)
    assert result["items"][0]["status"] == "updated"
    assert command(br, "rev-parse", "main") == sha


def test_diverged_and_diff(pair):
    a, b, ar, br, remote = pair
    commit(br, "local")
    commit(ar, "remote")
    command(ar, "push", "origin", "main")
    task = b.create("update", selection(pair))
    transfer(a, b)
    assert b.store.get("task", task["id"])["items"][0]["status"] == "conflict"
    diff = b.diff(task["id"], selection(pair)[0]["key"])
    assert "code.txt" in diff["diff"] and "remote" in diff["patch"]


def test_checksum_rejects_tampering(pair):
    a, b, ar, br, remote = pair
    task = b.create("upload", selection(pair))
    folder = b.folder(task["id"])
    bundle = folder / task["items"][0]["file"]
    bundle.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="校验失败"):
        validate(folder)


def test_rejected_push_new_branch_and_receipt_refresh(pair):
    a, b, ar, br, remote = pair
    sha = commit(br, "local B")
    commit(ar, "separate A")
    command(ar, "push", "origin", "main")
    task = b.create("upload", selection(pair))
    transfer(a, b)
    assert b.store.get("task", task["id"])["items"][0]["status"] == "failed"
    result = a.retry(task["id"], selection(pair)[0]["key"], "handoff")
    assert result["items"][0]["status"] == "pushed"
    Scheduler(b).tick()
    assert b.store.get("task", task["id"])["items"][0]["status"] == "pushed"
    assert command(remote, "rev-parse", "handoff") == sha


def test_recovery_after_push_before_receipt(pair):
    a, b, ar, br, remote = pair
    sha = commit(br, "recover")
    task = b.create("upload", selection(pair))
    transfer(a, b)
    task = a.store.get("task", task["id"])
    task["items"][0]["status"] = "running"
    a.save(task, a.folder(task["id"]))
    restarted = Service(a.root)
    restarted.process(task, restarted.folder(task["id"]), "A")
    assert task["items"][0]["status"] == "contained"
    assert command(remote, "rev-parse", "main") == sha


def test_missing_repo_does_not_block_other_items(pair):
    a, b, ar, br, remote = pair
    other = {**b.store.get("repo", selection(pair)[0]["key"]), "key": "example.com/team/missing"}
    b.store.put("repo", other["key"], other)
    task = b.create("upload", selection(pair) + [{"key": other["key"], "source": "main", "target": "other"}])
    transfer(a, b)
    statuses = [item["status"] for item in b.store.get("task", task["id"])["items"]]
    assert statuses == ["contained", "failed"]


def test_failed_fetch_can_retry_on_a(pair):
    a, b, ar, br, remote = pair
    task = b.create("update", selection(pair))
    # Temporarily break the configured remote without network access.
    command(ar, "remote", "set-url", "origin", str(remote.parent / "missing.git"))
    transfer(a, b)
    assert b.store.get("task", task["id"])["items"][0]["status"] == "failed"
    command(ar, "remote", "set-url", "origin", str(remote))
    a.retry(task["id"], selection(pair)[0]["key"])
    Scheduler(b).tick()
    assert b.store.get("task", task["id"])["items"][0]["status"] == "already"
