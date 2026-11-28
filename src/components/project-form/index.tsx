import { useEffect, useRef, useState, type FormEvent } from "react";
import { useCenter } from "../../context/center";
import type { BranchList, Project } from "../../center-types";
import CenterForm, { ComputerContext } from "../center-form";
import Button from "../button";
import { TextField } from "../field";
import DirectoryField from "../directory-field";
import BranchSelect from "../branch-select";
import { Alert } from "../feedback";

export default function ProjectForm({ project }: { project?: Project }) {
  const ui = useCenter();
  const baseline = useRef(project).current;
  const [step, setStep] = useState(1);
  const [draft, setDraft] = useState({
    name: project?.name || "",
    remote: project?.remote || "",
    description: project?.description || "",
    path: "",
    branch: "",
  });
  const [branches, setBranches] = useState<BranchList>();
  const [error, setError] = useState("");
  const sequence = useRef(0);
  useEffect(
    () => () => {
      sequence.current++;
    },
    [],
  );
  const pathChanged = (path: string) => {
    if (path !== draft.path) {
      sequence.current++;
      setDraft((old) => ({ ...old, path, branch: "" }));
      setBranches(undefined);
    }
  };
  const readBranches = () =>
    void ui.run(async () => {
      const read = ++sequence.current;
      const result = await ui.api<BranchList>("/branches", "POST", {
        path: draft.path,
        remote: draft.remote,
      });
      if (read !== sequence.current) return;
      setBranches(result);
      setDraft((old) => ({
        ...old,
        branch: result.options.some((r) => r.name === old.branch)
          ? old.branch
          : result.current || result.options[0]?.name || "",
      }));
    });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    setError("");
    if (project) {
      void ui.run(async () => {
        await ui.api("/projects", "POST", { ...baseline, ...data, path: "" });
        ui.close();
      }, "项目资料已更新");
      return;
    }
    if (step === 1) {
      if (data.remote !== draft.remote) {
        sequence.current++;
        setBranches(undefined);
      }
      setDraft((old) => ({
        ...old,
        ...data,
        branch: data.remote !== old.remote ? "" : old.branch,
      }));
      setStep(2);
      return;
    }
    if (!branches?.options.some((row) => row.name === draft.branch)) {
      setError("请先读取当前仓库分支，并从列表中选择");
      return;
    }
    void ui.run(async () => {
      const result = await ui.api<{ id: string }>("/projects", "POST", draft);
      ui.navigate("repos", result.id);
    }, "项目已创建，请在另一台电脑绑定同一项目的本机目录");
  }
  return (
    <CenterForm
      title={project ? "项目设置" : "新建项目"}
      description="项目资料两端共用，本地目录由对应电脑维护。"
      onSubmit={submit}
      localError={error}
      footer={
        <>
          {project && (
            <Button
              variant="danger"
              onClick={() => ui.open({ kind: "remove", project })}
            >
              移除项目
            </Button>
          )}
          {!project && step === 2 && (
            <Button onClick={() => setStep(1)}>上一步</Button>
          )}
          <Button onClick={ui.close}>取消</Button>
          <Button type="submit" variant="primary" disabled={ui.busy}>
            {ui.busy
              ? "处理中…"
              : project
                ? "保存项目资料"
                : step === 1
                  ? "下一步：绑定本机"
                  : "创建并绑定本机"}
          </Button>
        </>
      }
    >
      {!project && (
        <div className="form-progress">
          <span className={step === 1 ? "current" : ""}>
            <i>1</i>项目资料
          </span>
          <span className={step === 2 ? "current" : ""}>
            <i>2</i>本机路径与分支
          </span>
        </div>
      )}
      {project || step === 1 ? (
        <div className="form-stack">
          <TextField
            label="项目名称"
            name="name"
            required
            maxLength={100}
            defaultValue={draft.name}
          />
          <TextField
            label="GitLab 仓库地址"
            name="remote"
            required
            defaultValue={draft.remote}
          />
          <small className="helper">
            项目标识自动从仓库地址识别；不同地址的项目请建立独立记录。
          </small>
          <TextField
            label="项目说明"
            name="description"
            defaultValue={draft.description}
            maxLength={500}
          />
        </div>
      ) : (
        <>
          <ComputerContext />
          <div className="form-stack">
            <Alert className="blue">
              为 {draft.name} 绑定 {ui.state.device.name} 上的本地仓库。
            </Alert>
            <DirectoryField
              label="本机仓库绝对路径"
              name="path"
              defaultValue={draft.path}
              computer={ui.state.device.name}
              onValueChange={pathChanged}
            />
            <BranchSelect
              data={branches}
              value={draft.branch}
              onChange={(branch) => setDraft((old) => ({ ...old, branch }))}
              onRead={readBranches}
              busy={ui.busy}
            />
            <Alert>
              另一端会自动看到同一条项目记录，再在那台电脑绑定目录并对齐分支。
            </Alert>
          </div>
        </>
      )}
    </CenterForm>
  );
}
