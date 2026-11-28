import { useEffect, useRef, useState } from "react";
import { useCenter } from "../../context/center";
import type { Job, Project } from "../../center-types";
import { formatTime, requestId, taskName } from "../../center-utils";
import CenterForm, { ComputerContext } from "../center-form";
import Button from "../button";
import { Branch, JobStatus, Sha } from "../center-labels";
import { Alert } from "../feedback";
import { JobActions, Steps } from "../job-panel";
export function FetchDialog({ project }: { project: Project }) {
  const ui = useCenter();
  const id = useRef(requestId());
  return (
    <CenterForm
      title="获取最新代码"
      description="中转端从 GitLab 获取选定分支，再自动回传并检查开发端更新条件。"
      wide
      footer={
        <>
          <Button onClick={ui.close}>取消</Button>
          <Button
            variant="primary"
            disabled={ui.busy}
            onClick={() =>
              void ui.run(async () => {
                const job = await ui.api<Job>("/tasks", "POST", {
                  requestId: id.current,
                  projectId: project.id,
                  type: "fetch",
                });
                ui.open({ kind: "task", taskId: job.id });
              })
            }
          >
            确认获取最新代码
          </Button>
        </>
      }
    >
      <ComputerContext />
      <dl className="definition">
        <dt>项目</dt>
        <dd>{project.name}</dd>
        <dt>统一同步分支</dt>
        <dd>
          <Branch name={project.branch} />
        </dd>
        <dt>开发端当前</dt>
        <dd>
          <Sha value={project.bindings.B?.sha} />
        </dd>
        <dt>中转端电脑</dt>
        <dd>{ui.state.peer?.name || "等待连接"}</dd>
      </dl>
      <div className="section-gap">
        <Alert className={project.bindings.B?.dirty.length ? "amber" : "blue"}>
          {project.bindings.B?.dirty.length
            ? "开发端有未提交改动。系统先接收最新版本，保留本地文件，处理改动后再应用。"
            : "分支已检出、工作区干净且可快进时自动更新；历史分叉时显示差异并暂停。"}
        </Alert>
      </div>
    </CenterForm>
  );
}
export function TaskDialog({ job }: { job: Job }) {
  const ui = useCenter();
  const project = ui.state.projects.find((p) => p.id === job.projectId);
  return (
    <CenterForm
      title={taskName(job) + " · 任务详情"}
      description={job.projectName + " · " + job.branch}
      wide
      footer={
        <>
          <JobActions job={job} />
          {project && (
            <Button onClick={() => ui.navigate("repos", project.id)}>
              查看项目
            </Button>
          )}
          <Button onClick={ui.close}>关闭</Button>
        </>
      }
    >
      <div className="task-summary">
        <div>
          <b>{job.projectName}</b>
          <small>
            {formatTime(job.created)} · <span className="mono">{job.id}</span>
          </small>
        </div>
        <JobStatus status={job.status} />
      </div>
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
        <Alert className="blue">后台正在自动执行，关闭弹窗仍会继续。</Alert>
      )}
      {job.relayPending && <Alert>{job.relayPending}</Alert>}
      <div className="result-grid">
        <div>
          <span>本次固定提交</span>
          <b>
            <Sha value={job.sha} />
          </b>
        </div>
        <div>
          <span>同步分支</span>
          <b>
            <Branch name={job.branch} />
          </b>
        </div>
        <div>
          <span>开发端当前提交</span>
          <b>
            <Sha value={project?.bindings.B?.sha} />
          </b>
        </div>
        <div>
          <span>中转端当前提交</span>
          <b>
            <Sha value={project?.bindings.A?.sha} />
          </b>
        </div>
      </div>
      {job.commitMessage && (
        <section className="dialog-section">
          <h3>本次新提交说明</h3>
          <p>{job.commitMessage}</p>
        </section>
      )}
      {job.note && (
        <section className="dialog-section">
          <h3>任务备注</h3>
          <p>{job.note}</p>
        </section>
      )}
      <section className="dialog-section">
        <h3>处理记录</h3>
        <ol className="task-log">
          {job.logs.map((log, i) => (
            <li key={i}>
              <time>
                {new Date(log.time * 1000).toLocaleTimeString("zh-CN", {
                  hour12: false,
                })}
              </time>
              <span>{log.text}</span>
            </li>
          ))}
        </ol>
      </section>
    </CenterForm>
  );
}
export function DiffDialog({ job }: { job: Job }) {
  const ui = useCenter();
  const [diff, setDiff] = useState<{
    local: string;
    remote: string;
    commits: string;
    patch: string;
  }>();
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    ui.api<typeof diff>(`/tasks/${job.id}/diff`)
      .then((value) => {
        if (live) setDiff(value);
      })
      .catch((e) => {
        if (live) setError(e.message);
      });
    return () => {
      live = false;
    };
  }, [job.id]);
  return (
    <CenterForm
      title="查看差异与处理"
      description={
        job.reason === "conflict"
          ? "在开发端完成 Git 合并后，再检查结果。"
          : "查看本机与本次获取版本的实际差异。"
      }
      wide
      localError={error}
      footer={
        <>
          <Button onClick={() => ui.open({ kind: "task", taskId: job.id })}>
            返回任务
          </Button>
          {["blocked", "failed"].includes(job.status) && (
            <Button
              variant="primary"
              disabled={ui.busy || !diff}
              onClick={() =>
                void ui.run(async () => {
                  await ui.api(`/tasks/${job.id}/retry`, "POST");
                  ui.open({ kind: "task", taskId: job.id });
                })
              }
            >
              检查本机并继续
            </Button>
          )}
        </>
      }
    >
      <Alert>
        {job.reason === "conflict"
          ? "请在开发端 Git 工具中完成合并，再检查工作区和提交包含关系。"
          : "有未提交改动时，请先在开发端 Git 工具中提交或暂存；工作区干净后重新检查并尝试快进更新。"}
      </Alert>
      {diff ? (
        <>
          <div className="result-grid">
            <div>
              <span>开发端提交</span>
              <b>
                <Sha value={diff.local} />
              </b>
            </div>
            <div>
              <span>本次 GitLab 更新</span>
              <b>
                <Sha value={diff.remote} />
              </b>
            </div>
          </div>
          <h3>双方提交</h3>
          <pre className="mono-pre diff">{diff.commits || "双方提交相同"}</pre>
          <h3>文件差异</h3>
          <pre className="mono-pre diff">
            {diff.patch || "没有文件内容差异"}
          </pre>
        </>
      ) : (
        <p role="status">正在读取本地提交和文件差异…</p>
      )}
    </CenterForm>
  );
}
