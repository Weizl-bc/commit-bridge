import asyncio
import secrets
import threading
import time
from contextlib import contextmanager
import httpx
from bridge.portal.agent import run_agent
from bridge.portal.app import create_portal
from bridge.portal.mailbox import PortalMailbox
from bridge.portal.registry import COOKIE, issue_pair_code
from bridge.store import Store
from test_center_api import http_server
from test_workflow import pair


def wait_for(read, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = read()
        if result:
            return result
        time.sleep(.1)
    raise AssertionError("Hosted device did not become ready")


@contextmanager
def agent(root, url, key):
    loop = asyncio.new_event_loop()
    task = loop.create_task(run_agent(root, url, key, announce_code=False))
    errors = []

    def run():
        try:
            loop.run_until_complete(task)
        except asyncio.CancelledError:
            pass
        except Exception as error:
            errors.append(error)
        finally:
            loop.close()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    try:
        store = Store(root)
        wait_for(lambda: store.get("portal-agent", "connection", {}).get("registered"))
        yield store.get("settings", "device-id")
    finally:
        if thread.is_alive():
            loop.call_soon_threadsafe(task.cancel)
            thread.join(15)
        assert not errors and not thread.is_alive(), errors


def pair_browser(browser, store, device, role):
    code = issue_pair_code(store, device)
    wrong_role = "B" if role == "A" else "A"
    assert browser.post("/api/portal/pair", json={"code": code, "role": wrong_role}).status_code == 400
    response = browser.post("/api/portal/pair", json={"code": code, "role": role})
    assert response.status_code == 200, response.text
    assert "HttpOnly" in response.headers["set-cookie"]
    browser.headers["X-Bridge-Expected-Device"] = device
    wait_for(lambda: browser.get("/api/portal/session").json()["online"])
    return code


def test_shared_page_changes_only_the_paired_computer(pair):
    relay, developer, relay_repo, dev_repo, _ = pair
    key = secrets.token_urlsafe(32)
    # Reproduce a previous shared browser switching the deployment to developer.
    relay.store.configure("B", "")
    developer.store.configure("A", "")
    app = create_portal(relay.root, key, public_origin="")
    with http_server(app) as url, agent(developer.root, url, key) as device:
        with httpx.Client(base_url=url, timeout=25) as host, httpx.Client(base_url=url, timeout=25) as dev:
            assert host.get("/api/center/state").status_code == 401
            assert host.get("/api/directories").status_code == 401
            assert host.get("/api/portal/link/records/devices").status_code == 401
            assert host.get("/api/portal/session").json()["device"] is None
            host_device = app.state.workspace.device()["id"]
            pair_browser(host, relay.store, host_device, "A")
            code = pair_browser(dev, relay.store, device, "B")
            with httpx.Client(base_url=url, timeout=5) as other:
                assert other.post("/api/portal/pair", json={"code": code, "role": "B"}).status_code == 400

            def ready(browser, role):
                state = browser.get("/api/center/state").json()
                if state["settings"]["role"] == role and state["projects"][0]["bindings"][role]:
                    return state
                return None

            before = wait_for(lambda: ready(dev, "B"))
            assert before["device"]["id"] == device
            assert before["projects"][0]["bindings"]["B"]["path"] == str(dev_repo.resolve())
            relay_before = wait_for(lambda: ready(host, "A"))
            assert relay_before["device"]["id"] == host_device
            data = {"role": "B", "deviceName": "New developer name", "mode": "portal"}
            assert host.put("/api/center/settings", json=data).status_code == 409
            assert dev.put("/api/center/settings", json={**data, "role": "A"}).status_code == 409
            assert dev.put("/api/center/settings", json=data).status_code == 200
            assert ready(dev, "B")["device"]["name"] == "New developer name"
            assert ready(dev, "B")["projects"][0]["bindings"]["B"]["path"] == str(dev_repo.resolve())
            after = ready(host, "A")
            assert after["device"] == relay_before["device"]
            assert after["projects"][0]["bindings"]["A"]["path"] == str(relay_repo.resolve())
            cookie = dev.cookies.get(COOKIE)
            headers = {"X-Bridge-Expected-Device": host_device}
            assert dev.put("/api/center/settings", headers=headers, json=data).status_code == 409
            assert dev.delete("/api/portal/session").status_code == 200
            assert dev.get("/api/center/state", headers={"Cookie": f"{COOKIE}={cookie}"}).status_code == 401
            assert ready(host, "A")["device"]["id"] == host_device


def test_old_device_heartbeat_cannot_replace_the_relay(tmp_path):
    from bridge.center.mailbox import Mailbox
    host, dev = secrets.token_hex(16), secrets.token_hex(16)
    Mailbox(tmp_path).put_record("devices", dev, {"id": dev, "role": "A"})
    mailbox = PortalMailbox(tmp_path, host)
    mailbox.put_record("devices", host, {"id": host, "role": "A"})
    assert mailbox.records("devices") == [{"id": host, "role": "A"}]
