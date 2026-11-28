"""Durable handoff workflow, serialized by the application scheduler."""
import json
import shutil
import time
import uuid
import tempfile
import zipfile
from pathlib import Path
from .git import Git, redact
from .operations import incoming, process_item
from .packages import archive, digest, extract, identifier, publish, validate, write_json
from .repos import inspect
from .store import Store


class Service:
    def __init__(self, root):
        self.store = Store(root)
        self.root = self.store.root

    def folder(self, task_id, result=False):
        identifier(task_id)
        role = self.store.settings()["role"]
        base = self.root if self.store.get("legacy-storage", role + ":" + task_id) else self.root / "profiles" / role
        return base / ("results" if result else "requests") / task_id

    def create(self, kind, selections, manual=False):
        role = self.store.settings()["role"]
        if kind not in ("upload", "update") or not selections:
            raise ValueError("请选择操作和至少一个仓库")
        if role == "A" and not (manual and kind == "update"):
            raise ValueError("中转端 仅生成手动更新包或接收任务")
        task = {"version": 1, "id": uuid.uuid4().hex, "type": kind, "manual": manual,
                "created": time.time(), "items": [], "log": []}
        folder = self.folder(task["id"])
        (folder / "bundles").mkdir(parents=True)
        keys = set()
        for selection in selections:
            repo = self.store.get("repo", selection["key"])
            if not repo or repo["key"] in keys:
                raise ValueError("仓库不存在或重复")
            keys.add(repo["key"])
            git = Git(repo["path"])
            target = git.branch(selection.get("target") or (git.current() if kind == "upload" else repo["update"]))
            source = git.branch(selection.get("source") or git.current()) if kind == "upload" else target
            bundle_id = uuid.uuid4().hex
            item = {"key": repo["key"], "name": repo["alias"], "source": source, "target": target,
                    "ref": "refs/git-transfer/export/" + bundle_id, "file": "bundles/" + bundle_id + ".bundle",
                    "sha": "", "status": "waiting", "error": "", "fetched": None}
            if kind == "upload":
                item["sha"] = git.head(source)
                git.export(item["sha"], item["ref"], folder / item["file"])
                item["checksum"] = digest(folder / item["file"])
            else:
                item["localSha"] = git.head(target) if role == "B" else ""
                item.pop("file")
                item.pop("ref")
            task["items"].append(item)
        self.save(task, folder)
        if role == "A":
            self.process(task, folder, "A")
        return task

    def save(self, task, folder):
        task["revision"] = time.time_ns()
        write_json(folder / "manifest.json", task)
        self.store.put("task", task["id"], task)

    def process(self, task, folder, role):
        for index, item in enumerate(task["items"]):
            if item["status"] not in ("waiting", "running"):
                continue
            item.update(status="running", error="")
            self.save(task, folder)
            try:
                if role == "A" and task["type"] == "update":
                    token = uuid.uuid5(uuid.UUID(task["id"]), str(index)).hex
                    item.update(ref="refs/git-transfer/export/" + token, file="bundles/" + token + ".bundle")
                item["status"] = process_item(self.store, task, item, index, folder, role)
            except Exception as error:
                item.update(status="failed", error=redact(error))
                if role == "A" and task["type"] == "update":
                    item.pop("file", None)
                    item.pop("ref", None)
            task["log"].append({"time": time.time(), "text": item["name"] + " · " + item["status"]})
            self.save(task, folder)

    def import_zip(self, source, confirm=False):
        with tempfile.TemporaryDirectory(dir=self.root) as temporary:
            staging = Path(temporary)
            try:
                task = extract(source, staging)
            except (OSError, zipfile.BadZipFile, KeyError, TypeError) as error:
                raise ValueError("交接 ZIP 无效或内容不完整") from error
            return self.import_folder(task, staging, confirm)

    def import_folder(self, task, staging, confirm):
        role = self.store.settings()["role"]
        expected = "upload" if role == "A" else "update"
        if task["type"] != expected:
            raise ValueError("交接包方向与本机角色不一致")
        if not confirm:
            return task
        if self.store.get("task", task["id"]):
            return self.store.get("task", task["id"])
        folder = self.folder(task["id"], role == "B")
        folder.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(staging, folder, dirs_exist_ok=True)
        task["manual"] = True
        for item in task["items"]:
            item["status"] = "waiting"
        self.save(task, folder)
        self.process(task, folder, role)
        return task

    def zip(self, task_id):
        task = self.store.get("task", identifier(task_id))
        if not task:
            raise ValueError("任务不存在")
        folder = self.folder(task_id, self.store.settings()["role"] == "B" and task["type"] == "update")
        target = self.root / (self.store.settings()["role"] + "-" + task_id + ".zip")
        archive(folder, target)
        return target

    def retry(self, task_id, key, target=None):
        task = self.store.get("task", identifier(task_id))
        if not task:
            raise ValueError("任务不存在")
        role = self.store.settings()["role"]
        if role == "B" and task["type"] == "upload":
            raise ValueError("请在中转端 上重试上传或核验远端")
        item = next((row for row in task["items"] if row["key"] == key), None)
        if item is None:
            raise ValueError("任务仓库不存在")
        if role == "B" and not item.get("file"):
            raise ValueError("中转端尚未生成更新包，请先在中转端 重试获取")
        if target:
            if role != "A" or task["type"] != "upload":
                raise ValueError("该任务不支持修改推送分支")
            item["target"] = Git(self.store.get("repo", key)["path"]).branch(target)
        folder = self.folder(task_id, role == "B" and task["type"] == "update")
        item["status"] = "waiting"
        self.save(task, folder)
        self.process(task, folder, role)
        share = self.store.settings()["share"]
        if role == "A" and not task.get("manual") and share:
            publish(folder, Path(share) / "results" / task_id, replace=True)
        return task

    def diff(self, task_id, key):
        task = self.store.get("task", identifier(task_id))
        index, item = next((i, row) for i, row in enumerate(task["items"]) if row["key"] == key)
        git = Git(self.store.get("repo", key)["path"])
        local = git.head(item["target"])
        return {"local": local, "remote": item["sha"],
                "commits": git.run("log", "--left-right", "--oneline", "-50", local + "..." + item["sha"]),
                "diff": git.run("diff", "--no-ext-diff", "--no-textconv", "--stat", local, item["sha"]),
                "patch": git.run("diff", "--no-ext-diff", "--no-textconv", "--unified=3", local, item["sha"])[:200000]}
