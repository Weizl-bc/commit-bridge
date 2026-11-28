import Badge from "../badge";
import Icon from "../icon";
import { statusLabels, statusTone } from "../../center-utils";
export function Branch({ name }: { name: string }) {
  return (
    <span className="branch">
      <Icon name="branch" />
      {name}
    </span>
  );
}
export function JobStatus({ status }: { status: string }) {
  return (
    <Badge className={statusTone(status)}>
      {statusLabels[status] || status}
    </Badge>
  );
}
export function Sha({ value }: { value?: string }) {
  return <code title={value}>{value ? value.slice(0, 12) : "等待获取"}</code>;
}
