"""Pair browsers and forward each request to their selected computer."""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import Literal
from urllib.parse import urlsplit
from .commands import Command, Reply, MAX_REQUEST, MAX_REPLY, allowed, read_json
from .registry import COOKIE, PAIR_SECONDS, SESSION_SECONDS
from .security import device_role


class DeviceInfo(BaseModel):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    name: str = Field(min_length=1, max_length=120)
    system: str = Field(min_length=1, max_length=40)


class PairInput(BaseModel):
    code: str = Field(min_length=12, max_length=24)
    role: Literal["A", "B"] | None = None


def router(registry, broker, public_origin, host_id, execute_host):
    api = APIRouter()

    def session(device):
        online = bool(device and (device["id"] == host_id or broker.online(device["id"])))
        return {"mode": "portal", "device": device, "online": online}

    def paired_device(request):
        device = registry.browser(request)
        if not device:
            raise HTTPException(401, "请先用本机服务的配对码绑定此浏览器")
        if request.headers.get("X-Bridge-Expected-Device") != device["id"]:
            raise HTTPException(409, "当前浏览器的配对已变更，请刷新页面核对电脑")
        return device["id"]

    def secure_cookie(request):
        return (request.url.scheme == "https" or
                (public_origin.startswith("https://") and request.url.netloc == urlsplit(public_origin).netloc))

    @api.get("/api/portal/session")
    def get_session(request: Request):
        return session(registry.browser(request))

    @api.post("/api/portal/pair")
    def pair(payload: PairInput, request: Request):
        if registry.browser(request):
            raise HTTPException(409, "此浏览器已配对，请先解除当前配对")
        if payload.role is None:
            raise HTTPException(409, "页面已更新，请刷新页面并选择当前电脑的身份后再配对")
        token, device_id = registry.claim(payload.code, payload.role, host_id)
        device = registry.store.get("portal-device", device_id)["info"]
        response = JSONResponse(session(device))
        response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                            secure=secure_cookie(request), samesite="strict")
        return response

    @api.delete("/api/portal/session")
    def unpair(request: Request):
        paired_device(request)
        registry.logout(request)
        response = JSONResponse(session(None))
        response.delete_cookie(COOKIE, httponly=True, secure=secure_cookie(request), samesite="strict")
        return response

    @api.post("/api/portal/agent/enroll")
    def enroll(payload: DeviceInfo, request: Request):
        registry.enroll(request, payload.model_dump())
        return {"ok": True}

    @api.post("/api/portal/agent/pair-code")
    def pair_code(device: str = Depends(registry.agent)):
        return {"code": registry.pair_code(device), "expiresIn": PAIR_SECONDS}

    @api.post("/api/portal/agent/poll")
    async def poll(device: str = Depends(registry.agent)):
        return {"request": await broker.poll(device)}

    @api.post("/api/portal/agent/reply/{request_id}")
    async def reply(request_id: str, request: Request, device: str = Depends(registry.agent)):
        data = await read_json(request, MAX_REPLY)
        try:
            reply = Reply.model_validate(data)
        except ValueError as error:
            raise HTTPException(400, "本机服务响应格式无效") from error
        broker.complete(device, request_id, reply)
        return {"ok": True}

    @api.api_route("/api/{resource:path}", methods=["GET", "POST", "PUT", "DELETE"], include_in_schema=False)
    async def forward(request: Request):
        path, method = request.url.path, request.method
        if not allowed(method, path):
            raise HTTPException(404, "接口不存在")
        device = paired_device(request)
        role = request.headers.get("X-Bridge-Role")
        directory = request.query_params.get("path", "") if path == "/api/directories" else ""
        if role not in (None, "A", "B") or len(directory) > 4096:
            raise HTTPException(400, "本机操作参数无效")
        body = None if method == "GET" else await read_json(request, MAX_REQUEST)
        if path == "/api/center/settings" and isinstance(body, dict):
            if body.get("role") != device_role(device, host_id):
                raise HTTPException(409, "角色由配对设备决定。中转服务器与每台开发电脑分别保存本机设置。")
        command = Command(method=method, path=path, role=role, directory=directory, body=body)
        if device == host_id:
            response = Reply.model_validate(await execute_host(command))
        else:
            response = await broker.invoke(device, command.model_dump())
        return JSONResponse(response.body, status_code=response.status)

    return api
