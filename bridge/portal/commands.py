"""Only forward the repository UI's JSON operations to the paired device."""
import json
import re
from typing import Any, Literal
from fastapi import HTTPException
from pydantic import BaseModel, Field


MAX_REQUEST = 1024 * 1024
MAX_REPLY = 16 * 1024 * 1024
ID = r"[a-f0-9]{32}"
ALLOWED = {
    "GET": (r"/api/(?:center/state|state|directories)",
            rf"/api/center/(?:projects/{ID}/changes|tasks/{ID}/diff)"),
    "POST": (r"/api/(?:migrate-profile|center/(?:check|branches|projects|tasks))",
             rf"/api/center/(?:projects/{ID}/(?:bind|checkout)|tasks/{ID}/(?:retry|cancel))"),
    "PUT": (r"/api/center/settings", rf"/api/center/projects/{ID}/branch"),
    "DELETE": (rf"/api/center/projects/{ID}",),
}


def allowed(method, path):
    return any(re.fullmatch(pattern, path) for pattern in ALLOWED.get(method, ()))


class Command(BaseModel):
    method: Literal["GET", "POST", "PUT", "DELETE"]
    path: str = Field(max_length=120)
    role: Literal["A", "B"] | None = None
    directory: str = Field(default="", max_length=4096)
    body: Any = None


class Reply(BaseModel):
    status: int = Field(ge=200, le=599)
    body: Any


async def read_json(request, limit):
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > limit:
            raise HTTPException(413, "请求内容过大")
        data.extend(chunk)
    if not data:
        return None
    try:
        return json.loads(data)
    except (ValueError, RecursionError) as error:
        raise HTTPException(400, "请求内容无效") from error
