"""Local API and built frontend hosted by the same process."""
import json
import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit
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
from .device import describe
from .center.workspace import Workspace
from .center.routes import router as center_router
from .center.link_routes import router as link_router
from .portal.security import loopback_request


def create_app(root=None, background=True):
    service = Service(root or os.getenv("BRIDGE_DATA", str(Path.home() / ".commit-bridge")))
    scheduler = Scheduler(service)
    center = Workspace(service, scheduler.lock)
    scheduler.workspace = center
    instance = InstanceLock(service.root)
    public_origin = os.getenv("BRIDGE_PUBLIC_ORIGIN", "").rstrip("/")
    public_host = urlsplit(public_origin).netloc if public_origin else ""

    @asynccontextmanager
    async def lifespan(app):
        instance.acquire()
        if background:
            center.start()
            scheduler.start()
        try:
            yield
        finally:
            scheduler.stop()
            center.stop()
            instance.release()

    app = FastAPI(title="Commit Bridge", lifespan=lifespan)
    app.state.service = service
    app.state.scheduler = scheduler
    app.state.workspace = center

    def ensure_role(request):
        expected = request.headers.get("X-Bridge-Role") or request.query_params.get("role")
        if expected and expected != service.store.settings()["role"]:
            raise ValueError("此电脑的服务角色已变更，请刷新页面后再操作")

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.url.path.startswith("/api/link/"):
            import secrets
            actual = request.headers.get("X-Bridge-Link-Key", "")
            expected = center.secret()
            if (center.role != "A" or center.config()["mode"] != "service" or not expected
                    or not secrets.compare_digest(actual, expected)):
                return JSONResponse({"detail": "服务连接认证失败"}, status_code=403)
            return await call_next(request)
        authority = request.headers.get("host", "")
        host = request.url.hostname
        origin = request.headers.get("origin")
        allowed = {"127.0.0.1", "::1", "localhost", "testserver"}
        trusted = host in allowed or bool(public_host and authority == public_host)
        if not trusted or origin and origin not in {f"http://{authority}", f"https://{authority}"}:
            return JSONResponse({"detail": "仅允许已配置地址的同源访问"}, status_code=403)
        if request.url.path.startswith("/api/") and request.url.path != "/api/health":
            if not loopback_request(request):
                if request.url.path == "/api/portal/session" and request.method == "GET":
                    return JSONResponse({"mode": "local-only", "device": None, "online": False},
                                        headers={"Cache-Control": "no-store"})
                return JSONResponse({"detail": "单机管理仅限本机。请用中转电脑的共享页面配对。"}, status_code=403)
        return await call_next(request)

    @app.exception_handler(ValueError)
    async def invalid(request, error):
        return JSONResponse({"detail": redact(error)}, status_code=400)

    @app.get("/api/health")
    def health():
        return {"ok": True, "pid": os.getpid(), "mode": "local",
                "scheduler": bool(scheduler.thread and scheduler.thread.is_alive()), "error": scheduler.error}

    @app.get("/api/portal/session")
    def local_session():
        return {"mode": "local", "device": None, "online": True}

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
            return {"settings": settings, "configRevision": service.store.get("settings", "profile-revision", 0),
                    "device": describe(service.store), "profiles": service.store.role_profiles(),
                    "legacy": service.store.legacy(), "repos": [inspect(repo) for repo in service.store.all("repo")],
                    "tasks": service.store.all("task"), "heartbeat": heartbeat,
                    "shareAvailable": bool(share and share.is_dir() and os.access(share, os.R_OK | os.W_OK)),
                    "workerRunning": bool(scheduler.thread and scheduler.thread.is_alive()),
                    "connection": service.store.get("connection", "gitlab"), "error": scheduler.error}

    @app.post("/api/check-gitlab")
    def check_gitlab(request: Request):
        import time
        results = []
        with scheduler.lock:
            ensure_role(request)
            if service.store.settings()["role"] != "A":
                raise ValueError("请在中转端检查 GitLab 连接")
            repos = service.store.all("repo")
            if not repos:
                raise ValueError("请先添加仓库")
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
    def settings(payload: SettingsInput, request: Request):
        body = payload.model_dump()
        if body.get("role") not in ("A", "B"):
            raise ValueError("请选择开发端或中转端")
        with scheduler.lock:
            ensure_role(request)
            share = service.store.role_profiles()[body["role"]]["share"] if body["share"] is None else body["share"].strip()
            if share and not Path(share).is_absolute():
                raise ValueError("共享目录必须是绝对路径")
            service.store.configure(body["role"], share)
            scheduler.error = ""
        return {"ok": True}

    @app.post("/api/migrate-profile")
    def migrate(payload: SettingsInput, request: Request):
        with scheduler.lock:
            ensure_role(request)
            service.store.assign_legacy(payload.role)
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
    def repo(payload: RepoInput, request: Request):
        body = payload.model_dump()
        with scheduler.lock:
            ensure_role(request)
            return register(service.store, body, body.get("oldKey"))

    @app.get("/api/directories")
    def directories(path: str = ""):
        return browse_directory(path)

    @app.delete("/api/repos")
    def remove(key: str, request: Request):
        with scheduler.lock:
            ensure_role(request)
            service.store.delete("repo", key)
        return {"ok": True}

    @app.post("/api/tasks")
    def task(payload: TaskInput, request: Request):
        body = payload.model_dump()
        with scheduler.lock:
            ensure_role(request)
            return service.create(body["type"], body["items"], body.get("manual", False))

    @app.post("/api/tasks/{task_id}/retry")
    def retry(task_id: str, payload: RetryInput, request: Request):
        body = payload.model_dump()
        with scheduler.lock:
            ensure_role(request)
            return service.retry(task_id, body["key"], body.get("target"))

    @app.get("/api/tasks/{task_id}/diff")
    def diff(task_id: str, key: str, request: Request):
        with scheduler.lock:
            ensure_role(request)
            return service.diff(task_id, key)

    @app.get("/api/tasks/{task_id}/download")
    def download(task_id: str, request: Request):
        with scheduler.lock:
            ensure_role(request)
            path = service.zip(task_id)
            return FileResponse(path, filename=f"commit-bridge-{task_id}.zip")

    @app.post("/api/import")
    def import_package(request: Request, confirm: bool = False, file: UploadFile = File(...)):
        with scheduler.lock, tempfile.TemporaryFile() as stream:
            ensure_role(request)
            size = 0
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > LIMIT:
                    raise ValueError("ZIP 超过 4 GB 限制")
                stream.write(chunk)
            stream.seek(0)
            return service.import_zip(stream, confirm)

    app.include_router(center_router(center, ensure_role))
    app.include_router(link_router(center.root))

    dist = Path(__file__).resolve().parents[1] / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
    return app
