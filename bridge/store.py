"""Thread-local connections and durable application records."""
import json
import sqlite3
from pathlib import Path
from . import profiles


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = self.root / "bridge.db"
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS records (kind TEXT, id TEXT, body TEXT, PRIMARY KEY(kind,id))")
            profiles.initialize(db)

    def connect(self):
        connection = sqlite3.connect(self.db, timeout=20)
        connection.execute("PRAGMA journal_mode=WAL")
        return connection

    def get(self, kind, key, default=None):
        with self.connect() as db:
            row = db.execute("SELECT body FROM records WHERE kind=? AND id=?", (self._kind(db, kind), key)).fetchone()
        return json.loads(row[0]) if row else default

    def put(self, kind, key, value):
        with self.connect() as db:
            db.execute("INSERT OR REPLACE INTO records VALUES (?,?,?)", (self._kind(db, kind), key, json.dumps(value)))

    def put_many(self, records):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for kind, key, value in records:
                db.execute("INSERT OR REPLACE INTO records VALUES (?,?,?)", (self._kind(db, kind), key, json.dumps(value)))

    def all(self, kind):
        with self.connect() as db:
            return [json.loads(row[0]) for row in db.execute("SELECT body FROM records WHERE kind=? ORDER BY rowid DESC", (self._kind(db, kind),))]

    def delete(self, kind, key):
        with self.connect() as db:
            db.execute("DELETE FROM records WHERE kind=? AND id=?", (self._kind(db, kind), key))

    def settings(self):
        return self.get("settings", "local", {"role": "B", "share": ""})

    def _kind(self, db, kind):
        if kind not in profiles.KINDS:
            return kind
        row = db.execute("SELECT body FROM records WHERE kind='settings' AND id='local'").fetchone()
        role = json.loads(row[0])["role"] if row else "B"
        return kind + ":" + role

    def role_profiles(self):
        current = self.settings()
        return {role: {"share": current["share"] if current["role"] == role else self.get("profile", role, {"share": ""})["share"]}
                for role in ("A", "B")}

    def configure(self, role, share):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT body FROM records WHERE kind='settings' AND id='local'").fetchone()
            previous = json.loads(row[0]) if row else {"role": "B", "share": ""}
            db.execute("INSERT OR REPLACE INTO records VALUES ('profile',?,?)", (previous["role"], json.dumps({"share": previous["share"]})))
            db.execute("INSERT OR REPLACE INTO records VALUES ('profile',?,?)", (role, json.dumps({"share": share})))
            db.execute("INSERT OR REPLACE INTO records VALUES ('settings','local',?)", (json.dumps({"role": role, "share": share}),))
            revision = db.execute("SELECT body FROM records WHERE kind='settings' AND id='profile-revision'").fetchone()
            db.execute("INSERT OR REPLACE INTO records VALUES ('settings','profile-revision',?)", (json.dumps(int(revision[0]) + 1 if revision else 1),))

    def legacy(self):
        if self.get("settings", "legacy-profile") is None:
            return None
        return {"repos": self.all("legacy-repo"), "taskCount": len(self.all("legacy-task")),
                "share": self.get("settings", "legacy-profile").get("share", "")}

    def assign_legacy(self, role):
        with self.connect() as db:
            profiles.assign_legacy(db, role)
