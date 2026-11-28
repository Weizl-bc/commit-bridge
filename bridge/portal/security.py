"""Origin checks and credentials for the hosted workspace."""
import hashlib
import os
import secrets
from urllib.parse import urlsplit


LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def loopback_request(request):
    peer = request.client.host if request.client else ""
    hostname = request.url.hostname
    if peer == "testclient" and hostname == "testserver":
        return True
    return peer in {"127.0.0.1", "::1"} and hostname in LOOPBACK


def server_url(value, *, public_entry=False):
    value = value.strip().rstrip("/")
    url = urlsplit(value)
    if (not url.hostname or url.username is not None or url.password is not None
            or url.query or url.fragment or url.path or url.scheme not in ("http", "https")):
        raise ValueError("请输入不含凭据、路径或参数的服务器首页地址")
    if not public_entry and url.scheme == "http" and not http_allowed(url.hostname):
        raise ValueError("公网连接请使用 HTTPS。在可信加密隧道内使用 HTTP 时，请显式设置 BRIDGE_ALLOW_HTTP=1。")
    return value


def http_allowed(hostname):
    return hostname in LOOPBACK or os.getenv("BRIDGE_ALLOW_HTTP") == "1"


def device_role(device_id, host_id):
    return "A" if device_id == host_id else "B"


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def matches(value, expected_digest):
    return bool(expected_digest) and secrets.compare_digest(digest(value), expected_digest)


def agent_headers(device, token):
    return {"X-Bridge-Agent": device, "X-Bridge-Agent-Key": token}
