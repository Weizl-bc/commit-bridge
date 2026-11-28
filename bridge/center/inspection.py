"""Cached real Git state and peer-visible, credential-free device heartbeats."""
import time
from .repository import repository, snapshot
from ..device import describe
from ..git import redact


def device(center):
    identity = describe(center.store)
    return {**identity, "hostname": identity["name"],
            "name": center.store.get("center-private", "device-name", "") or identity["name"]}


def inspect_local(center, force=False, network=False):
    now, role = time.time(), center.role
    if not force and now - center.last_inspect < 6:
        return
    result = {}
    for project in center.catalog.all():
        binding = center.catalog.binding(project["id"])
        if not binding:
            continue
        try:
            info = snapshot(binding["path"], project["remote"], role == "A")
            git, _ = repository(binding["path"], project["remote"], role == "A")
            info["heads"] = dict(line.split(" ", 1)[::-1] for line in
                git.run("for-each-ref", "--format=%(objectname) %(refname:strip=2)", "refs/heads").splitlines())
            old = center.local.get(project["id"], {})
            info["remoteHeads"] = old.get("remoteHeads", {})
            info["remoteChecked"] = old.get("remoteChecked", 0)
            info["remoteError"] = old.get("remoteError", "")
            if role == "A" and (network or now - info["remoteChecked"] > 40):
                try:
                    lines = git.run("ls-remote", "--heads", "origin").splitlines()
                    info["remoteHeads"] = {line.split("refs/heads/", 1)[1]: line.split()[0] for line in lines}
                    info["remoteChecked"] = time.time()
                    info["remoteError"] = ""
                    info["branches"]["remote"] = list(info["remoteHeads"])
                except ValueError as error:
                    info["remoteError"] = redact(error)
            result[project["id"]] = info
        except Exception as error:
            result[project["id"]] = {"path": binding["path"], "error": redact(error), "branch": "", "sha": "",
                                     "dirty": [], "branches": {"local": [], "remote": []}, "remoteHeads": {}}
    center.local = result
    center.local_role = role
    center.local_snapshot = (role, result)
    center.last_inspect = time.time()


def status(center):
    role = center.role
    cache_role, cache = center.local_snapshot
    return {**device(center), "role": role, "seen": time.time(),
            "bindings": cache if center.portal_channel or cache_role == role else {},
            "publicUrl": center.config()["publicUrl"], "workerRunning": center.worker_running,
            "activeJobs": [job["id"] for job in center.jobs.all() if job["status"] in
                           ("preparing", "waiting", "running", "blocked", "cancel_requested")]}


def other_devices(center, records):
    own = center.device()["id"]
    return [record for record in records if isinstance(record, dict) and record.get("id") != own
               and record.get("role") in ("A", "B") and isinstance(record.get("id"), str)
               and type(record.get("seen")) in (int, float) and isinstance(record.get("bindings"), dict)]


def peer(center, devices):
    choices = [device for device in devices if device["role"] != center.role]
    if center.portal_channel:
        choices = choices or devices
        if choices:
            # Keep the shown developer stable even when several heartbeats arrive.
            return min(choices, key=lambda record: (time.time() - record["seen"] >= 20, record["id"]))
    if not choices:
        return None
    selected = max(choices, key=lambda record: record.get("seen", 0))
    return {**selected, "online": time.time() - selected.get("seen", 0) < 20}
