import type { Job } from "../../center-types";
import { useCenter } from "../../context/center";
import { formatTime, statusLabels, taskName } from "../../center-utils";
import Button from "../button";
import Icon from "../icon";
import Panel, { PanelBody, PanelHeader } from "../panel";
import { Alert } from "../feedback";
import { Branch, JobStatus } from "../center-labels";
export function Steps({ job }: { job: Job }) {
  const labels =
    job.type === "sync"
      ? [
          "核对项目与分支",
          "同步到中转电脑",
          "更新中转端代码",
          "推送 GitLab 并核对",
        ]
      : [
          "中转端获取最新提交",
          "自动传回开发端",
          "检查本地分支与改动",
          "更新开发端代码",
        ];
  return (
    <div className="steps" aria-label="任务执行步骤">
      {labels.map((label, index) => {
        const done = job.status === "completed" || index < job.step;
        const current = !done && index === job.step;
        return (
          <div
            key={label}
            className={
              "step " +
              (done
                ? "done"
                : current
                  ? ["failed", "blocked"].includes(job.status)
                    ? "problem"
                    : "active"
                  : "")
            }
          >
            <span className="step-num">
              {done ? <Icon name="check" /> : index + 1}
            </span>
            <b>{label}</b>
            <small>
              {done
                ? "已完成"
                : current
                  ? statusLabels[job.status]
                  : "等待执行"}
            </small>
          </div>
        );
      })}
    </div>
  );
}
export function JobActions({ job }: { job: Job }) {
  const ui = useCenter();
  const dev = ui.state.settings.role === "B";
  const localOnly =
    job.type === "fetch" &&
    job.step >= 2 &&
    !dev &&
    ["blocked", "failed"].includes(job.status);
  return (
    <>
      {["failed", "blocked"].includes(job.status) && !localOnly && (
        <Button
          size="small"
          variant="primary"
          disabled={ui.busy}
          onClick={() =>
            void ui.run(async () => {
              await ui.api(`/tasks/${job.id}/retry`, "POST");
            }, "已请求继续原任务")
          }
        >
          <Icon name="refresh" />
          {job.reason === "conflict"
            ? "检查合并结果并继续"
            : job.status === "failed"
              ? "从失败步骤重试"
              : "重新检查并继续"}
        </Button>
      )}
      {["waiting", "blocked", "failed"].includes(job.status) && dev && (
        <Button
          size="small"
          disabled={ui.busy}
          onClick={() => ui.open({ kind: "cancel", taskId: job.id })}
        >
          {job.status === "waiting" ? "取消等待" : "取消任务"}
        </Button>
      )}
      {job.type === "fetch" && job.received && dev && (
        <Button
          size="small"
          onClick={() => ui.open({ kind: "diff", taskId: job.id })}
        >
          查看差异与处理
        </Button>
      )}
      {localOnly && <small className="muted">请在开发端处理本地更新</small>}
    </>
  );
}
export default function JobPanel({ job }: { job: Job }) {
  const ui = useCenter();
  return (
    <Panel>
      <PanelHeader>
        <div>
          <h2>{taskName(job)}</h2>
          <p>
            {formatTime(job.created)} ·{" "}
            <span className="mono">{job.id.slice(0, 12)}</span>
            {" · "}
            <Branch name={job.branch} />
          </p>
        </div>
        <JobStatus status={job.status} />
      </PanelHeader>
      <PanelBody>
        <Steps job={job} />
        {job.error ? (
          <Alert className={job.status === "failed" ? "red" : "amber"}>
            {job.error}
          </Alert>
        ) : job.result ? (
          <Alert className={job.status === "completed" ? "green" : "blue"}>
            {job.result}
          </Alert>
        ) : (
          <Alert className="blue">
            后台正在自动执行，关闭页面不会丢失本次任务。
          </Alert>
        )}
        {job.relayPending && <Alert>{job.relayPending}</Alert>}
        <div className="actions end">
          <JobActions job={job} />
          <Button
            size="small"
            onClick={() => ui.open({ kind: "task", taskId: job.id })}
          >
            查看任务详情
            <Icon name="arrow" />
          </Button>
        </div>
      </PanelBody>
    </Panel>
  );
}
