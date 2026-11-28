"""Local repository-center routes, sharing the service's Git mutation lock."""
from fastapi import APIRouter, Request
from . import details, settings
from .repository import repository, checkout
from .shapes import ProjectInput, BindingInput, BranchInput, DeleteInput, InspectInput, JobInput, ConfigInput
from ..git import Git


def router(center, ensure_role):
    api = APIRouter(prefix="/api/center")

    @api.get("/state")
    def state():
        return center.state()

    @api.put("/settings")
    def save_config(payload: ConfigInput, request: Request):
        with center.lock:
            ensure_role(request)
            settings.save(center, payload.model_dump())
        return center.state()

    @api.post("/link-key")
    def link_key(request: Request):
        with center.lock:
            ensure_role(request)
            return {"key": settings.generate_key(center)}

    @api.post("/check")
    def check(request: Request):
        with center.lock:
            ensure_role(request)
            center.inspect_local(force=True, network=center.role == "A")
            ok = center.try_sync()
            return {"ok": ok, "detail": "自动交接通道可用" if ok else center.error, "state": center.state()}

    @api.post("/check-config")
    def check_config(payload: ConfigInput, request: Request):
        import tempfile
        from pathlib import Path
        from .transport import HttpMailbox
        ensure_role(request)
        if payload.mode == "shared":
            share = Path(payload.share)
            if not share.is_absolute() or not share.is_dir():
                raise ValueError("请先选择存在的共享目录绝对路径")
            with tempfile.TemporaryFile(dir=share) as stream:
                stream.write(b"commit-bridge")
                stream.flush()
                stream.seek(0)
                if stream.read() != b"commit-bridge":
                    raise ValueError("共享目录读写检查失败")
            return {"detail": "共享目录读写检查通过"}
        if payload.role == "B":
            mailbox = HttpMailbox(payload.peerUrl, payload.linkKey or settings.secret(center, payload.role), center.root)
            mailbox.records("devices")
            return {"detail": "中转端服务连接与密钥认证通过"}
        if not (payload.linkKey or settings.secret(center, payload.role)):
            raise ValueError("请先生成连接密钥并保存本机设置")
        return {"detail": "本机接收端配置有效，保存后可由开发端发起连接"}

    @api.post("/branches")
    def branches(payload: InspectInput, request: Request):
        with center.lock:
            ensure_role(request)
            return details.branch_list(center, payload.model_dump())

    @api.post("/projects")
    def create(payload: ProjectInput, request: Request):
        with center.lock:
            ensure_role(request)
            return center.catalog.save(payload.model_dump())

    @api.post("/projects/{project_id}/bind")
    def bind(project_id: str, payload: BindingInput, request: Request):
        with center.lock:
            ensure_role(request)
            result = center.catalog.bind(project_id, payload.path)
            center.try_sync()
            return result

    @api.put("/projects/{project_id}/branch")
    def branch(project_id: str, payload: BranchInput, request: Request):
        with center.lock:
            ensure_role(request)
            project = center.catalog.get(project_id)
            options = details.branch_list(center, {"projectId": project_id})
            if payload.branch not in [row["name"] for row in options["options"]]:
                raise ValueError("请从已读取的现有分支中选择")
            return center.catalog.save({**project, "branch": payload.branch, "revision": payload.revision})

    @api.post("/projects/{project_id}/checkout")
    def align(project_id: str, payload: InspectInput, request: Request):
        with center.lock:
            ensure_role(request)
            project = center.catalog.get(project_id)
            binding = center.catalog.binding(project_id)
            if not binding:
                raise ValueError("请先绑定当前电脑的仓库路径")
            git, _ = repository(binding["path"], project["remote"], center.role == "A")
            if not checkout(git, project["branch"]):
                if center.role == "A":
                    ref = "refs/remotes/origin/" + project["branch"]
                    git.fetch(project["branch"], ref)
                    checkout(git, project["branch"])
                else:
                    import uuid
                    from . import job_files
                    pending = next((job for job in center.jobs.all() if job["projectId"] == project_id
                                    and job["branch"] == project["branch"] and job.get("received")
                                    and job["status"] in ("blocked", "failed")), None)
                    if pending:
                        pending["checkout"] = True
                        job_files.save(center, pending)
                        return {"task": center.jobs.retry(pending["id"])}
                    job = center.jobs.request({"requestId": uuid.uuid4().hex, "projectId": project_id,
                                               "type": "fetch", "checkout": True})
                    return {"task": job}
            center.inspect_local(force=True)
            center.try_sync()
            return {"ok": True}

    @api.delete("/projects/{project_id}")
    def remove(project_id: str, payload: DeleteInput, request: Request):
        with center.lock:
            ensure_role(request)
            center.catalog.remove(project_id, payload.revision)
            center.try_sync()
        return {"ok": True}

    @api.get("/projects/{project_id}/changes")
    def changes(project_id: str, request: Request):
        with center.lock:
            ensure_role(request)
            return details.local_changes(center, project_id)

    @api.post("/tasks")
    def create_job(payload: JobInput, request: Request):
        with center.lock:
            ensure_role(request)
            return center.jobs.request(payload.model_dump())

    @api.post("/tasks/{task_id}/retry")
    def retry(task_id: str, request: Request):
        with center.lock:
            ensure_role(request)
            return center.jobs.retry(task_id)

    @api.post("/tasks/{task_id}/cancel")
    def cancel(task_id: str, request: Request):
        with center.lock:
            ensure_role(request)
            return center.jobs.cancel(task_id)

    @api.get("/tasks/{task_id}/diff")
    def diff(task_id: str, request: Request):
        with center.lock:
            ensure_role(request)
            return details.conflict_diff(center, task_id)

    return api
