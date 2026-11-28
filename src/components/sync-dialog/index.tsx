import { useEffect, useRef, useState, type FormEvent } from "react";
import type { Changes, Job, Project } from "../../center-types";
import { useCenter } from "../../context/center";
import { requestId } from "../../center-utils";
import CenterForm, { ComputerContext } from "../center-form";
import Button from "../button";
import Field, { Input } from "../field";
import Icon from "../icon";
import Badge from "../badge";
import { Branch, Sha } from "../center-labels";
import { Alert } from "../feedback";
export default function SyncDialog({ project }: { project: Project }) {
  const ui = useCenter();
  const [changes, setChanges] = useState<Changes>();
  const [include, setInclude] = useState(false);
  const [files, setFiles] = useState<string[]>([]);
  const [error, setError] = useState("");
  const id = useRef(requestId());
  useEffect(() => {
    let live = true;
    ui.api<Changes>(`/projects/${project.id}/changes`)
      .then((data) => {
        if (live) {
          setChanges(data);
          setFiles(data.files.map((f) => f.path));
        }
      })
      .catch((e) => {
        if (live) setError(e.message);
      });
    return () => {
      live = false;
    };
  }, []);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!changes) return;
    const data = Object.fromEntries(new FormData(event.currentTarget));
    setError("");
    if (include && !files.length) {
      setError("请至少选择一个要提交的文件");
      return;
    }
    if (!include && !changes.ahead) {
      setError("没有待推送提交，请选择本机改动创建提交，或先获取最新代码");
      return;
    }
    void ui.run(async () => {
      const job = await ui.api<Job>("/tasks", "POST", {
        requestId: id.current,
        projectId: project.id,
        type: "sync",
        files: include ? files : [],
        message: include ? data.message : "",
        note: data.note || "",
      });
      ui.open({ kind: "task", taskId: job.id });
    });
  }
  return (
    <CenterForm
      title="同步并推送"
      description="确认一次，自动更新中转端电脑的代码并推送 GitLab。"
      onSubmit={submit}
      wide
      localError={error}
      footer={
        <>
          <span className="foot-hint">已有提交保留原说明和提交号</span>
          <Button onClick={ui.close}>取消</Button>
          <Button
            type="submit"
            variant="primary"
            disabled={ui.busy || !changes}
          >
            <Icon name="push" />
            {ui.busy ? "提交请求中…" : "确认并自动执行"}
          </Button>
        </>
      }
    >
      <ComputerContext />
      <div className="result-grid">
        <div>
          <span>项目</span>
          <b>{project.name}</b>
        </div>
        <div>
          <span>统一同步分支</span>
          <b>
            <Branch name={project.branch} />
          </b>
        </div>
        <div>
          <span>来源 · 开发端</span>
          <b className="mono">{project.bindings.B?.path}</b>
        </div>
        <div>
          <span>自动更新 · 中转端</span>
          <b className="mono">{project.bindings.A?.path}</b>
        </div>
      </div>
      <section className="dialog-section">
        <div className="section-label">
          <span>已提交内容</span>
          <Badge className="blue">{changes?.ahead ?? "—"} 条待推送</Badge>
        </div>
        {!changes ? (
          <p role="status" className="muted">
            正在读取真实 Git 改动和提交…
          </p>
        ) : changes.commits.length ? (
          changes.commits.map((commit) => (
            <div className="commit-row" key={commit.sha}>
              <Sha value={commit.sha} />
              <b>{commit.message}</b>
            </div>
          ))
        ) : (
          <p className="muted">暂无已提交但未推送的记录。</p>
        )}
      </section>
      {!!changes?.files.length && (
        <section className="dialog-section">
          <label className="check-line">
            <input
              type="checkbox"
              checked={include}
              onChange={(e) => setInclude(e.target.checked)}
            />
            <span>
              <b>同时提交本机改动（{changes.files.length} 个文件）</b>
              <br />
              <small className="muted">
                先在开发端创建新提交，再执行相同的自动同步流程。
              </small>
            </span>
          </label>
          {include && (
            <>
              <div className="file-list">
                <label>
                  <input
                    type="checkbox"
                    aria-label="全选提交文件"
                    checked={files.length === changes.files.length}
                    onChange={(e) =>
                      setFiles(
                        e.target.checked
                          ? changes.files.map((f) => f.path)
                          : [],
                      )
                    }
                  />
                  <span>全选文件</span>
                </label>
                {changes.files.map((file) => (
                  <label key={file.path}>
                    <input
                      type="checkbox"
                      aria-label={"提交文件 " + file.path}
                      checked={files.includes(file.path)}
                      onChange={(e) =>
                        setFiles((previous) =>
                          e.target.checked
                            ? [...previous, file.path]
                            : previous.filter((p) => p !== file.path),
                        )
                      }
                    />
                    <span className="file-status">{file.status.trim()}</span>
                    <code>{file.path}</code>
                  </label>
                ))}
              </div>
              <Field className="section-gap">
                <span>
                  新提交的说明 <span aria-hidden="true">*</span>
                </span>
                <textarea
                  name="message"
                  required
                  maxLength={5000}
                  placeholder="例如：feat: 增加订单状态查询"
                />
              </Field>
              <p className="form-note">
                选中文件按当前工作区内容提交；未选文件和其他已暂存内容保留。
              </p>
            </>
          )}
        </section>
      )}
      <section className="dialog-section">
        <Field>
          <span>任务备注</span>
          <Input
            name="note"
            maxLength={500}
            placeholder="可选，仅用于任务记录，不改变已有提交说明"
          />
        </Field>
      </section>
      <div className="section-gap">
        <Alert
          className={
            ui.state.peer?.online && ui.state.channelAvailable
              ? "blue"
              : "amber"
          }
        >
          {ui.state.peer?.online && ui.state.channelAvailable
            ? "执行前封存本次提交。中转端按已确认分支更新本地代码、推送并核验结果。"
            : "当前连接未就绪，任务会保存提交快照，连接恢复后继续。"}
        </Alert>
      </div>
    </CenterForm>
  );
}
