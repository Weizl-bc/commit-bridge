"""Local-only connection settings; secrets never enter project definitions."""
import secrets
from pathlib import Path
from urllib.parse import urlsplit


def config(center, role=None):
    if center.portal_channel:
        return {"mode": "portal", "peerUrl": "", "publicUrl": "", "channelLabel": "服务器交接通道"}
    return {"mode": "shared", "peerUrl": "", "publicUrl": "", "channelLabel": "代码协作通道",
            **center.store.get("center-config", role or center.role, {})}


def secret(center, role=None):
    return center.store.get("center-link-key", role or center.role, "")


def migrate_key(center):
    old = center.store.get("center-private", "link-key", "")
    if old:
        if not secret(center):
            center.store.put("center-link-key", center.role, old)
        center.store.delete("center-private", "link-key")


def generate_key(center):
    key = secret(center, "A")
    if not key:
        key = secrets.token_urlsafe(36)
        center.store.put("center-link-key", "A", key)
    return key


def save(center, payload):
    role = payload["role"]
    modes = ("portal",) if center.portal_channel else ("shared", "service")
    if role not in ("A", "B") or payload["mode"] not in modes:
        raise ValueError("请选择有效的服务角色和连接方式")
    if center.jobs.running_any():
        raise ValueError("本机正在执行 Git 操作，请等待当前步骤结束后再修改服务设置")
    if not payload["deviceName"].strip():
        raise ValueError("请填写当前电脑名称")
    if center.portal_channel:
        if role != center.role:
            raise ValueError("角色由配对设备决定，请在对应电脑上操作")
        center.store.configure(role, center.store.role_profiles()[role]["share"])
        center.store.put("center-private", "device-name", payload["deviceName"].strip())
        refresh(center)
        return
    share = payload.get("share", "").strip()
    if share and not Path(share).is_absolute():
        raise ValueError("共享目录必须是当前电脑的绝对路径")
    for field in ("peerUrl", "publicUrl"):
        value = payload.get(field, "").strip()
        if value:
            url = urlsplit(value)
            if url.scheme not in ("http", "https") or not url.netloc or url.username or url.password or url.query or url.fragment:
                raise ValueError("服务地址必须是不含认证信息的 HTTP 地址")
    key = payload.get("linkKey", "").strip()
    if key and len(key) < 24:
        raise ValueError("连接密钥至少需要 24 个字符，请复制中转端生成的完整密钥")
    if key:
        center.store.put("center-link-key", role, key)
    center.store.configure(role, share)
    center.store.put("center-private", "device-name", payload["deviceName"].strip())
    center.store.put("center-config", role, {field: payload.get(field, "").strip()
                     for field in ("mode", "peerUrl", "publicUrl", "channelLabel")})
    refresh(center)


def refresh(center):
    center.last_inspect = 0
    center.last_announce = 0
    center.error = ""
    center.inspect_local(force=True)
    center.try_sync()
