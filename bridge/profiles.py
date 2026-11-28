"""Role profiles and lossless migration of records without role ownership."""
import json

KINDS = ("repo", "task", "connection")


def initialize(db):
    if db.execute("SELECT 1 FROM records WHERE kind='settings' AND id='profiles-version'").fetchone():
        return
    db.execute("BEGIN IMMEDIATE")
    if db.execute("SELECT 1 FROM records WHERE kind='settings' AND id='profiles-version'").fetchone():
        return
    row = db.execute("SELECT body FROM records WHERE kind='settings' AND id='local'").fetchone()
    settings = json.loads(row[0]) if row else {"role": "B", "share": ""}
    has_legacy = False
    for kind in KINDS:
        records = db.execute("SELECT id,body FROM records WHERE kind=? ORDER BY rowid", (kind,)).fetchall()
        for key, body in records:
            db.execute("INSERT INTO records VALUES (?,?,?)", ("legacy-" + kind, key, body))
        db.execute("DELETE FROM records WHERE kind=?", (kind,))
        has_legacy = has_legacy or bool(records)
    if has_legacy:
        db.execute("INSERT INTO records VALUES ('settings','legacy-profile',?)", (json.dumps(settings),))
        settings["share"] = ""
        db.execute("INSERT OR REPLACE INTO records VALUES ('settings','local',?)", (json.dumps(settings),))
    db.execute("INSERT INTO records VALUES ('settings','profiles-version','2')")


def assign_legacy(db, role):
    if role not in ("A", "B"):
        raise ValueError("请选择旧配置所属角色")
    db.execute("BEGIN IMMEDIATE")
    legacy = db.execute("SELECT body FROM records WHERE kind='settings' AND id='legacy-profile'").fetchone()
    if not legacy:
        raise ValueError("没有待归属的旧配置")
    for kind in KINDS:
        for key, body in db.execute("SELECT id,body FROM records WHERE kind=? ORDER BY rowid", ("legacy-" + kind,)).fetchall():
            if db.execute("SELECT 1 FROM records WHERE kind=? AND id=?", (kind + ":" + role, key)).fetchone():
                raise ValueError("目标角色已有相同记录，请先核对该角色的配置")
            db.execute("INSERT INTO records VALUES (?,?,?)", (kind + ":" + role, key, body))
            if kind == "task":
                db.execute("INSERT INTO records VALUES ('legacy-storage',?, 'true')", (role + ":" + key,))
        db.execute("DELETE FROM records WHERE kind=?", ("legacy-" + kind,))
    profile = json.loads(legacy[0])
    saved = db.execute("SELECT body FROM records WHERE kind='profile' AND id=?", (role,)).fetchone()
    share = json.loads(saved[0])["share"] if saved else profile.get("share", "")
    db.execute("INSERT OR REPLACE INTO records VALUES ('profile',?,?)", (role, json.dumps({"share": share})))
    current = db.execute("SELECT body FROM records WHERE kind='settings' AND id='local'").fetchone()
    settings = json.loads(current[0])
    if settings["role"] == role:
        settings["share"] = share
        db.execute("UPDATE records SET body=? WHERE kind='settings' AND id='local'", (json.dumps(settings),))
    db.execute("DELETE FROM records WHERE kind='settings' AND id='legacy-profile'")
