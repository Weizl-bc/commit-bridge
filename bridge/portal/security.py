"""Origin checks and credentials for the hosted workspace."""
import hashlib
import secrets
from urllib.parse import urlsplit


LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def server_url(value):
    value = value.strip().rstrip("/")
    url = urlsplit(value)
    if (not url.hostname or url.username or url.password or url.query or url.fragment or url.path
            or (url.scheme != "https" and not (url.scheme == "http" and url.hostname in LOOPBACK))):
        raise ValueError("请输入服务器首页地址。远程服务器使用 HTTPS，本机测试可使用 HTTP。")
    return value


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def matches(value, expected_digest):
    return bool(expected_digest) and secrets.compare_digest(digest(value), expected_digest)


def agent_headers(device, token):
    return {"X-Bridge-Agent": device, "X-Bridge-Agent-Key": token}
