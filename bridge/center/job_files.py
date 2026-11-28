"""Role-local job storage and interoperable, checksum-verified handoff packets."""
import copy
import shutil
import time
from pathlib import Path
from ..packages import identifier, write_json, digest


def folder(center, task_id, result=False):
    return center.root / "center" / center.role / identifier(task_id) / ("result" if result else "request")


def save(center, job):
    job["updated"] = time.time()
    center.store.put("center-job:" + center.role, job["id"], job)


def event(job, text):
    job.setdefault("logs", []).append({"time": time.time(), "text": text})
    job["logs"] = job["logs"][-500:]


def packet(center, job, result=False):
    destination = folder(center, job["id"], result)
    destination.mkdir(parents=True, exist_ok=True)
    item = {"key": job["key"], "name": job["projectName"], "target": job["branch"],
            "source": job["branch"], "sha": job.get("sha", ""), "status": job["status"]}
    bundle = destination / "bundles" / (job["id"] + ".bundle")
    if result and job["type"] == "fetch" and job["status"] == "received":
        source = folder(center, job["id"]) / "bundles" / (job["id"] + ".bundle")
        if not bundle.exists():
            bundle.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, bundle)
    if bundle.is_file():
        item.update(file="bundles/" + job["id"] + ".bundle", checksum=digest(bundle),
                    ref="refs/git-transfer/export/" + job["id"])
    public = {key: copy.deepcopy(value) for key, value in job.items()
              if key not in {"prepared", "bindingPath", "command", "remoteRevision", "published", "receiptPending"}}
    document = {"version": 1, "id": job["id"], "direction": "result" if result else "request",
                "type": "upload" if job["type"] == "sync" else "update",
                "items": [item], "revision": time.time_ns(), "job": public}
    write_json(destination / "manifest.json", document)
    return destination


def send_result(center, job):
    job["receiptPending"] = True
    save(center, job)
    center.channel.send("results", packet(center, job, True))
    job["receiptPending"] = False
    save(center, job)


def validate_job(document):
    job = document.get("job")
    if not isinstance(job, dict) or job.get("id") != document["id"] or job.get("type") not in ("sync", "fetch"):
        raise ValueError("任务清单缺少有效的仓库中心信息")
    identifier(job["projectId"])
    identifier(job["owner"])
    if len(document["items"]) != 1 or document["items"][0]["key"] != job.get("key"):
        raise ValueError("任务项目标识不一致")
    if document["items"][0]["target"] != job.get("branch"):
        raise ValueError("任务分支与清单不一致")
    if document.get("direction") == "request" and job["type"] == "sync" and not document["items"][0].get("file"):
        raise ValueError("同步任务缺少已封存的提交")
    if document["items"][0].get("sha", "") != job.get("sha", ""):
        raise ValueError("任务与清单的提交号不一致")
    return copy.deepcopy(job)
