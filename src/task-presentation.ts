import type { Item, Task } from "./types";

export function taskTitle(task: Task, relay: boolean) {
  if (relay)
    return task.type === "upload"
      ? "推送开发端提交"
      : task.manual
        ? "生成更新包"
        : "获取并回传更新";
  return task.type === "upload" && task.manual
    ? "导出提交包"
    : task.type === "upload"
      ? "上传我的提交"
      : "更新代码";
}

export function taskStatus(task: Task, status: string, relay: boolean) {
  if (relay && status === "waiting") return "queued";
  if (relay && task.manual && task.type === "update" && status === "received")
    return "prepared";
  if (!relay && task.manual && task.type === "upload" && status === "waiting")
    return "exported";
  return status;
}

export function canRetry(task: Task, item: Item, relay: boolean) {
  if (relay) return ["failed", "verify"].includes(item.status);
  return (
    task.type === "update" &&
    !!item.file &&
    ["pending", "conflict", "failed"].includes(item.status)
  );
}
