import io
import zipfile
from fastapi.testclient import TestClient
from bridge.api import create_app
from bridge.git import project_id
from test_workflow import pair


def test_api_configuration_and_origin(tmp_path):
    app = create_app(tmp_path / "data", background=False)
    with TestClient(app) as client:
        assert client.get("/api/health").json()["ok"]
        assert client.get("/api/state").json()["settings"]["role"] == "B"
        assert client.put("/api/settings", json={"role": "Q"}).status_code == 400
        assert client.put("/api/settings", json={"role": "A", "share": "relative"}).status_code == 400
        assert client.put("/api/settings", json={"role": "A", "share": str(tmp_path)}).status_code == 200
        assert client.post("/api/check-share", json={"share": str(tmp_path)}).json()["ok"]
        assert client.get("/api/state", headers={"Origin": "https://other.example.com"}).status_code == 403
        assert client.get("/api/state", headers={"Host": "evil.example.com"}).status_code == 403
        assert client.post("/api/tasks", json={"type": "upload", "items": []}).status_code == 400


def test_zip_path_traversal(tmp_path):
    app = create_app(tmp_path / "data", background=False)
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as package:
        package.writestr("../../bad.txt", "bad")
    payload.seek(0)
    with TestClient(app) as client:
        response = client.post("/api/import", files={"file": ("bad.zip", payload, "application/zip")})
        assert response.status_code == 400
    assert not (tmp_path / "bad.txt").exists()


def test_repo_crud_and_connection(pair, tmp_path):
    a, b, ar, br, remote = pair
    app = create_app(tmp_path / "api", background=False)
    with TestClient(app) as client:
        client.put("/api/settings", json={"role": "A"})
        repo = {"key": project_id(str(remote)), "alias": "API repo", "path": str(ar), "update": "main"}
        assert client.post("/api/repos", json={**repo, "key": "wrong.example/team/project"}).status_code == 400
        assert client.post("/api/repos", json=repo).status_code == 200
        assert client.post("/api/check-gitlab").json()["ok"]
        repo["alias"] = "Renamed"
        assert client.post("/api/repos", json={**repo, "oldKey": repo["key"]}).status_code == 200
        assert client.get("/api/state").json()["repos"][0]["alias"] == "Renamed"
        assert client.delete("/api/repos", params={"key": repo["key"]}).status_code == 200
        assert not client.get("/api/state").json()["repos"]
        assert client.post("/api/repos", json={}).status_code == 422
        assert client.post("/api/import", files={"file": ("bad.zip", b"bad")}).status_code == 400


def test_explicit_public_origin(monkeypatch, tmp_path):
    monkeypatch.setenv("BRIDGE_PUBLIC_ORIGIN", "http://public.example.com:8412")
    with TestClient(create_app(tmp_path, background=False)) as client:
        headers = {"Host": "public.example.com:8412", "Origin": "http://public.example.com:8412"}
        assert client.get("/api/health", headers=headers).status_code == 200
        assert client.get("/api/state", headers={**headers, "Origin": "https://other.example.com"}).status_code == 403
        assert client.get("/api/health", headers={"Host": "public.example.com:9999"}).status_code == 403
        assert client.get("/api/health").status_code == 200
