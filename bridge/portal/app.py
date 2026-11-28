"""Serve the shared page and relay data, with Git execution on paired devices."""
import os
import httpx
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from ..center.link_routes import router as link_router
from ..api import create_app
from ..instance import InstanceLock
from ..git import redact
from . import DEFAULT_DATA
from .broker import Broker
from .mailbox import PortalMailbox
from .registry import Registry
from .routes import router
from .security import http_allowed, loopback_request, server_url
from .worker import execute


def create_portal(root=None, enrollment_key=None, public_origin=None):
    data = root or os.getenv("BRIDGE_DATA", str(DEFAULT_DATA))
    registry = Registry(data, enrollment_key if enrollment_key is not None else os.getenv("BRIDGE_ENROLLMENT_KEY", ""))
    public_origin = os.getenv("BRIDGE_PUBLIC_ORIGIN", "") if public_origin is None else public_origin
    public_origin = server_url(public_origin, public_entry=True) if public_origin else ""
    authority = urlsplit(public_origin).netloc
    broker = Broker()
    instance = InstanceLock(registry.store.root)
    local = create_app(registry.store.root, background=False)
    center = local.state.workspace
    scheduler = local.state.scheduler
    host = center.device()
    mailbox = PortalMailbox(center.root / "portal-mailbox", host["id"])
    transport = httpx.ASGITransport(app=local, raise_app_exceptions=False)

    async def execute_host(command):
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as session:
            return await execute(session, command)

    @asynccontextmanager
    async def lifespan(app):
        instance.acquire()
        try:
            registry.register_host(host)
            center.attach_portal(mailbox, "A")
            center.start()
            scheduler.start()
            yield
        finally:
            scheduler.stop()
            center.stop()
            instance.release()

    app = FastAPI(title="Commit Bridge Portal", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.workspace = center

    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        host = request.headers.get("host", "")
        hostname = request.url.hostname
        origin = request.headers.get("origin")
        if (host != authority and not loopback_request(request)) or not host:
            return JSONResponse({"detail": "请在中转电脑设置 BRIDGE_PUBLIC_ORIGIN 为共享网页首页地址并重启"}, status_code=403)
        expected = public_origin if host == authority else f"{request.url.scheme}://{host}"
        if origin and origin != expected:
            return JSONResponse({"detail": "请从此服务器页面发起操作"}, status_code=403)
        if host == authority and expected.startswith("http://") and not http_allowed(hostname):
            if request.url.path == "/api/portal/session" and request.method == "GET":
                return JSONResponse({"mode": "portal", "device": None, "online": False, "requiresHttps": True},
                                    headers={"Cache-Control": "no-store"})
            if request.url.path.startswith("/api/") and request.url.path != "/api/health":
                return JSONResponse({"detail": "当前 HTTP 入口仅显示连接说明，请通过 HTTPS 共享页面配对"}, status_code=403)
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.exception_handler(ValueError)
    async def invalid(request, error):
        return JSONResponse({"detail": redact(error)}, status_code=400)

    @app.get("/api/health")
    def health():
        return {"ok": True, "pid": os.getpid(), "scheduler": bool(scheduler.thread and scheduler.thread.is_alive()),
                "mode": "portal"}

    app.include_router(link_router(registry.store.root, "/api/portal/link", registry.agent, mailbox=mailbox))
    app.include_router(router(registry, broker, public_origin, host["id"], execute_host))
    dist = Path(__file__).resolve().parents[2] / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
    return app
