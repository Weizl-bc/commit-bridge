import secrets
import socket
import threading
import time
from contextlib import contextmanager
import pytest
import uvicorn
from fastapi.testclient import TestClient
from bridge.api import create_app
from bridge.center import settings
from bridge.center.catalog import identity
from bridge.center.workspace import Workspace
from bridge.center.transport import HttpMailbox
from test_workflow import pair, command, commit
from test_center import pump, request


@contextmanager
def http_server(app):
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(128)
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(.05)
        assert server.started
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(10)
        listener.close()


def test_service_transport_authentication_real_push_and_fetch(pair):
    left, right, ar, br, remote = pair
    app = create_app(left.root, background=False)
    a = app.state.workspace
    b = Workspace(right, threading.RLock())
    key = settings.generate_key(a)
    settings.save(a, {"role": "A", "deviceName": "Relay QA", "mode": "service"})
    with http_server(app) as url:
        settings.save(b, {"role": "B", "deviceName": "Developer QA", "mode": "service", "peerUrl": url, "linkKey": key})
        assert b.try_sync()
        a.tick()
        b.tick()
        assert b.state()["peer"]["name"] == "Relay QA"
        assert key not in str(a.state()) and key not in str(b.state())
        with pytest.raises(ValueError, match="密钥"):
            HttpMailbox(url, secrets.token_urlsafe(36), right.root).records("devices")
        sha = commit(br, "real HTTP upload")
        job = request(b, identity(str(remote)))
        pump(a, b)
        assert b.jobs.get(job["id"])["status"] == "completed"
        assert command(remote, "rev-parse", "main") == command(ar, "rev-parse", "HEAD") == sha
        assert (ar / "code.txt").read_text() == "real HTTP upload"
        sha = commit(ar, "real HTTP fetch")
        command(ar, "push", "origin", "main")
        fetched = request(b, identity(str(remote)), "fetch")
        pump(a, b)
        assert b.jobs.get(fetched["id"])["status"] == "completed"
        assert command(br, "rev-parse", "HEAD") == sha


def test_center_api_role_guards_path_branch_and_private_settings(pair, tmp_path):
    _, _, ar, br, remote = pair
    app = create_app(tmp_path / "api", background=False)
    with TestClient(app) as client:
        headers = {"X-Bridge-Role": "B"}
        payload = {"name": "Real repository", "remote": str(remote), "branch": "main", "path": str(br)}
        project = client.post("/api/center/projects", json=payload, headers=headers)
        assert project.status_code == 200, project.text
        key = project.json()["id"]
        assert client.post("/api/center/branches", json={"projectId": key}, headers=headers).json()["options"][0]["name"] == "main"
        assert client.put(f"/api/center/projects/{key}/branch", json={"branch": "absent", "revision": project.json()["revision"]}, headers=headers).status_code == 400
        assert client.post(f"/api/center/projects/{key}/bind", json={"path": str(tmp_path)}, headers=headers).status_code == 400
        assert client.put("/api/center/settings", json={"role": "A", "mode": "shared", "deviceName": "Relay", "share": str(tmp_path)}, headers=headers).status_code == 200
        state = client.get("/api/center/state").json()
        assert state["projects"][0]["bindings"]["A"] is None
        assert client.post(f"/api/center/projects/{key}/bind", json={"path": str(ar)}, headers=headers).status_code == 400
        assert client.post(f"/api/center/projects/{key}/bind", json={"path": str(ar)}, headers={"X-Bridge-Role": "A"}).status_code == 200
        assert client.put("/api/center/settings", json={"role": "B", "deviceName": "Developer", "mode": "shared", "share": str(tmp_path)}, headers={"X-Bridge-Role": "A"}).status_code == 200
        state = client.get("/api/center/state").json()
        assert state["projects"][0]["bindings"]["B"]["path"] == str(br.resolve())
        assert app.state.workspace.catalog.binding(key, "A")["path"] == str(ar.resolve())


def test_link_api_rejects_unauthenticated_or_wrong_mode_requests(tmp_path):
    app = create_app(tmp_path, background=False)
    with TestClient(app) as client:
        assert client.get("/api/link/records/devices").status_code == 403
        key = client.post("/api/center/link-key").json()["key"]
        assert client.get("/api/link/records/devices", headers={"X-Bridge-Link-Key": key}).status_code == 403
        client.put("/api/center/settings", json={"role": "A", "deviceName": "Relay", "mode": "service"})
        headers = {"X-Bridge-Link-Key": key, "Host": "relay.example:8765"}
        assert client.get("/api/link/records/devices", headers=headers).status_code == 200
        assert client.get("/api/center/state", headers=headers).status_code == 403
        assert client.get("/api/link/records/private", headers=headers).status_code == 400
        assert client.put("/api/link/records/devices/invalid", headers=headers, json={}).status_code == 400
        assert client.put("/api/link/records/devices/" + "a" * 32, headers=headers, content=b"x" * (2 * 1024 * 1024 + 1)).status_code == 400
