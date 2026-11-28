"""Persist device credentials and browser sessions in the server's data directory."""
import json
import secrets
import time
from fastapi import HTTPException, Request
from ..packages import identifier
from ..store import Store
from .security import device_role, digest, matches


COOKIE = "commit_bridge_device"
PAIR_SECONDS = 600
SESSION_SECONDS = 30 * 24 * 60 * 60


def issue_pair_code(store, device):
    code = secrets.token_hex(6).upper()
    store.put("portal-pair", device, {"hash": digest(code), "until": time.time() + PAIR_SECONDS})
    return code


def issue_invitation(store):
    invitation = secrets.token_urlsafe(24)
    store.put("portal-invite", digest(invitation), time.time() + PAIR_SECONDS)
    return invitation


class Registry:
    def __init__(self, root, enrollment_key):
        if enrollment_key and (len(enrollment_key) < 24 or not enrollment_key.isascii() or not enrollment_key.isprintable()):
            raise ValueError("请在服务器设置至少 24 个字符的 BRIDGE_ENROLLMENT_KEY")
        self.store = Store(root)
        self.enrollment_digest = digest(enrollment_key) if enrollment_key else ""

    def register_host(self, device):
        info = {key: device[key] for key in ("id", "name", "system")}
        self.store.put_many([("portal-device", device["id"], {"info": info}),
                             ("portal-config", "host", device["id"])])

    def enroll(self, request, device):
        invitation = request.headers.get("X-Bridge-Enrollment-Key", "")
        device_id = identifier(device["id"])
        token = request.headers.get("X-Bridge-Agent-Key", "")
        if len(token) < 32 or device_id != request.headers.get("X-Bridge-Agent"):
            raise HTTPException(400, "设备凭据无效")
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            record = db.execute("SELECT body FROM records WHERE kind='portal-device' AND id=?", (device_id,)).fetchone()
            if record:
                if not matches(token, json.loads(record[0]).get("token")):
                    raise HTTPException(409, "此设备编号已注册，请使用该电脑原有的数据目录")
                return
            if not matches(invitation, self.enrollment_digest):
                now = time.time()
                db.execute("DELETE FROM records WHERE kind='portal-invite' AND CAST(body AS REAL) <= ?", (now,))
                consumed = db.execute("DELETE FROM records WHERE kind='portal-invite' AND id=?", (digest(invitation),))
                if not consumed.rowcount:
                    raise HTTPException(403, "开发端邀请码无效、已使用或已过期，请从中转电脑获取新码")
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

    def claim(self, code, role, host_id):
        code = code.strip().upper()
        now = time.time()
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            records = db.execute("SELECT id,body FROM records WHERE kind='portal-pair'").fetchall()
            for device, body in records:
                entry = json.loads(body)
                if entry["until"] <= now or not matches(code, entry["hash"]):
                    continue
                if role != device_role(device, host_id):
                    raise HTTPException(400, "配对码与所选身份不符，请使用当前电脑生成的配对码")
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
