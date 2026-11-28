"""Short-lived device requests. Durable Git jobs remain on the devices."""
import asyncio
import time
import uuid
from dataclasses import dataclass, field
from fastapi import HTTPException


POLL_SECONDS = 5
ONLINE_SECONDS = 18
REQUEST_SECONDS = 135
MAX_PENDING = 16


@dataclass
class DeviceQueue:
    queue: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(MAX_PENDING))
    pending: dict = field(default_factory=dict)
    seen: float = 0


class Broker:
    def __init__(self):
        self.devices = {}

    def online(self, device):
        queue = self.devices.get(device)
        return bool(queue and time.monotonic() - queue.seen < ONLINE_SECONDS)

    async def invoke(self, device, command):
        if not self.online(device):
            raise HTTPException(503, "配对的电脑离线，请启动那台电脑的本机服务")
        queue = self.devices[device]
        if queue.queue.full() or len(queue.pending) >= MAX_PENDING:
            raise HTTPException(429, "本机服务正在处理请求，请稍后重试")
        request_id = uuid.uuid4().hex
        future = asyncio.get_running_loop().create_future()
        queue.pending[request_id] = future
        queue.queue.put_nowait((request_id, command))
        try:
            return await asyncio.wait_for(future, REQUEST_SECONDS)
        except TimeoutError as error:
            raise HTTPException(504, "等待本机服务超时，请刷新任务记录确认操作结果") from error
        finally:
            queue.pending.pop(request_id, None)

    async def poll(self, device):
        queue = self.devices.setdefault(device, DeviceQueue())
        queue.seen = time.monotonic()
        try:
            async with asyncio.timeout(POLL_SECONDS):
                while True:
                    request_id, command = await queue.queue.get()
                    future = queue.pending.get(request_id)
                    if future and not future.done():
                        return {"id": request_id, "command": command}
        except TimeoutError:
            return None

    def complete(self, device, request_id, reply):
        queue = self.devices.get(device)
        future = queue.pending.get(request_id) if queue else None
        if future and not future.done():
            future.set_result(reply)
