"""Real branch catalogs, pending commits and bounded conflict previews."""
import time
from .repository import repository, branches, changes, preview_diff
from ..git import GitError


def branch_list(center, payload):
    project = center.catalog.get(payload["projectId"]) if payload.get("projectId") else None
    binding = center.catalog.binding(project["id"]) if project else None
    path = payload.get("path") or (binding or {}).get("path")
    remote = project["remote"] if project else payload.get("remote")
    if not path:
        raise ValueError("请先选择当前电脑的本地仓库目录")
    git, origin = repository(path, remote or None, center.role == "A")
    lists = branches(git, network=center.role == "A" and payload.get("refresh", False))
    other = center.peer.get("bindings", {}).get(project["id"], {}) if center.peer and project else {}
    names = set(lists["local"] + lists["remote"] + other.get("branches", {}).get("local", []) + other.get("branches", {}).get("remote", []))
    rows = []
    for name in sorted(names):
        own = name in lists["local"]
        peer = name in other.get("branches", {}).get("local", [])
        rows.append({"name": name, center.role: own, "B" if center.role == "A" else "A": peer,
                     "gitlab": name in lists["remote"] or name in other.get("branches", {}).get("remote", [])})
    return {"options": rows, "current": git.current(), "remote": origin,
            "path": git.path, "checkedAt": time.time(), "peerOnline": bool(center.peer and center.peer.get("online"))}


def local_changes(center, project_id):
    project = center.catalog.get(project_id)
    binding = center.catalog.binding(project_id)
    if not binding:
        raise ValueError("请先绑定本机仓库")
    git, _ = repository(binding["path"], project["remote"], center.role == "A")
    current = git.current()
    if not current:
        raise ValueError("当前仓库为分离 HEAD，请先检出一个分支")
    peer = (center.peer or {}).get("bindings", {}).get(project_id, {})
    heads = peer.get("remoteHeads", {})
    known = center.store.get("center-known-remote", project_id, {})
    remote = heads.get(project["branch"]) or (known.get("sha") if known.get("branch") == project["branch"] else "")
    if (known.get("branch") == project["branch"] and known.get("sha")
            and known.get("seen", 0) >= peer.get("remoteChecked", 0)):
        remote = known["sha"]
    if remote and git.run("cat-file", "-e", remote + "^{commit}", check=False).returncode == 0:
        revision = remote + ".." + current
        count = int(git.run("rev-list", "--count", revision))
        lines = git.run("log", "--format=%H%x09%s%x09%ct", "-50", revision).splitlines()
    else:
        count = int(git.run("rev-list", "--count", current, "--not", "--remotes=origin"))
        lines = git.run("log", "--format=%H%x09%s%x09%ct", "-50", current, "--not", "--remotes=origin").splitlines()
    commits = []
    for line in lines:
        sha, message, timestamp = line.split("\t", 2)
        commits.append({"sha": sha, "message": message, "time": int(timestamp)})
    return {"files": changes(git), "commits": commits, "ahead": count,
            "remoteHead": remote, "branch": current, "sha": git.head(current)}


def conflict_diff(center, task_id):
    if center.role != "B":
        raise ValueError("请在开发端查看和处理本地代码差异")
    job = center.jobs.get(task_id)
    if job["type"] != "fetch" or not job.get("received"):
        raise ValueError("请先获取最新代码，再查看本地与获取版本的差异")
    project = center.catalog.get(job["projectId"])
    binding = center.catalog.binding(project["id"])
    git, _ = repository(binding["path"], project["remote"])
    local = git.head(job["branch"])
    return {"local": local, "remote": job["sha"],
            "commits": git.run("log", "--left-right", "--oneline", "-100", local + "..." + job["sha"]),
            "patch": git.run("diff", "--no-ext-diff", "--no-textconv", "--unified=3", local, job["sha"])[:200000]}
