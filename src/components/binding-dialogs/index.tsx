import { useEffect, useRef, useState, type FormEvent } from "react";
import type { BranchList, Job, Project } from "../../center-types";
import { useCenter } from "../../context/center";
import { issues, roleName } from "../../center-utils";
import CenterForm, { ComputerContext } from "../center-form";
import Button, { ButtonLink } from "../button";
import DirectoryField from "../directory-field";
import BranchSelect from "../branch-select";
import { Branch } from "../center-labels";
import { Alert } from "../feedback";

export function BindingDialog({ project }: { project: Project }) {
  const ui = useCenter();
  const binding = project.bindings[ui.state.settings.role];
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const path = String(new FormData(event.currentTarget).get("path"));
    void ui.run(async () => {
      await ui.api(`/projects/${project.id}/bind`, "POST", { path });
      ui.close();
    }, "本机仓库路径已校验并绑定");
  };
  return (
    <CenterForm
      title={binding ? "修改本机路径" : "绑定本机路径"}
      description="只修改当前服务电脑的路径，保存时检查真实 Git 仓库和 origin。"
      onSubmit={submit}
      footer={
        <>
          <Button onClick={ui.close}>取消</Button>
          <Button type="submit" variant="primary" disabled={ui.busy}>
            校验并绑定本机
          </Button>
        </>
      }
    >
      <ComputerContext />
      <div className="form-stack">
        <div>
          <h3>{project.name}</h3>
          <p className="mono muted">{project.key}</p>
        </div>
        <DirectoryField
          label="本机仓库绝对路径"
          name="path"
          defaultValue={binding?.path || ""}
          computer={ui.state.device.name}
        />
        <dl className="definition">
          <dt>统一同步分支</dt>
          <dd>
            <Branch name={project.branch} />
          </dd>
          <dt>本机当前分支</dt>
          <dd>{binding?.branch || "保存后从实际仓库识别"}</dd>
        </dl>
        <Alert className="blue">
          目录浏览和校验均发生在 {ui.state.device.name}
          ，远程打开本页面时也是如此。
        </Alert>
      </div>
    </CenterForm>
  );
}
export function BranchDialog({ project }: { project: Project }) {
  const ui = useCenter();
  const revision = useRef(project.revision).current;
  const [value, setValue] = useState(project.branch);
  const [data, setData] = useState<BranchList>();
  const seq = useRef(0);
  const load = () =>
    void ui.run(async () => {
      const id = ++seq.current;
      const result = await ui.api<BranchList>("/branches", "POST", {
        projectId: project.id,
        refresh: true,
      });
      if (id === seq.current) setData(result);
    });
  useEffect(() => {
    load();
    return () => {
      seq.current++;
    };
  }, []);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void ui.run(async () => {
      await ui.api(`/projects/${project.id}/branch`, "PUT", {
        branch: value,
        revision,
      });
      ui.close();
    }, "统一分支已保存，请在对应电脑对齐实际分支");
  }
  return (
    <CenterForm
      title="设置统一同步分支"
      description="从实际存在的分支中选择，两端执行前都要与它一致。"
      onSubmit={submit}
      footer={
        <>
          <Button onClick={ui.close}>取消</Button>
          <Button
            type="submit"
            variant="primary"
            disabled={
              ui.busy || !data?.options.some((row) => row.name === value)
            }
          >
            保存同步分支
          </Button>
        </>
      }
    >
      <div className="form-stack">
        <BranchSelect
          data={data}
          value={value}
          onChange={setValue}
          onRead={load}
          busy={ui.busy}
        />
        <dl className="definition">
          <dt>开发端当前</dt>
          <dd>{project.bindings.B?.branch || "等待绑定"}</dd>
          <dt>中转端当前</dt>
          <dd>{project.bindings.A?.branch || "等待绑定"}</dd>
        </dl>
        {!ui.state.peer?.online && (
          <Alert>
            对端当前离线，存在情况来自最近上报记录，上线后会再次核对。
          </Alert>
        )}
        <Alert className="blue">
          保存这里只调整统一同步分支；有未提交改动时，不会自动切换或覆盖文件。
        </Alert>
      </div>
    </CenterForm>
  );
}
export function AlignDialog({ project: original }: { project: Project }) {
  const ui = useCenter();
  const project =
    ui.state.projects.find((p) => p.id === original.id) || original;
  const own = project.bindings[ui.state.settings.role];
  const dirty = !!own?.dirty.length || own?.busy;
  return (
    <CenterForm
      title="对齐本机分支"
      description={
        ui.state.device.name + " · " + roleName(ui.state.settings.role)
      }
      footer={
        <>
          <Button onClick={ui.close}>取消</Button>
          <Button
            disabled={ui.busy}
            onClick={() =>
              void ui.run(async () => {
                await ui.api("/check", "POST");
              })
            }
          >
            重新检查本机状态
          </Button>
          <Button
            variant="primary"
            disabled={ui.busy || dirty || !own}
            onClick={() =>
              void ui.run(async () => {
                const result = await ui.api<{ task?: Job }>(
                  `/projects/${project.id}/checkout`,
                  "POST",
                  {},
                );
                if (result.task)
                  ui.open({ kind: "task", taskId: result.task.id });
                else ui.close();
              }, "已处理本机分支对齐请求")
            }
          >
            检查并切换本机分支
          </Button>
        </>
      }
    >
      <ComputerContext />
      <dl className="definition">
        <dt>本机路径</dt>
        <dd className="mono">{own?.path || "尚未绑定"}</dd>
        <dt>当前分支</dt>
        <dd>{own?.branch || "暂无"}</dd>
        <dt>目标分支</dt>
        <dd>
          <Branch name={project.branch} />
        </dd>
      </dl>
      <div className="section-gap">
        {dirty ? (
          <Alert>
            本机有未提交改动或正在合并，请先在 Git
            中提交、暂存或完成合并，再重新检查。
          </Alert>
        ) : (
          <Alert className="blue">
            工作区检查通过后切换到选定分支。若本机尚无该分支，将使用已有 origin
            跟踪记录，或由中转端获取后检出。
          </Alert>
        )}
      </div>
    </CenterForm>
  );
}
export function IssuesDialog({ project: original }: { project: Project }) {
  const ui = useCenter();
  const project =
    ui.state.projects.find((p) => p.id === original.id) || original;
  return (
    <CenterForm
      title="完成两端配置"
      description="每台电脑独立绑定路径，并检出项目统一的同步分支。"
      footer={<Button onClick={ui.close}>关闭</Button>}
    >
      <Alert className="blue">
        {project.name} · <Branch name={project.branch} />
      </Alert>
      <div className="issue-list">
        {issues(project).map((item) => (
          <article className="issue" key={item.role}>
            <b>{item.message}</b>
            <p>
              {item.role === ui.state.settings.role
                ? `这项配置属于当前电脑 ${ui.state.device.name}。`
                : `请到 ${ui.state.peer?.name || roleName(item.role) + "电脑"} 的服务页面处理。`}
            </p>
            <div className="actions">
              {item.role === ui.state.settings.role ? (
                <Button
                  size="small"
                  onClick={() =>
                    ui.open({
                      kind: item.type === "path" ? "bind" : "align",
                      project,
                    })
                  }
                >
                  {item.type === "path" ? "绑定本机路径" : "对齐本机分支"}
                </Button>
              ) : ui.state.peer?.publicUrl ? (
                <ButtonLink
                  href={ui.state.peer.publicUrl}
                  target="_blank"
                  rel="noreferrer"
                >
                  打开对端页面
                </ButtonLink>
              ) : (
                <small className="muted">
                  对端入口未填写，可在那台电脑的本机设置中登记。
                </small>
              )}
            </div>
          </article>
        ))}
      </div>
    </CenterForm>
  );
}
