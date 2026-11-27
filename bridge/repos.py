"""Repository registration and local working-tree inspection."""
from pathlib import Path
from .git import Git, project_id


def inspect(repo):
    git = Git(repo["path"])
    try:
        current = git.current()
        return {**repo, "current": current, "dirty": len(git.run("status", "--porcelain").splitlines()),
                "branches": git.run("for-each-ref", "--format=%(refname:short)", "refs/heads").splitlines(),
                "sha": git.head(current) if current else "", "error": ""}
    except ValueError as error:
        return {**repo, "current": "", "dirty": 0, "branches": [], "sha": "", "error": str(error)}


def register(store, repo, old_key=None):
    path = Path(repo["path"]).expanduser()
    if not path.is_absolute() or not path.is_dir():
        raise ValueError("请选择存在的仓库绝对路径")
    git = Git(path)
    git.run("rev-parse", "--show-toplevel")
    git.branch(repo["update"])
    if store.settings()["role"] == "B":
        git.head(repo["update"])
    key = repo["key"].strip().lower()
    remotes = git.run("remote", "get-url", "--all", "origin").splitlines()
    if store.settings()["role"] == "A":
        remotes += git.run("remote", "get-url", "--push", "--all", "origin").splitlines()
    if not remotes or any(project_id(remote) != key for remote in remotes):
        raise ValueError("origin 获取或推送地址与项目标识不一致")
    if old_key != key and store.get("repo", key):
        raise ValueError("该项目已登记")
    value = {"key": key, "alias": repo["alias"].strip() or key.split("/")[-1],
             "path": str(path.resolve()), "update": repo["update"]}
    store.put("repo", key, value)
    if old_key and old_key != key:
        store.delete("repo", old_key)
    return inspect(value)
