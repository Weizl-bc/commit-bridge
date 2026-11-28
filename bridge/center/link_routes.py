"""Authenticated endpoints limited to published coordination records and packets."""
import json
import os
import tempfile
from pathlib import Path
from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from .job_files import validate_job
from .mailbox import Mailbox
from ..packages import LIMIT, archive, extract, identifier


def router(root, prefix="/api/link", authenticate=None, mailbox_root=None):
    def local_request():
        return None

    authenticate = authenticate or local_request
    api = APIRouter(prefix=prefix, dependencies=[Depends(authenticate)])
    mailbox = Mailbox(mailbox_root or root / "center-mailbox")

    @api.get("/records/{group}")
    def records(group: str):
        return mailbox.records(group)

    @api.put("/records/{group}/{key}")
    async def put_record(group: str, key: str, request: Request, device=Depends(authenticate)):
        raw = bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > 2 * 1024 * 1024:
                raise ValueError("记录内容过大")
        document = json.loads(raw)
        if not isinstance(document, dict):
            raise ValueError("记录内容无效")
        if device and group in ("devices", "commands"):
            author = document.get("id" if group == "devices" else "author")
            if author != device or document.get("id") != key:
                raise ValueError("只能发布本机的设备状态和任务指令")
        mailbox.put_record(group, key, document)
        return {"ok": True}

    @api.get("/packages/{bucket}")
    def listing(bucket: str):
        return mailbox.listings(bucket)

    @api.get("/packages/{bucket}/{task_id}")
    def download(bucket: str, task_id: str):
        folder = mailbox.package(bucket, task_id)
        before = (folder / "READY").read_bytes()
        descriptor, filename = tempfile.mkstemp(suffix=".zip", dir=root)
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
    async def upload(bucket: str, task_id: str, request: Request, device=Depends(authenticate)):
        identifier(task_id)
        with tempfile.TemporaryDirectory(dir=root) as temporary, tempfile.TemporaryFile(dir=root) as stream:
            size = 0
            async for chunk in request.stream():
                size += len(chunk)
                if size > LIMIT:
                    raise ValueError("交接数据超过大小限制")
                stream.write(chunk)
            stream.seek(0)
            await run_in_threadpool(store_packet, bucket, task_id, stream, temporary, device)
        return {"ok": True}

    def store_packet(bucket, task_id, stream, temporary, device):
        document = extract(stream, temporary)
        if document["id"] != task_id:
            raise ValueError("任务编号不一致")
        if device:
            job = validate_job(document)
            request_packet = bucket == "requests"
            if document.get("direction") != ("request" if request_packet else "result") or (job["owner"] == device) != request_packet:
                raise ValueError("任务所属设备或交接方向不匹配")
            recipient = identifier(job.get("relayDevice"))
            if (recipient != device) != request_packet or recipient == job["owner"]:
                raise ValueError("任务指定的中转设备不匹配")
        mailbox.send(bucket, temporary)

    return api
