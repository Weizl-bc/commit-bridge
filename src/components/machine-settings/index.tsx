import { useState } from "react";
import type { State } from "../../types";
import Field from "../field";
import Select from "../select";
import DirectoryField from "../directory-field";
import { Alert } from "../feedback";

export default function MachineSettings({ state }: { state: State }) {
  const [role, setRole] = useState<"A" | "B">(state.settings.role);
  return (
    <>
      <dl className="details-list">
        <dt>正在配置的电脑</dt>
        <dd>
          <b>{state.device.name}</b> · {state.device.system}
        </dd>
      </dl>
      <Field>
        <span>此电脑的服务角色</span>
        <Select
          name="role"
          value={role}
          onChange={(event) => setRole(event.target.value as "A" | "B")}
        >
          <option value="B">开发端（提交代码、应用更新）</option>
          <option value="A">中转端（连接 GitLab、处理交接）</option>
        </Select>
      </Field>
      <Alert className="info">
        角色切换仅调整上方这台电脑的服务用途。每个角色各自保存仓库路径、共享目录和任务记录。
      </Alert>
      <DirectoryField
        key={role}
        computer={state.device.name}
        label={role === "A" ? "中转端共享目录" : "开发端共享目录"}
        name="share"
        defaultValue={state.profiles[role].share}
        required={false}
      />
    </>
  );
}
