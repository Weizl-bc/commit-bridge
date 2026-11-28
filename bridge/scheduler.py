"""One scheduler per service process; all Git writes share its lock."""
import json
import shutil
import threading
import time
from .packages import publish, validate, write_json


class Scheduler:
    def __init__(self, service):
        self.service = service
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.thread = None
        self.error = ""
        self.workspace = None

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.thread = threading.Thread(target=self.run, name="bridge-scheduler", daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=125)

    def run(self):
        while not self.stop_event.is_set():
            try:
                with self.lock:
                    if self.workspace:
                        self.workspace.tick()
                    if not self.workspace or not self.workspace.portal_channel:
                        self.tick()
                self.error = ""
            except Exception as error:
                from .git import redact
                self.error = redact(error)
            self.stop_event.wait(2)

    def tick(self):
        service = self.service
        settings = service.store.settings()
        if not settings["share"]:
            return
        from pathlib import Path
        share = Path(settings["share"])
        if not share.is_dir():
            raise ValueError("共享目录不可用，等待恢复")
        if settings["role"] == "A":
            write_json(share / "status" / "a.json", {"time": time.time()})
            for ready in (share / "requests").glob("*/READY"):
                source = ready.parent
                request = validate(source)
                known = service.store.get("task", request["id"])
                folder = service.folder(request["id"])
                if not known:
                    shutil.copytree(source, folder, dirs_exist_ok=True)
                    known = request
                service.process(known, folder, "A")
                destination = share / "results" / known["id"]
                if not destination.exists():
                    publish(folder, destination)
        else:
            for task in service.store.all("task"):
                if task.get("manual"):
                    continue
                if any(item["status"] in ("waiting", "running") for item in task["items"]):
                    publish(service.folder(task["id"]), share / "requests" / task["id"])
                result = share / "results" / task["id"]
                if not (result / "READY").exists():
                    continue
                published = (result / "READY").read_bytes()
                response = validate(result)
                if response.get("revision") == task.get("remoteRevision"):
                    continue
                response["remoteRevision"] = response.get("revision")
                if response["id"] != task["id"] or response["type"] != task["type"]:
                    raise ValueError("回执与任务不一致")
                if task["type"] == "update":
                    folder = service.folder(task["id"], True)
                    shutil.copytree(result, folder, dirs_exist_ok=True)
                    response = validate(folder)
                    response["remoteRevision"] = response.get("revision")
                    if (result / "READY").read_bytes() != published:
                        continue
                    for item in response["items"]:
                        if item["status"] == "received":
                            item["status"] = "waiting"
                    service.store.put("task", response["id"], response)
                    service.process(response, folder, "B")
                else:
                    if (result / "READY").read_bytes() != published:
                        continue
                    service.store.put("task", response["id"], response)
