"""One mailbox protocol over a mounted share or authenticated service connection."""
import json
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit
from .mailbox import Mailbox
from ..packages import LIMIT, archive, extract


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, url):
        raise ValueError("中转端地址发生跳转，请填写最终服务地址后重试")


class HttpMailbox:
    def __init__(self, url, key, root, device=None):
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("请填写不含认证信息的中转端 HTTP 服务地址")
        if len(key) < 24:
            raise ValueError("请填写两端一致的连接密钥")
        self.url, self.root = url.rstrip("/"), Path(root)
        self.prefix = "/api/portal/link/" if device else "/api/link/"
        self.hosted = bool(device)
        if device:
            from ..portal.security import agent_headers
            self.headers = agent_headers(device, key)
        else:
            self.headers = {"X-Bridge-Link-Key": key}

    def request(self, suffix, body=None, method="GET", binary=False):
        headers = self.headers.copy()
        if binary:
            headers.update({"Content-Type": "application/octet-stream", "Content-Length": str(body.seek(0, 2))})
            body.seek(0)
        elif body is not None:
            body = json.dumps(body, ensure_ascii=False).encode()
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.url + self.prefix + suffix, data=body, headers=headers, method=method)
        try:
            return urllib.request.build_opener(NoRedirect).open(request, timeout=30)
        except (urllib.error.URLError, OSError) as error:
            if isinstance(error, urllib.error.HTTPError) and error.code in (401, 403):
                if self.hosted:
                    raise ValueError("本机服务未通过服务器认证") from error
                raise ValueError("中转端连接密钥不匹配，请核对两端设置") from error
            label = "交接服务器" if self.hosted else "中转端服务"
            raise ValueError(f"无法连接{label}，任务已保留，等待连接恢复") from error

    def records(self, group):
        with self.request("records/" + group) as response:
            return json.load(response)

    def put_record(self, group, key, data):
        with self.request(f"records/{group}/{key}", data, "PUT"):
            pass

    def listings(self, bucket):
        with self.request("packages/" + bucket) as response:
            return json.load(response)

    def send(self, bucket, source):
        from ..packages import validate
        task_id = validate(source)["id"]
        with tempfile.TemporaryFile(dir=self.root) as stream:
            archive(source, stream)
            with self.request(f"packages/{bucket}/{task_id}", stream, "PUT", True):
                pass

    def receive(self, bucket, task_id, destination):
        with self.request(f"packages/{bucket}/{task_id}") as response, tempfile.TemporaryFile(dir=self.root) as stream:
            size = 0
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > LIMIT:
                    raise ValueError("交接数据超过大小限制")
                stream.write(chunk)
            stream.seek(0)
            return extract(stream, destination)


def channel(center):
    if center.portal_channel:
        return center.portal_channel
    config = center.config()
    if config["mode"] == "service":
        if center.role == "A":
            return Mailbox(center.root / "center-mailbox")
        return HttpMailbox(config["peerUrl"], center.secret(), center.root)
    share = center.store.settings()["share"]
    if not share or not Path(share).is_dir():
        raise ValueError("共享目录不可用，任务保留并等待恢复")
    return Mailbox(Path(share) / "commit-bridge-v2")
