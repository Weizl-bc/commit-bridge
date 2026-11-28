"""Identity belongs to the service machine and persists per data directory."""
import platform
import socket
import uuid


def describe(store):
    device_id = store.get("settings", "device-id")
    if not device_id:
        device_id = uuid.uuid4().hex
        store.put("settings", "device-id", device_id)
    system = platform.system()
    return {"id": device_id, "name": socket.gethostname(), "system": "macOS" if system == "Darwin" else system}
