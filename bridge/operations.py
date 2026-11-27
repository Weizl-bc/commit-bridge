"""Import, remote verification and safe fast-forward application."""
import time
from .git import Git, GitError, project_id


def incoming(task, index):
    return f"refs/git-transfer/incoming/{task['id']}/{index}"


def verify_remote(git, item, ref):
    remote = git.run("ls-remote", "--heads", "origin", "refs/heads/" + git.branch(item["target"]))
    if not remote:
        return False
    sha = remote.split()[0]
    if sha == item["sha"]:
        return True
    fetched = git.fetch(item["target"], ref + "-verify")
    return git.ancestor(item["sha"], fetched)


def push(git, item, ref):
    # Recovery checks the remote first because a previous push may have succeeded.
    if verify_remote(git, item, ref):
        return "contained"
    git.run("push", "origin", ref + ":refs/heads/" + git.branch(item["target"]))
    try:
        return "pushed" if verify_remote(git, item, ref) else "verify"
    except GitError:
        return "verify"


def apply(git, item):
    branch = git.branch(item["target"])
    local = git.head(branch)
    sha = item["sha"]
    if local == sha:
        return "already"
    if git.ancestor(sha, local):
        return "ahead"
    if not git.ancestor(local, sha):
        return "conflict"
    if git.current() != branch or git.run("status", "--porcelain"):
        return "pending"
    for marker in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD"):
        if git.run("rev-parse", "--verify", marker, check=False).returncode == 0:
            return "pending"
    git.run("merge", "--ff-only", sha)
    if git.head(branch) != sha:
        raise GitError("更新后提交号校验失败")
    return "updated"


def process_item(store, task, item, index, folder, role):
    repo = store.get("repo", item["key"])
    if not repo:
        raise ValueError("本机尚未登记该项目")
    git = Git(repo["path"])
    remotes = git.run("remote", "get-url", "--all", "origin").splitlines()
    if role == "A":
        remotes += git.run("remote", "get-url", "--push", "--all", "origin").splitlines()
    if not remotes or any(project_id(remote) != repo["key"] for remote in remotes):
        raise ValueError("仓库当前 origin 地址与登记项目不一致，请检查配置")
    git.branch(item["target"])
    ref = incoming(task, index)
    if role == "A" and task["type"] == "update":
        sha = git.fetch(item["target"], item["ref"])
        item.update(sha=sha, fetched=time.time())
        bundle = folder / item["file"]
        bundle.parent.mkdir(parents=True, exist_ok=True)
        if bundle.exists():
            bundle.unlink()
        git.export(sha, item["ref"], bundle)
        from .packages import digest
        item["checksum"] = digest(bundle)
        return "received"
    git.load(folder / item["file"], item["ref"], ref, item["sha"])
    return push(git, item, ref) if role == "A" else apply(git, item)
