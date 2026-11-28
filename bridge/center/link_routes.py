"""Authenticated endpoints limited to published coordination records and packets."""
import json
import os
import tempfile
from pathlib import Path
from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from .mailbox import Mailbox
from ..packages import LIMIT, archive, extract, identifier


def router(center):
    api = APIRouter(prefix="/api/link")
    mailbox = Mailbox(center.root / "center-mailbox")

    @api.get("/records/{group}")
    def records(group: str):
        return mailbox.records(group)

    @api.put("/records/{group}/{key}")
    async def put_record(group: str, key: str, request: Request):
        raw = bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > 2 * 1024 * 1024:
                raise ValueError("记录内容过大")
        document = json.loads(raw)
        if not isinstance(document, dict):
            raise ValueError("记录内容无效")
        mailbox.put_record(group, key, document)
        return {"ok": True}

    @api.get("/packages/{bucket}")
    def listing(bucket: str):
        return mailbox.listings(bucket)

    @api.get("/packages/{bucket}/{task_id}")
    def download(bucket: str, task_id: str):
        folder = mailbox.package(bucket, task_id)
        before = (folder / "READY").read_bytes()
        descriptor, filename = tempfile.mkstemp(suffix=".zip", dir=center.root)
        os.close(descriptor)
        target = Path(filename)
        try:
            archive(folder, target)
            if not (folder / "READY").exists() or (folder / "READY").read_bytes() != before:
                raise ValueError("交接数据正在发布，请自动重试")
        except Exception:
            target.unlink(missing_ok=True)
            raise
        return FileResponse(target, media_type="application/octet-stream", background=BackgroundTask(target.unlink, missing_ok=True))

    @api.put("/packages/{bucket}/{task_id}")
    async def upload(bucket: str, task_id: str, request: Request):
        identifier(task_id)
        with tempfile.TemporaryDirectory(dir=center.root) as temporary, tempfile.TemporaryFile(dir=center.root) as stream:
            size = 0
            async for chunk in request.stream():
                size += len(chunk)
                if size > LIMIT:
                    raise ValueError("交接数据超过大小限制")
                stream.write(chunk)
            stream.seek(0)
            document = extract(stream, temporary)
            if document["id"] != task_id:
                raise ValueError("任务编号不一致")
            mailbox.send(bucket, temporary)
        return {"ok": True}

    return api
