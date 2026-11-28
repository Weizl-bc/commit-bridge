import type { BranchList } from "../../center-types";
import { useId } from "react";
import Select from "../select";
import Button from "../button";
import Badge from "../badge";
import Icon from "../icon";
export default function BranchSelect({
  data,
  value,
  onChange,
  onRead,
  busy,
}: {
  data?: BranchList;
  value: string;
  onChange: (value: string) => void;
  onRead: () => void;
  busy: boolean;
}) {
  const selected = data?.options.find((row) => row.name === value);
  const id = useId();
  return (
    <div className="form-stack">
      <div className="field">
        <label htmlFor={id}>
          统一同步分支 <span aria-hidden="true">*</span>
        </label>
        <div className="field-controls">
          <Select
            id={id}
            name="branch"
            required
            disabled={busy || !data?.options.length}
            value={value}
            onChange={(e) => onChange(e.target.value)}
          >
            <option value="">
              {data ? "请选择已有分支" : "先选择仓库目录，再读取分支"}
            </option>
            {data?.options.map((row) => (
              <option key={row.name} value={row.name}>
                {row.name} ·{" "}
                {row.A && row.B
                  ? "两端已有"
                  : row.gitlab
                    ? "GitLab 已知分支"
                    : "本机 / 对端已有"}
              </option>
            ))}
          </Select>
          <Button disabled={busy} onClick={onRead}>
            <Icon name="refresh" className={busy ? "spinning" : ""} />
            {data ? "刷新分支列表" : "读取现有分支"}
          </Button>
        </div>
      </div>
      <p className="form-note">
        列表来自当前电脑 Git 仓库及对端最近上报的分支，不会直接创建新分支。
      </p>
      {selected && (
        <div className="actions">
          <Badge className={selected.B ? "green" : ""}>
            开发端{selected.B ? "已有" : "待检出 / 绑定"}
          </Badge>
          <Badge className={selected.A ? "green" : ""}>
            中转端{selected.A ? "已有" : "待检出 / 绑定"}
          </Badge>
          <Badge className={selected.gitlab ? "blue" : ""}>
            GitLab{selected.gitlab ? "已有记录" : "暂无记录"}
          </Badge>
        </div>
      )}
    </div>
  );
}
