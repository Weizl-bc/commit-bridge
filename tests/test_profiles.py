import json
import sqlite3
import shutil
import pytest
from fastapi.testclient import TestClient
from bridge.api import create_app
from bridge.store import Store
from bridge.service import Service
from bridge.scheduler import Scheduler
from bridge.git import project_id
from test_workflow import pair, commit, command


def legacy_database(root):
    root.mkdir()
    with sqlite3.connect(root / "bridge.db") as db:
        db.execute("CREATE TABLE records(kind TEXT,id TEXT,body TEXT,PRIMARY KEY(kind,id))")
        rows = [("settings", "local", {"role": "B", "share": str(root / "shared")}),
                ("repo", "example/team/project", {"key": "example/team/project", "alias": "legacy", "path": str(root / "relay-repo"), "update": "main"}),
                ("task", "a" * 32, {"id": "a" * 32, "items": []})]
        db.executemany("INSERT INTO records VALUES(?,?,?)", [(kind, key, json.dumps(body)) for kind, key, body in rows])


def test_legacy_requires_explicit_ownership_and_is_idempotent(tmp_path):
    root = tmp_path / "legacy"
    legacy_database(root)
    store = Store(root)
    assert store.all("repo") == []
    assert store.all("task") == []
    assert store.settings()["share"] == ""
    assert store.legacy()["repos"][0]["alias"] == "legacy"
    store.assign_legacy("A")
    assert store.legacy() is None
    assert store.all("repo") == []
    store.configure("A", store.role_profiles()["A"]["share"])
    assert store.all("repo")[0]["alias"] == "legacy"
    assert store.settings()["share"] == str(root / "shared")
    assert Service(root).folder("a" * 32) == root / "requests" / ("a" * 32)
    restarted = Store(root)
    assert len(restarted.all("repo")) == 1
    assert restarted.legacy() is None


def test_profile_paths_tasks_and_connections_are_independent(tmp_path):
    store = Store(tmp_path)
    for role in ("A", "B"):
        store.configure(role, str(tmp_path / role))
        store.put("repo", "same-project", {"path": role})
        store.put("task", "same-task", {"role": role})
        store.put("connection", "gitlab", {"role": role})
    for role in ("A", "B"):
        store.configure(role, store.role_profiles()[role]["share"])
        assert store.get("repo", "same-project")["path"] == role
        assert store.get("task", "same-task")["role"] == role
        assert store.get("connection", "gitlab")["role"] == role
        assert store.settings()["share"] == str(tmp_path / role)
    store.delete("repo", "same-project")
    store.configure("A", "")
    assert store.get("repo", "same-project")["path"] == "A"


def test_legacy_collision_rolls_back_all_changes(tmp_path):
    root = tmp_path / "legacy"
    legacy_database(root)
    store = Store(root)
    store.configure("A", "")
    store.put("repo", "example/team/project", {"path": "new"})
    with pytest.raises(ValueError, match="相同记录"):
        store.assign_legacy("A")
    assert store.get("repo", "example/team/project")["path"] == "new"
    assert store.legacy()["taskCount"] == 1
    assert store.get("legacy-storage", "A:" + "a" * 32) is None


def test_device_identity_and_api_profile_switch(tmp_path):
    app = create_app(tmp_path, background=False)
    with TestClient(app) as client:
        first = client.get("/api/state").json()
        assert first["device"]["name"] and first["device"]["system"]
        store = app.state.service.store
        store.put("task", "t", {"role": "B"})
        store.put("repo", "project", {"key": "project", "alias": "dev", "path": str(tmp_path / "dev"), "update": "main"})
        assert client.put("/api/settings", json={"role": "B", "share": str(tmp_path / "dev-share")}).status_code == 200
        assert client.put("/api/settings", json={"role": "A", "share": str(tmp_path / "relay-share")}).status_code == 200
        relay = client.get("/api/state").json()
        assert relay["repos"] == relay["tasks"] == []
        assert relay["device"] == first["device"]
        assert relay["configRevision"] > first["configRevision"]
        assert client.post("/api/repos", headers={"X-Bridge-Role": "B"}, json={"key": "x", "alias": "x", "path": str(tmp_path), "update": "main"}).status_code == 400
        assert client.get("/api/tasks/" + "a" * 32 + "/download?role=B").status_code == 400
        assert client.get("/api/tasks/" + "a" * 32 + "/diff?key=project", headers={"X-Bridge-Role": "B"}).status_code == 400
        assert client.put("/api/settings", json={"role": "B"}).status_code == 200
        developer = client.get("/api/state").json()
        assert developer["repos"][0]["alias"] == "dev"
        assert developer["settings"]["share"] == str(tmp_path / "dev-share")
        assert developer["tasks"][0]["role"] == "B"
    with TestClient(create_app(tmp_path, background=False)) as client:
        assert client.get("/api/state").json()["device"] == first["device"]
    with TestClient(create_app(tmp_path / "other", background=False)) as client:
        assert client.get("/api/state").json()["device"]["id"] != first["device"]["id"]


def test_same_device_can_process_both_roles_without_mixing_paths(pair, tmp_path):
    a, b, ar, br, remote = pair
    shared = tmp_path / "handoff"
    shared.mkdir()
    service = Service(tmp_path / "both")
    key = project_id(str(remote))
    service.store.configure("B", str(shared))
    service.store.put("repo", key, {"key": key, "alias": "dev", "path": str(br), "update": "main"})
    sha = commit(br, "profile upload")
    task = service.create("upload", [{"key": key, "source": "main", "target": "main"}])
    developer_folder = service.folder(task["id"])
    Scheduler(service).tick()
    service.store.configure("A", str(shared))
    service.store.put("repo", key, {"key": key, "alias": "relay", "path": str(ar), "update": "main"})
    assert service.folder(task["id"]) != developer_folder
    Scheduler(service).tick()
    assert command(remote, "rev-parse", "main") == sha
    service.store.configure("B", str(shared))
    Scheduler(service).tick()
    assert service.store.get("task", task["id"])["items"][0]["status"] == "pushed"
    assert service.store.get("repo", key)["path"] == str(br)


def test_legacy_bundle_remains_downloadable_and_resumes(pair):
    a, b, ar, br, remote = pair
    key = project_id(str(remote))
    sha = commit(br, "legacy upload")
    task = b.create("upload", [{"key": key, "source": "main", "target": "main"}])
    shutil.copytree(b.folder(task["id"]), b.root / "requests" / task["id"])
    with b.store.connect() as db:
        db.execute("DELETE FROM records WHERE kind='settings' AND id='profiles-version'")
        db.execute("UPDATE records SET kind='repo' WHERE kind='repo:B'")
        db.execute("UPDATE records SET kind='task' WHERE kind='task:B'")
    recovered = Service(b.root)
    assert recovered.store.all("task") == []
    recovered.store.assign_legacy("B")
    assert recovered.zip(task["id"]).is_file()
    Scheduler(recovered).tick()
    Scheduler(a).tick()
    Scheduler(recovered).tick()
    assert command(remote, "rev-parse", "main") == sha
    assert recovered.store.get("task", task["id"])["items"][0]["status"] == "pushed"
