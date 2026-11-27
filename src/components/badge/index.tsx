import "./index.scss";
import type { HTMLAttributes } from "react";

const statuses: Record<string, [string, string]> = {
  waiting: ["等待中转端接收", "amber"],
  running: ["处理中", "blue"],
  pushed: ["已推送", "green"],
  contained: ["目标分支已包含", "green"],
  verify: ["待核验", "amber"],
  received: ["已回传，待开发端应用", "blue"],
  updated: ["已更新", "green"],
  already: ["已是本次获取的版本", "green"],
  ahead: ["本地领先", "green"],
  pending: ["已接收，待应用", "amber"],
  conflict: ["需要合并", "amber"],
  failed: ["失败", "red"],
};

export default function Badge({
  status,
  className = "",
  children,
  ...props
}: HTMLAttributes<HTMLSpanElement> & { status?: string }) {
  const [label, tone] = statuses[status || ""] || [status, ""];
  return (
    <span
      className={["pill", tone, className].filter(Boolean).join(" ")}
      {...props}
    >
      {status ? label : children}
    </span>
  );
}
