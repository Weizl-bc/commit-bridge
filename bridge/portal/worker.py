"""Execute paired browser commands inside the local API without a listening port."""
import asyncio
import httpx
from ..packages import identifier
from .client import request
from .commands import MAX_REPLY, Command, allowed


async def execute(local, command):
    if not allowed(command.method, command.path):
        return {"status": 404, "body": {"detail": "本机接口不存在"}}
    headers = {"X-Bridge-Role": command.role} if command.role else {}
    params = {"path": command.directory} if command.path == "/api/directories" else {}
    try:
        response = await local.request(command.method, command.path, headers=headers, params=params, json=command.body)
        if len(response.content) > MAX_REPLY - 1024:
            return {"status": 413, "body": {"detail": "本机响应过大，请缩小查看范围"}}
        return {"status": response.status_code, "body": response.json()}
    except (httpx.HTTPError, ValueError):
        return {"status": 502, "body": {"detail": "本机服务无法完成此操作，请查看本机运行状态"}}


async def deliver(local, remote, packet):
    try:
        request_id = identifier(packet["id"])
        command = Command.model_validate(packet["command"])
    except (KeyError, TypeError, ValueError):
        return
    reply = await execute(local, command)
    try:
        await request(remote, "reply/" + request_id, json=reply)
    except (httpx.RequestError, ValueError):
        # The server may have restarted after this request was run. Keep the
        # local Git result and never replay an operation to deliver a reply.
        pass


async def listen(remote, app):
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as local:
        in_flight = set()
        disconnected = False
        try:
            while True:
                if len(in_flight) >= 6:
                    await asyncio.wait(in_flight, return_when=asyncio.FIRST_COMPLETED)
                try:
                    poll = await request(remote, "poll")
                except httpx.RequestError:
                    if not disconnected:
                        print("与服务器的连接已断开，正在自动重连。", flush=True)
                    disconnected = True
                    await asyncio.sleep(2)
                    continue
                if disconnected:
                    print("已重新连上服务器。", flush=True)
                    disconnected = False
                if packet := poll["request"]:
                    task = asyncio.create_task(deliver(local, remote, packet))
                    in_flight.add(task)
                    task.add_done_callback(in_flight.discard)
        finally:
            for task in in_flight:
                task.cancel()
            await asyncio.gather(*in_flight, return_exceptions=True)
