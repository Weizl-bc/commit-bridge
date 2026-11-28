import type { Job, Project, Role } from "./center-types";
export const roleName = (role: Role) => (role === "A" ? "中转端" : "开发端");
export const formatTime = (timestamp?: number) =>
  timestamp
    ? new Date(timestamp * 1000).toLocaleString("zh-CN", { hour12: false })
    : "暂无";
export const shortSha = (value?: string) =>
  value ? value.slice(0, 12) : "等待获取";
export const taskName = (task: Job) =>
  task.type === "sync" ? "同步并推送" : "获取最新代码";
export const statusLabels: Record<string, string> = {
  preparing: "封存本次提交",
  waiting: "等待中转端",
  running: "正在执行",
  received: "已回传，待开发端应用",
  blocked: "待处理",
  failed: "执行失败",
  completed: "已完成",
  cancel_requested: "等待取消确认",
  cancelled: "已取消",
};
export const statusTone = (status: string) =>
  ({
    preparing: "blue",
    waiting: "amber",
    running: "blue",
    received: "blue",
    blocked: "amber",
    failed: "red",
    completed: "green",
    cancel_requested: "amber",
    cancelled: "",
  })[status] || "";
export const active = (job: Job) =>
  [
    "preparing",
    "waiting",
    "running",
    "received",
    "blocked",
    "cancel_requested",
  ].includes(job.status);
export const issues = (project: Project) =>
  (["B", "A"] as Role[]).flatMap((role) => {
    const binding = project.bindings[role];
    if (!binding)
      return [
        { role, type: "path", message: `${roleName(role)}尚未绑定本机路径` },
      ];
    if (binding.error)
      return [
        {
          role,
          type: "path",
          message: `${roleName(role)}仓库需要重新核对：${binding.error}`,
        },
      ];
    return binding.branch !== project.branch
      ? [
          {
            role,
            type: "branch",
            message: `${roleName(role)}当前是 ${binding.branch || "分离 HEAD"}，需要检出 ${project.branch}`,
          },
        ]
      : [];
  });
export const requestId = () =>
  Array.from(crypto.getRandomValues(new Uint8Array(16)), (n) =>
    n.toString(16).padStart(2, "0"),
  ).join("");
