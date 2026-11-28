"""Local agent enrollment and authenticated outbound requests."""
import secrets
import httpx
from .security import agent_headers, server_url


CONNECTION = "portal-agent"


def connection(store, url, existing_only=False):
    saved = store.get(CONNECTION, "connection")
    if saved:
        if url and server_url(url) != saved["url"]:
            raise ValueError("这份本机数据已连接另一台服务器，请为新服务器指定独立的 BRIDGE_DATA")
        server_url(saved["url"])
        return saved
    if existing_only:
        raise ValueError("请先在这台电脑启动本机服务并完成设备注册")
    saved = {"url": server_url(url), "token": secrets.token_urlsafe(32), "registered": False}
    store.put(CONNECTION, "connection", saved)
    return saved


def client(connection, device):
    return httpx.AsyncClient(base_url=connection["url"], headers=agent_headers(device, connection["token"]),
                             timeout=httpx.Timeout(18, connect=5), follow_redirects=False)


async def request(remote, resource, **kwargs):
    response = await remote.post("/api/portal/agent/" + resource, **kwargs)
    if response.is_success:
        return response.json()
    if response.status_code == 401:
        raise ValueError("本机服务注册已失效，请检查服务器与本机数据目录")
    if response.status_code in (400, 403, 409):
        try:
            detail = response.json().get("detail")
        except ValueError:
            detail = None
        if isinstance(detail, str):
            raise ValueError(detail)
    raise httpx.RequestError("服务器当前无法处理本机服务请求", request=response.request)


async def enroll(remote, store, credentials, device, enrollment_key):
    await request(remote, "enroll", json={key: device[key] for key in ("id", "name", "system")},
                  headers={"X-Bridge-Enrollment-Key": enrollment_key})
    store.put(CONNECTION, "connection", {**credentials, "registered": True})
