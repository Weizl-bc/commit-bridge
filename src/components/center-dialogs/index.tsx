import { useEffect, useState } from "react";
import { useCenter } from "../../context/center";
import { api as legacyApi } from "../../api";
import type { State as LegacyState } from "../../types";
import { formatTime, roleName, taskName } from "../../center-utils";
import ProjectForm from "../project-form";
import {
  BindingDialog,
  BranchDialog,
  AlignDialog,
  IssuesDialog,
} from "../binding-dialogs";
import SyncDialog from "../sync-dialog";
import { FetchDialog, TaskDialog, DiffDialog } from "../task-dialogs";
import CenterForm, { ComputerContext } from "../center-form";
import Button from "../button";
import { Alert } from "../feedback";

function LegacyTasks() {
  const ui = useCenter();
  const [data, setData] = useState<LegacyState>();
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    legacyApi<LegacyState>("/state", "GET", undefined, ui.state.settings.role)
      .then((value) => {
        if (live) setData(value);
      })
      .catch((e) => {
        if (live) setError(e.message);
      });
    return () => {
      live = false;
    };
  }, []);
  return (
    <CenterForm
      title="旧版任务记录"
      description="按当前电脑角色归档保留，新任务在仓库中心发起。"
      wide
      localError={error}
      footer={<Button onClick={ui.close}>关闭</Button>}
    >
      <ComputerContext />
      {data ? (
        data.tasks.length ? (
          data.tasks.map((task) => (
            <section className="dialog-section" key={task.id}>
              <h3>
                {task.type === "upload" ? "同步推送" : "获取更新"} ·{" "}
                {formatTime(task.created)}
              </h3>
              <p className="mono">{task.id}</p>
              {task.items.map((item) => (
                <p key={item.key}>
                  {item.name} · {item.status}
                  {item.error ? " · " + item.error : ""}
                </p>
              ))}
            </section>
          ))
        ) : (
          <p>当前角色没有旧版任务。</p>
        )
      ) : (
        <p role="status">正在读取历史记录…</p>
      )}
    </CenterForm>
  );
}
function ConfirmDialog() {
  const ui = useCenter();
  const [confirmed, setConfirmed] = useState(false);
  const spec = ui.dialog!;
  const job = ui.state.tasks.find((t) => t.id === spec.taskId);
  const project = ui.state.projects.find((p) => p.id === spec.project?.id);
  const remove = spec.kind === "remove";
  return (
    <CenterForm
      title={remove ? "移除项目" : "取消任务"}
      description={
        remove
          ? project?.name
          : job
            ? taskName(job) + " · " + job.projectName
            : "任务已不存在"
      }
      footer={
        <>
          <Button onClick={ui.close}>返回</Button>
          <Button
            variant="danger"
            disabled={!confirmed || ui.busy || (remove ? !project : !job)}
            onClick={() =>
              void ui.run(
                async () => {
                  if (remove && project) {
                    await ui.api(`/projects/${project.id}`, "DELETE", {
                      revision: project.revision,
                    });
                    ui.navigate("repos");
                  } else if (job) {
                    await ui.api(`/tasks/${job.id}/cancel`, "POST");
                    ui.open({ kind: "task", taskId: job.id });
                  }
                },
                remove
                  ? "项目已移除，本机代码文件保留"
                  : "取消请求已提交，状态以中转端确认结果为准",
              )
            }
          >
            {remove ? "确认移除项目" : "确认取消任务"}
          </Button>
        </>
      }
    >
      <Alert>
        {remove
          ? "移除仓库中心的项目资料，另一端连接后也会更新；电脑上的仓库文件和已有任务记录保留。"
          : "中转端确认前显示取消中。如果推送已经完成，会保留实际结果；取消不会撤销 Git 提交。"}
      </Alert>
      <label className="check-line">
        <input
          type="checkbox"
          checked={confirmed}
          onChange={(event) => setConfirmed(event.target.checked)}
        />
        {remove ? "我确认移除该项目的共同配置" : "我确认取消这次任务的后续步骤"}
      </label>
    </CenterForm>
  );
}
function HelpDialog() {
  const ui = useCenter();
  const hosted = ui.state.settings.mode === "portal";
  return (
    <CenterForm
      title="使用说明"
      description="两台电脑运行各自的服务，共用一条项目记录。"
      wide
      footer={<Button onClick={ui.close}>知道了</Button>}
    >
      <ComputerContext />
      <div className="form-stack">
        <section>
          <h3>1. 连接两台电脑</h3>
          <p>
            {hosted
              ? "部署网页的电脑使用中转端身份。每台开发电脑启动本机服务，打开同一网址，选择开发端并输入这台电脑生成的配对码。页面顶部会显示绑定的电脑和角色。"
              : "分别在本机设置中选择开发端和中转端。共享目录模式下，两端选择同一个共享位置。服务连接模式下，在中转端生成密钥，再把地址和密钥填到开发端。"}
          </p>
        </section>
        <section>
          <h3>2. 建立项目与绑定目录</h3>
          <p>
            在任一端新建项目，从真实仓库读取分支。另一端自动看到该项目后，绑定自己的本地仓库绝对路径。路径仅在对应电脑修改，origin
            必须指向同一仓库。
          </p>
        </section>
        <section>
          <h3>3. 同步并推送</h3>
          <p>
            两端检出统一分支。在开发端点击“同步并推送”，已有提交保留原说明；需要提交的文件勾选后填写新提交说明。确认后自动封存提交、传输、更新中转端目录、推送并核对
            GitLab。
          </p>
        </section>
        <section>
          <h3>4. 获取最新代码与异常恢复</h3>
          <p>
            开发端点击“获取最新代码”，由中转端获取 GitLab
            版本并回传。开发端工作区干净且历史可快进时自动更新。有本地改动或分叉时保留文件，在
            Git 工具完成处理后通过任务中的“继续 / 检查”核验。
          </p>
          <p>
            对端离线时排队，恢复连接后继续。任务在后台持久保存；失败重试沿用本次提交编号。任务记录提供真实步骤、提交号与错误。
          </p>
        </section>
        {!hosted && (
          <section>
            <h3>服务连接部署</h3>
            <p>
              中转端启动时通过 <code>BRIDGE_HOST</code>{" "}
              设置开发端可访问的监听地址；默认只监听本机。端口由{" "}
              <code>BRIDGE_PORT</code> 设置，默认
              8765。网络访问由部署环境负责提供，配置后使用“检查连接配置”验证。
            </p>
          </section>
        )}
        <Alert className="blue">
          当前电脑 {ui.state.device.name} 正在运行
          {roleName(ui.state.settings.role)}服务。远程打开页面，目录选择与 Git
          操作仍发生在这台电脑。
        </Alert>
      </div>
    </CenterForm>
  );
}
export default function Dialogs() {
  const ui = useCenter();
  const spec = ui.dialog!;
  const project =
    ui.state.projects.find((p) => p.id === spec.project?.id) || spec.project;
  const job = ui.state.tasks.find((t) => t.id === spec.taskId);
  switch (spec.kind) {
    case "create":
      return <ProjectForm />;
    case "edit":
      return project && <ProjectForm project={project} />;
    case "bind":
      return project && <BindingDialog project={project} />;
    case "branch":
      return project && <BranchDialog project={project} />;
    case "align":
      return project && <AlignDialog project={project} />;
    case "issues":
      return project && <IssuesDialog project={project} />;
    case "sync":
      return project && <SyncDialog project={project} />;
    case "fetch":
      return project && <FetchDialog project={project} />;
    case "task":
      return job ? (
        <TaskDialog job={job} />
      ) : (
        <CenterForm
          title="任务状态"
          footer={<Button onClick={ui.close}>关闭</Button>}
        >
          <p>任务已不存在于当前角色，请刷新任务记录。</p>
        </CenterForm>
      );
    case "diff":
      return job && <DiffDialog job={job} />;
    case "remove":
    case "cancel":
      return <ConfirmDialog />;
    case "legacy":
      return <LegacyTasks />;
    default:
      return <HelpDialog />;
  }
}
