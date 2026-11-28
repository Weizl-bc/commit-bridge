"""Idempotent requests, selected commits and user-initiated recovery commands."""
import hashlib
import json
import time
import uuid
from . import job_files
from .commits import prepare, commit_prepared
from .repository import repository, busy
from ..packages import identifier


class Jobs:
    def __init__(self, center):
        self.center = center

    def kind(self, role=None):
        namespace = "portal:" if self.center.portal_channel else ""
        return "center-job:" + namespace + (role or self.center.role)

    def all(self):
        return self.center.store.all(self.kind())

    def get(self, task_id):
        job = self.center.store.get(self.kind(), identifier(task_id))
        if not job:
            raise ValueError("任务不存在于当前电脑的角色配置")
        return job

    def active(self, project_id):
        return any(job["projectId"] == project_id and job["status"] in
                   ("preparing", "waiting", "running", "received", "blocked", "cancel_requested") for job in self.all())

    def running(self, project_id):
        return any(job["projectId"] == project_id and job["status"] in ("preparing", "running") for job in self.all())

    def running_any(self):
        return any(job["status"] in ("preparing", "running") for job in self.all())

    def request(self, payload):
        center = self.center
        if center.role != "B":
            raise ValueError("请在开发端发起同步和获取更新")
        request_id = identifier(payload["requestId"])
        fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        requests = "center-request:portal:B" if center.portal_channel else "center-request:B"
        previous = center.store.get(requests, request_id)
        if previous:
            if previous["fingerprint"] != fingerprint:
                raise ValueError("请求编号已用于其他操作，请重新确认提交内容")
            return self.get(previous["id"])
        relay_device = None
        if center.portal_channel:
            relays = [device for device in center.peers if device["role"] == "A"]
            if len(relays) != 1:
                raise ValueError("请在已连接的电脑中保留一个中转端，再发起任务")
            relay_device = relays[0]["id"]
        project = center.catalog.get(payload["projectId"])
        if self.active(project["id"]):
            raise ValueError("此项目已有待完成任务，请先继续或取消原任务")
        binding = center.catalog.binding(project["id"])
        if not binding:
            raise ValueError("请先绑定开发端本机仓库路径")
        git, _ = repository(binding["path"], project["remote"])
        if git.current() != project["branch"] and not payload.get("checkout"):
            raise ValueError("本机分支与统一同步分支不一致，请先对齐本机分支")
        if payload["type"] not in ("sync", "fetch"):
            raise ValueError("不支持的任务类型")
        task_id = uuid.uuid4().hex
        job = {"id": task_id, "projectId": project["id"], "projectName": project["name"], "key": project["key"],
               "type": payload["type"], "branch": project["branch"], "projectRevision": project["revision"],
               "owner": center.device()["id"], "created": time.time(), "updated": time.time(),
               "status": "preparing", "step": 0, "logs": [], "sha": "", "reason": "", "error": "", "result": "",
               "checkout": bool(payload.get("checkout")), "bindingPath": binding["path"],
               "files": payload.get("files", []), "commitMessage": payload.get("message", "").strip(),
               "note": payload.get("note", "").strip(), "commandCounter": 0}
        if relay_device:
            job["relayDevice"] = relay_device
        if job["type"] == "sync":
            if busy(git):
                raise ValueError("开发端正在合并或变基，请先完成当前 Git 操作")
            job["sha"] = git.head(project["branch"])
            if job["files"]:
                if not job["commitMessage"]:
                    raise ValueError("请填写新提交的说明")
                index = center.root / "center" / (task_id + ".index")
                index.parent.mkdir(parents=True, exist_ok=True)
                job["prepared"] = prepare(git, job["files"], index)
        job_files.event(job, "已确认项目与分支，本次任务使用独立编号恢复")
        center.store.put_many([(self.kind("B"), task_id, job),
                               (requests, request_id, {"id": task_id, "fingerprint": fingerprint})])
        return job

    def prepare(self, job):
        center = self.center
        document = center.catalog.get(job["projectId"])
        git, _ = repository(job["bindingPath"], document["remote"])
        if git.current() != job["branch"] and not job["checkout"]:
            raise ValueError("本机分支已变更，请切回任务分支后重试")
        if job.get("prepared"):
            job["sha"] = commit_prepared(git, job, center.root / "center" / (job["id"] + ".index"))
            job_files.event(job, "已在开发端创建提交：" + job["commitMessage"])
            job.pop("prepared")
            job_files.save(center, job)
        if job["type"] == "sync":
            destination = job_files.folder(center, job["id"]) / "bundles" / (job["id"] + ".bundle")
            destination.parent.mkdir(parents=True, exist_ok=True)
            git.export(job["sha"], "refs/git-transfer/export/" + job["id"], destination)
            job_files.event(job, "已封存开发端提交 " + job["sha"][:12])
        job["status"] = "waiting"
        job_files.save(center, job)
        job_files.packet(center, job)

    def command(self, job, kind):
        job["commandCounter"] = job.get("commandCounter", 0) + 1
        job["command"] = {"id": job["id"], "author": job["owner"], "counter": job["commandCounter"], "kind": kind}
        if kind == "ack":
            job["command"]["receipt"] = {key: job.get(key) for key in ("status", "step", "result", "error", "reason", "logs")}
        job_files.save(self.center, job)

    def retry(self, task_id):
        job = self.get(task_id)
        if job["status"] not in ("failed", "blocked"):
            raise ValueError("这个任务无需重试")
        if self.center.role == "B" and job.get("received"):
            from .reconcile import apply_result
            apply_result(self.center, job)
        elif self.center.role == "B":
            if job.get("preparationFailed"):
                job.update(status="preparing", error="", preparationFailed=False)
            else:
                self.command(job, "retry")
                job.update(status="waiting", error="")
        else:
            if job["type"] == "fetch" and job["step"] >= 2:
                raise ValueError("请在开发端处理本地更新并重新检查")
            job.update(status="running", error="", reason="")
        job_files.event(job, "请求继续原任务，沿用已封存的提交与执行步骤")
        job_files.save(self.center, job)
        return job

    def cancel(self, task_id):
        job = self.get(task_id)
        if self.center.role != "B" or job["status"] not in ("waiting", "blocked", "failed"):
            raise ValueError("只能由开发端取消等待、待处理或失败的任务")
        if not (job_files.folder(self.center, task_id) / "manifest.json").exists():
            job.update(status="cancelled", error="", result="任务尚未交接，已取消；本机已有 Git 提交保留")
            job_files.save(self.center, job)
            return job
        self.command(job, "cancel")
        job.update(status="cancel_requested", result="已请求取消，等待中转端确认是否已执行")
        job_files.save(self.center, job)
        return job
