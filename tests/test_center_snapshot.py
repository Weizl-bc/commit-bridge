import threading
from bridge.center.workspace import Workspace
from bridge.center.catalog import identity
from bridge.center.inspection import status
from test_workflow import pair


def test_connection_keys_are_independent_for_each_local_role(tmp_path):
    import secrets
    from bridge.api import create_app
    from bridge.center import settings
    center = create_app(tmp_path, background=False).state.workspace
    relay_key = settings.generate_key(center)
    developer_key = secrets.token_urlsafe(36)
    settings.save(center, {"role": "B", "deviceName": "Local", "mode": "shared", "linkKey": developer_key})
    assert settings.secret(center) == developer_key
    settings.save(center, {"role": "A", "deviceName": "Local", "mode": "service"})
    assert settings.secret(center) == relay_key
    assert settings.secret(center, "B") == developer_key
    assert relay_key not in str(center.state()) and developer_key not in str(center.state())


def test_role_transition_never_renders_or_announces_other_computer_path(pair):
    a, _, ar, br, remote = pair
    center = Workspace(a, threading.RLock())
    center.inspect_local(force=True)
    project_id = identity(str(remote))
    center.peer = {"role": "B", "id": "b" * 32, "seen": 0,
                   "bindings": {project_id: {"path": str(br)}}}
    # The settings transaction has committed, but inspection for the new role is not finished.
    center.store.configure("B", "")
    state = center.state()
    assert state["settings"]["role"] == "B"
    assert state["peer"] is None
    assert state["projects"][0]["bindings"]["B"] is None
    assert status(center)["bindings"] == {}
    center.inspect_local(force=True)
    assert state["projects"][0]["bindings"]["B"] is None
    assert str(ar) not in str(center.state()["projects"][0]["bindings"])
