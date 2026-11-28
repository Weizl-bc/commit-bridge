"""Replicated project definitions with role-local working-copy bindings."""
import hashlib
import time
from pathlib import Path
from .repository import repository, branches
from ..git import Git, project_id


def identity(remote):
    return hashlib.sha256(project_id(remote).encode()).hexdigest()[:32]


def version(document):
    return tuple(document.get("revision", [0, ""]))


def valid_document(document):
    try:
        if not isinstance(document, dict) or identity(document["remote"]) != document["id"]:
            return False
        revision = document["revision"]
        from ..packages import identifier
        identifier(revision[1])
        return (len(revision) == 2 and type(revision[0]) is int and revision[0] > 0
                and isinstance(document["name"], str) and 0 < len(document["name"]) <= 100
                and isinstance(document["branch"], str) and 0 < len(document["branch"]) <= 200
                and document["key"] == project_id(document["remote"])
                and isinstance(document.get("description", ""), str)
                and type(document.get("updated")) in (int, float))
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        return False


class Catalog:
    def __init__(self, center):
        self.center = center
        self.store = center.store

    def all(self):
        return [p for p in self.store.all("center-project") if not p.get("deleted")]

    def get(self, key):
        from ..packages import identifier
        document = self.store.get("center-project", identifier(key))
        if not document or document.get("deleted"):
            raise ValueError("项目不存在或已被移除")
        return document

    def binding(self, key, role=None):
        return self.store.get(self.binding_kind(role), key)

    def binding_kind(self, role=None):
        if self.center.portal_channel:
            return "center-binding:device"
        return "center-binding:" + (role or self.center.role)

    def migrate_portal_bindings(self):
        if self.store.get("center-private", "portal-bindings-migrated"):
            return
        bindings = []
        for project in self.all():
            binding = self.binding(project["id"])
            if binding:
                bindings.append(("center-binding:device", project["id"], binding))
        self.store.put_many(bindings + [("center-private", "portal-bindings-migrated", True)])

    def next_revision(self, previous):
        return [int(previous.get("revision", [0])[0]) + 1, self.center.device()["id"]]

    def save(self, payload):
        remote = payload["remote"].strip()
        key = identity(remote)
        existing = self.store.get("center-project", key)
        if payload.get("id") and payload["id"] != key:
            raise ValueError("项目地址用于匹配两端仓库，修改远端请建立新的项目记录")
        if existing and not existing.get("deleted") and not payload.get("id"):
            raise ValueError("这个 GitLab 项目已在仓库中心，请直接绑定本机路径")
        if payload.get("id") and (not existing or payload.get("revision") != existing.get("revision")):
            raise ValueError("另一端已更新项目资料，请刷新后重新编辑")
        if self.center.jobs.active(key):
            raise ValueError("请先完成或取消当前项目的任务，再修改项目资料")
        branch = Git(self.center.root).branch(payload["branch"])
        if not payload["name"].strip():
            raise ValueError("请填写项目名称")
        if payload.get("path"):
            git, _ = repository(payload["path"], remote, self.center.role == "A")
            available = branches(git)
            if branch not in available["local"] + available["remote"]:
                raise ValueError("请从这个本机仓库的已有分支中选择")
        document = {"id": key, "name": payload["name"].strip(), "remote": remote,
                    "key": project_id(remote), "branch": branch, "description": payload.get("description", "").strip(),
                    "revision": self.next_revision(existing or {}), "updated": time.time(), "deleted": False}
        self.store.put("center-project", key, document)
        if payload.get("path"):
            self.bind(key, payload["path"])
        self.center.try_sync()
        return document

    def bind(self, key, path):
        document = self.get(key)
        if self.center.jobs.running(key):
            raise ValueError("任务正在执行，请等待本次操作结束后再修改路径")
        repository(path, document["remote"], self.center.role == "A")
        self.store.put(self.binding_kind(), key, {"path": str(Path(path).resolve())})
        self.center.inspect_local(force=True)
        return self.binding(key)

    def remove(self, key, revision):
        document = self.get(key)
        if document["revision"] != revision:
            raise ValueError("项目资料已更新，请刷新后重试")
        if self.center.jobs.active(key):
            raise ValueError("请先完成或取消当前项目的任务")
        document.update(deleted=True, revision=self.next_revision(document), updated=time.time())
        self.store.put("center-project", key, document)
        self.store.delete(self.binding_kind(), key)

    def sync(self, mailbox):
        for document in mailbox.records("projects"):
            if not valid_document(document):
                continue
            local = self.store.get("center-project", document["id"], {})
            if version(document) > version(local):
                self.store.put("center-project", document["id"], document)
        for document in self.store.all("center-project"):
            mailbox.put_record("projects", document["id"], document)

    def migrate(self):
        for role in ("A", "B"):
            for repo in self.store.all("repo:" + role):
                key = hashlib.sha256(repo["key"].encode()).hexdigest()[:32]
                if self.store.get("center-migrated", role + ":" + repo["key"]):
                    continue
                try:
                    _, remote = repository(repo["path"], relay=role == "A")
                except ValueError:
                    remote = "https://" + repo["key"] + ".git"
                if not self.store.get("center-project", key):
                    self.store.put("center-project", key, {"id": key, "name": repo["alias"], "remote": remote,
                        "key": repo["key"], "branch": repo["update"], "description": "", "deleted": False,
                        "revision": [1, self.center.device()["id"]], "updated": time.time()})
                binding = {"path": repo["path"]}
                self.store.put("center-binding:" + role, key, binding)
                if self.center.portal_channel and role == self.center.role and not self.binding(key):
                    self.store.put(self.binding_kind(), key, binding)
                self.store.put("center-migrated", role + ":" + repo["key"], True)
