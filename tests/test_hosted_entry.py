import secrets
import pytest
from fastapi.testclient import TestClient
from bridge.__main__ import app_for_mode
from bridge.portal.registry import issue_invitation, issue_pair_code
from bridge.portal.security import agent_headers


@pytest.fixture
def deployment(tmp_path, monkeypatch):
    monkeypatch.setenv("BRIDGE_DATA", str(tmp_path))
    monkeypatch.setenv("BRIDGE_PUBLIC_ORIGIN", "http://bridge.example.test:8412")
    for name in ("BRIDGE_MODE", "BRIDGE_ENROLLMENT_KEY", "BRIDGE_ALLOW_HTTP"):
        monkeypatch.delenv(name, raising=False)
    return "http://bridge.example.test:8412"


def test_default_entry_requires_device_pairing(deployment, monkeypatch):
    monkeypatch.setenv("BRIDGE_ALLOW_HTTP", "1")
    app = app_for_mode()
    with TestClient(app, base_url=deployment) as browser:
        store = app.state.workspace.store
        assert browser.get("/api/health").json()["mode"] == "portal"
        assert browser.get("/api/portal/session").json()["device"] is None
        assert browser.get("/api/center/state").status_code == 401
        assert browser.put("/api/center/settings", json={"role": "B"}).status_code == 401
        assert browser.put("/api/settings", json={"role": "B"}).status_code == 404
        host = store.get("portal-config", "host")
        code = issue_pair_code(store, host)
        assert browser.post("/api/portal/pair", json={"code": code}).status_code == 409
        assert browser.post("/api/portal/pair", json={"code": code, "role": "A"}).status_code == 200
        state = browser.get("/api/center/state", headers={"X-Bridge-Expected-Device": host}).json()
        assert (state["device"]["id"], state["settings"]["role"]) == (host, "A")
        invite = issue_invitation(store)

        def enroll(device, token, key):
            headers = {**agent_headers(device, token), "X-Bridge-Enrollment-Key": key}
            return browser.post("/api/portal/agent/enroll", headers=headers,
                                json={"id": device, "name": "Developer", "system": "Windows"}).status_code

        dev, token = secrets.token_hex(16), secrets.token_urlsafe(32)
        assert enroll(dev, token, "") == 403
        assert enroll(dev, token, invite) == 200
        assert enroll(dev, token, invite) == 200
        assert enroll(secrets.token_hex(16), secrets.token_urlsafe(32), invite) == 403
        assert enroll(host, token, issue_invitation(store)) == 409


def test_public_http_setup_does_not_accept_pairing_credentials(deployment):
    with TestClient(app_for_mode(), base_url=deployment) as browser:
        assert browser.get("/api/portal/session").json()["requiresHttps"]
        assert browser.put("/api/center/settings").status_code == 403
        assert browser.post("/api/portal/agent/enroll").status_code == 403
        assert browser.post("/api/portal/pair").status_code == 403


def test_explicit_local_mode_has_no_remote_management(deployment, monkeypatch):
    monkeypatch.setenv("BRIDGE_MODE", "local")
    with TestClient(app_for_mode(), base_url=deployment) as browser:
        assert browser.get("/api/portal/session").json()["mode"] == "local-only"
        assert browser.get("/api/directories").status_code == 403
        assert browser.put("/api/settings", json={"role": "A"}).status_code == 403
        assert browser.put("/api/center/settings", json={"role": "A"}).status_code == 403
        assert browser.get("/api/center/state", headers={"Host": "localhost"}).status_code == 403
        assert browser.get("/api/center/state", headers={"Host": "testserver"}).json()["settings"]["role"] == "B"
