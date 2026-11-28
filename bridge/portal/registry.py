"""Persist device credentials and browser sessions in the server's data directory."""
import json
import secrets
import time
from fastapi import HTTPException, Request
from ..packages import identifier
from ..store import Store
from .security import digest, matches


COOKIE = "commit_bridge_device"
PAIR_SECONDS = 600
SESSION_SECONDS = 30 * 24 * 60 * 60


def issue_pair_code(store, device):
    code = secrets.token_hex(6).upper()
    store.put("portal-pair", device, {"hash": digest(code), "until": time.time() + PAIR_SECONDS})
    return code


class Registry:
    def __init__(self, root, enrollment_key):
        if len(enrollment_key) < 24 or not enrollment_key.isascii() or not enrollment_key.isprintable():
            raise ValueError("请在服务器设置至少 24 个字符的 BRIDGE_ENROLLMENT_KEY")
        self.store = Store(root)
        self.enrollment_digest = digest(enrollment_key)

    def register_host(self, device):
        info = {key: device[key] for key in ("id", "name", "system")}
        self.store.put_many([("portal-device", device["id"], {"info": info}),
                             ("portal-config", "host", device["id"])])

    def enroll(self, request, device):
        if not matches(request.headers.get("X-Bridge-Enrollment-Key", ""), self.enrollment_digest):
            raise HTTPException(403, "服务器加入密钥不匹配")
        device_id = identifier(device["id"])
        token = request.headers.get("X-Bridge-Agent-Key", "")
        if len(token) < 32 or device_id != request.headers.get("X-Bridge-Agent"):
            raise HTTPException(400, "设备凭据无效")
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            record = db.execute("SELECT body FROM records WHERE kind='portal-device' AND id=?", (device_id,)).fetchone()
            if record and not matches(token, json.loads(record[0]).get("token")):
                raise HTTPException(409, "此设备编号已注册，请使用该电脑原有的数据目录")
            db.execute("INSERT OR REPLACE INTO records VALUES ('portal-device',?,?)",
                       (device_id, json.dumps({"info": device, "token": digest(token)})))

    def agent(self, request: Request):
        device = request.headers.get("X-Bridge-Agent", "")
        token = request.headers.get("X-Bridge-Agent-Key", "")
        record = self.store.get("portal-device", device, {})
        if not matches(token, record.get("token")):
            raise HTTPException(401, "本机服务身份已失效，请检查设备注册")
        return device

    def pair_code(self, device):
        return issue_pair_code(self.store, device)

    def claim(self, code):
        code = code.strip().upper()
        now = time.time()
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            records = db.execute("SELECT id,body FROM records WHERE kind='portal-pair'").fetchall()
            for device, body in records:
                entry = json.loads(body)
                if entry["until"] <= now or not matches(code, entry["hash"]):
                    continue
                token = secrets.token_urlsafe(32)
                db.execute("DELETE FROM records WHERE kind='portal-pair' AND id=?", (device,))
                db.execute("INSERT INTO records VALUES ('portal-session',?,?)", (digest(token), json.dumps(
                    {"device": device, "until": now + SESSION_SECONDS})))
                return token, device
        raise HTTPException(400, "配对码无效或已过期，请在本机服务生成新码")

    def browser(self, request):
        token = request.cookies.get(COOKIE)
        if not token:
            return None
        entry = self.store.get("portal-session", digest(token), {})
        if time.time() >= entry.get("until", 0):
            return None
        device = self.store.get("portal-device", entry["device"])
        return device["info"] if device else None

    def logout(self, request):
        token = request.cookies.get(COOKIE)
        if token:
            self.store.delete("portal-session", digest(token))
