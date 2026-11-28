"""Versioned manifests, atomic directory publication and bounded ZIP import."""
import hashlib
import json
import os
import re
import shutil
import uuid
import zipfile
from pathlib import Path

LIMIT = 4 * 1024 ** 3


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{32}", value):
        raise ValueError("任务编号无效")
    return value


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def validate(folder):
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("version") != 1 or manifest.get("type") not in ("upload", "update"):
        raise ValueError("交接包版本或类型不受支持")
    identifier(manifest.get("id"))
    if not isinstance(manifest.get("items"), list) or not 1 <= len(manifest["items"]) <= 100:
        raise ValueError("交接包仓库数量无效")
    keys = set()
    for item in manifest["items"]:
        if not isinstance(item, dict) or not isinstance(item.get("target"), str) or not isinstance(item.get("name"), str):
            raise ValueError("仓库清单字段无效")
        key = item.get("key")
        if not isinstance(key, str) or key in keys:
            raise ValueError("仓库标识无效或重复")
        keys.add(key)
        if item.get("file"):
            name = item["file"]
            if not re.fullmatch(r"bundles/[a-f0-9]{32}\.bundle", name):
                raise ValueError("交接包路径无效")
            path = folder / name
            if path.is_symlink() or digest(path) != item.get("checksum"):
                raise ValueError("交接包校验失败")
            if not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", item.get("sha", "")):
                raise ValueError("提交号无效")
            if not re.fullmatch(r"refs/git-transfer/export/[a-f0-9]{32}", item.get("ref", "")):
                raise ValueError("导出引用无效")
    return manifest


def publish(source, destination, replace=False):
    destination = Path(destination)
    if destination.exists() and not replace:
        validate(destination)
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name("." + destination.name + "-" + uuid.uuid4().hex)
    shutil.copytree(source, temporary)
    document = validate(temporary)
    ready = {"revision": document.get("revision")}
    job = document.get("job")
    if isinstance(job, dict) and "relayDevice" in job:
        ready["relayDevice"] = job["relayDevice"]
    write_json(temporary / "READY", ready)
    if replace and destination.exists():
        # READY is removed before replacing files, so readers ignore partial receipts.
        (destination / "READY").unlink(missing_ok=True)
        for file in temporary.rglob("*"):
            if file.is_file() and file.name != "READY":
                relative = file.relative_to(temporary)
                target = destination / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(file, target)
        os.replace(temporary / "READY", destination / "READY")
        shutil.rmtree(temporary)
    else:
        os.replace(temporary, destination)


def archive(folder, target):
    validate(folder)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_STORED, allowZip64=True) as output:
        for path in Path(folder).rglob("*"):
            if path.is_file() and path.name != "READY":
                output.write(path, path.relative_to(folder).as_posix())


def extract(source, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source) as package:
        entries = package.infolist()
        if len(entries) > 101 or sum(entry.file_size for entry in entries) > LIMIT:
            raise ValueError("交接包超过大小或文件数量限制")
        names = set()
        for entry in entries:
            name = entry.filename
            if name in names or not (name == "manifest.json" or re.fullmatch(r"bundles/[a-f0-9]{32}\.bundle", name)):
                raise ValueError("ZIP 含无效路径或重复文件")
            names.add(name)
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with package.open(entry) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
    return validate(folder)
