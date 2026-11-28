"""Atomic, allowlisted shared-directory mailbox, also used by authenticated HTTP."""
import json
from pathlib import Path
from ..packages import identifier, publish, validate, write_json

GROUPS = {"projects", "devices", "commands"}
BUCKETS = {"requests", "results"}


class Mailbox:
    def __init__(self, root):
        self.root = Path(root)

    def records(self, group):
        if group not in GROUPS:
            raise ValueError("记录类型无效")
        result = []
        for path in (self.root / group).glob("*.json"):
            try:
                if path.stat().st_size <= 2 * 1024 * 1024:
                    result.append(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
        return result

    def put_record(self, group, key, data):
        if group not in GROUPS:
            raise ValueError("记录类型无效")
        identifier(key)
        write_json(self.root / group / (key + ".json"), data)

    def listings(self, bucket):
        if bucket not in BUCKETS:
            raise ValueError("交接方向无效")
        result = []
        for ready in (self.root / bucket).glob("*/READY"):
            identifier(ready.parent.name)
            try:
                marker = json.loads(ready.read_text(encoding="utf-8"))
                entry = {"id": ready.parent.name, "revision": marker.get("revision", 0)}
                if "relayDevice" in marker:
                    entry["relayDevice"] = marker["relayDevice"]
                result.append(entry)
            except (OSError, ValueError):
                continue
        return result

    def package(self, bucket, task_id):
        if bucket not in BUCKETS:
            raise ValueError("交接方向无效")
        folder = self.root / bucket / identifier(task_id)
        if not (folder / "READY").exists():
            raise ValueError("任务尚未发布")
        validate(folder)
        return folder

    def send(self, bucket, source):
        if bucket not in BUCKETS:
            raise ValueError("交接方向无效")
        task_id = validate(source)["id"]
        publish(source, self.root / bucket / task_id, replace=True)

    def receive(self, bucket, task_id, destination):
        import shutil
        source = self.package(bucket, task_id)
        before = (source / "READY").read_bytes()
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source, destination, dirs_exist_ok=True)
        if not (source / "READY").exists() or (source / "READY").read_bytes() != before:
            raise ValueError("交接数据正在发布，下一轮自动重试")
        return validate(destination)
