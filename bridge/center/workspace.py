"""One repository-center coordinator per locked service instance."""
import threading
import time
from .catalog import Catalog
from .jobs import Jobs
from . import exchange, inspection, settings
from .transport import channel
from ..git import redact


class Workspace:
    def __init__(self, service, lock):
        self.store, self.root, self.lock = service.store, service.root, lock
        settings.migrate_key(self)
        self.local = {}
        self.local_role = None
        self.local_snapshot = (None, {})
        self.peer = None
        self.peers = []
        self.error = ""
        self.last_inspect = self.last_announce = 0
        self.worker_running = False
        self.channel = None
        self.portal_channel = None
        self.jobs = Jobs(self)
        self.catalog = Catalog(self)
        self.catalog.migrate()
        self.pulse_stop = threading.Event()
        self.pulse_thread = None

    @property
    def role(self):
        return self.store.settings()["role"]

    def config(self):
        return settings.config(self)

    def secret(self):
        return settings.secret(self)

    def device(self):
        return inspection.device(self)

    def attach_portal(self, mailbox, role):
        if self.role != role:
            self.store.configure(role, self.store.role_profiles()[role]["share"])
        self.catalog.migrate_portal_bindings()
        self.portal_channel = mailbox

    def inspect_local(self, force=False, network=False):
        inspection.inspect_local(self, force, network)

    def announce(self, force=False):
        if not force and time.time() - self.last_announce < 3:
            return
        mailbox = channel(self)
        mailbox.put_record("devices", self.device()["id"], inspection.status(self))
        self.last_announce = time.time()

    def try_sync(self):
        try:
            self.channel = channel(self)
            self.catalog.sync(self.channel)
            self.peers = inspection.other_devices(self, self.channel.records("devices"))
            peer = inspection.peer(self, self.peers)
            self.peer = {**peer, "online": time.time() - peer["seen"] < 20} if peer else None
            self.announce(force=True)
            self.error = ""
            return True
        except Exception as error:
            self.error = redact(error)
            return False

    def tick(self):
        self.catalog.migrate()
        self.inspect_local()
        if not self.try_sync():
            # Freeze committed content locally even while the other computer is offline.
            for job in self.jobs.all():
                if self.role == "B" and job["status"] == "preparing":
                    try:
                        self.jobs.prepare(job)
                    except Exception as error:
                        from .job_files import save, event
                        job.update(status="failed", reason="preparation", preparationFailed=True, error=redact(error))
                        event(job, job["error"])
                        save(self, job)
            return
        try:
            if self.role == "A":
                exchange.relay(self)
            else:
                exchange.developer(self)
        except Exception as error:
            self.error = redact(error)
            raise
        self.last_inspect = 0 if any(job["status"] in ("running", "completed") and
                                   time.time() - job.get("updated", 0) < 3 for job in self.jobs.all()) else self.last_inspect

    def state(self):
        revision = self.store.get("settings", "profile-revision", 0)
        local_settings = self.store.settings()
        role = local_settings["role"]
        config = settings.config(self, role)
        cache_role, cache = self.local_snapshot
        projects = []
        peer = self.peer
        if peer and peer["role"] == role and not self.portal_channel:
            peer = None
        if peer:
            peer = {**peer, "online": time.time() - peer.get("seen", 0) < 20}
        for project in self.catalog.all():
            bindings = {"A": None, "B": None}
            if self.portal_channel or cache_role == role:
                bindings[role] = cache.get(project["id"])
            if peer and peer["role"] != role:
                bindings[peer["role"]] = peer.get("bindings", {}).get(project["id"])
            projects.append({**project, "bindings": bindings})
        portal = {}
        if self.portal_channel:
            portal = {"relayCount": int(role == "A") + sum(item["role"] == "A" for item in self.peers),
                      "connectedDevices": [{"id": item["id"], "name": item["name"], "role": item["role"],
                                            "online": time.time() - item["seen"] < 20} for item in self.peers]}
        return {**portal, "device": self.device(), "settings": {**config, **local_settings,
                "deviceName": self.device()["name"], "hasLinkKey": bool(self.secret())},
                "profiles": {role: {**settings.config(self, role), **self.store.role_profiles()[role],
                                    "hasLinkKey": bool(settings.secret(self, role))} for role in ("A", "B")},
                "configRevision": revision, "projects": projects,
                "tasks": self.store.all(self.jobs.kind(role)), "peer": peer, "channelAvailable": bool(self.channel and not self.error),
                "channelError": self.error, "workerRunning": self.worker_running, "legacy": self.store.legacy(),
                "legacyTaskCount": len(self.store.all("task"))}

    def start(self):
        self.worker_running = True
        self.pulse_stop.clear()
        def pulse():
            while not self.pulse_stop.is_set():
                try:
                    self.announce()
                except Exception:
                    pass
                self.pulse_stop.wait(3)
        self.pulse_thread = threading.Thread(target=pulse, name="bridge-heartbeat", daemon=True)
        self.pulse_thread.start()

    def stop(self):
        self.worker_running = False
        self.pulse_stop.set()
        if self.pulse_thread:
            self.pulse_thread.join(timeout=35)
