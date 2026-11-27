"""Local API and built frontend hosted by the same process."""
import json
import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from .git import Git, redact
from .packages import LIMIT
from .repos import inspect, register
from .scheduler import Scheduler
from .service import Service
from .instance import InstanceLock
from .schemas import SettingsInput, RepoInput, TaskInput, RetryInput, ShareInput
from .directories import browse_directory


def create_app(root=None, background=True):
    service = Service(root or os.getenv("BRIDGE_DATA", str(Path.home() / ".commit-bridge")))
    scheduler = Scheduler(service)
    instance = InstanceLock(service.root)

    @asynccontextmanager
    async def lifespan(app):
        instance.acquire()
        if background:
            scheduler.start()
        try:
            yield
        finally:
            scheduler.stop()
            instance.release()

    app = FastAPI(title="Commit Bridge", lifespan=lifespan)
    app.state.service = service
    app.state.scheduler = scheduler

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        host = request.headers.get("host", "").split(":")[0]
        origin = request.headers.get("origin")
        allowed = {"127.0.0.1", "localhost", "testserver"}
        if host not in allowed or origin and origin not in {f"http://{request.headers.get('host')}", f"https://{request.headers.get('host')}"}:
            return JSONResponse({"detail": "仅允许本机同源访问"}, status_code=403)
        return await call_next(request)

    @app.exception_handler(ValueError)
    async def invalid(request, error):
        return JSONResponse({"detail": redact(error)}, status_code=400)

    @app.get("/api/health")
    def health():
        return {"ok": True, "pid": os.getpid(), "scheduler": bool(scheduler.thread and scheduler.thread.is_alive()), "error": scheduler.error}

    @app.get("/api/state")
    def state():
        with scheduler.lock:
            settings = service.store.settings()
            share = Path(settings["share"]) if settings["share"] else None
            heartbeat = None
            try:
                heartbeat = json.loads((share / "status" / "a.json").read_text())["time"] if share else None
            except (OSError, ValueError, KeyError):
                pass
            return {"settings": settings, "repos": [inspect(repo) for repo in service.store.all("repo")],
                    "tasks": service.store.all("task"), "heartbeat": heartbeat,
                    "shareAvailable": bool(share and share.is_dir() and os.access(share, os.R_OK | os.W_OK)),
                    "connection": service.store.get("connection", "gitlab"), "error": scheduler.error}

    @app.post("/api/check-gitlab")
    def check_gitlab():
        import time
        if service.store.settings()["role"] != "A":
            raise ValueError("请在中转端 检查 GitLab 连接")
        repos = service.store.all("repo")
        if not repos:
            raise ValueError("请先添加仓库")
        results = []
        with scheduler.lock:
            for repo in repos:
                try:
                    Git(repo["path"]).run("ls-remote", "--heads", "origin")
                    results.append({"key": repo["key"], "ok": True, "error": ""})
                except ValueError as error:
                    results.append({"key": repo["key"], "ok": False, "error": redact(error)})
            status = {"time": time.time(), "ok": all(item["ok"] for item in results), "items": results}
            service.store.put("connection", "gitlab", status)
        return status

    @app.put("/api/settings")
    def settings(payload: SettingsInput):
        body = payload.model_dump()
        if body.get("role") not in ("A", "B"):
            raise ValueError("请选择开发端或中转端")
        share = body.get("share", "").strip()
        if share and not Path(share).is_absolute():
            raise ValueError("共享目录必须是绝对路径")
        with scheduler.lock:
            previous = service.store.settings()
            if previous["role"] != body["role"] and service.store.all("task"):
                raise ValueError("已有任务的实例不能切换角色，请用独立数据目录运行另一角色")
            service.store.put("settings", "local", {"role": body["role"], "share": share})
        return {"ok": True}

    @app.post("/api/check-share")
    def check_share(payload: ShareInput):
        body = payload.model_dump()
        share = Path(body["share"])
        if not share.is_absolute() or not share.is_dir():
            raise ValueError("共享目录不存在")
        with tempfile.TemporaryFile(dir=share) as stream:
            stream.write(b"commit-bridge")
            stream.flush()
            stream.seek(0)
            if stream.read() != b"commit-bridge":
                raise ValueError("共享目录读写检查失败")
        return {"ok": True}

    @app.post("/api/repos")
    def repo(payload: RepoInput):
        body = payload.model_dump()
        with scheduler.lock:
            return register(service.store, body, body.get("oldKey"))

    @app.get("/api/directories")
    def directories(path: str = ""):
        return browse_directory(path)

    @app.delete("/api/repos")
    def remove(key: str):
        with scheduler.lock:
            service.store.delete("repo", key)
        return {"ok": True}

    @app.post("/api/tasks")
    def task(payload: TaskInput):
        body = payload.model_dump()
        with scheduler.lock:
            return service.create(body["type"], body["items"], body.get("manual", False))

    @app.post("/api/tasks/{task_id}/retry")
    def retry(task_id: str, payload: RetryInput):
        body = payload.model_dump()
        with scheduler.lock:
            return service.retry(task_id, body["key"], body.get("target"))

    @app.get("/api/tasks/{task_id}/diff")
    def diff(task_id: str, key: str):
        with scheduler.lock:
            return service.diff(task_id, key)

    @app.get("/api/tasks/{task_id}/download")
    def download(task_id: str):
        with scheduler.lock:
            path = service.zip(task_id)
            return FileResponse(path, filename=f"commit-bridge-{task_id}.zip")

    @app.post("/api/import")
    def import_package(confirm: bool = False, file: UploadFile = File(...)):
        with scheduler.lock, tempfile.TemporaryFile() as stream:
            size = 0
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > LIMIT:
                    raise ValueError("ZIP 超过 4 GB 限制")
                stream.write(chunk)
            stream.seek(0)
            return service.import_zip(stream, confirm)

    dist = Path(__file__).resolve().parents[1] / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
    return app
