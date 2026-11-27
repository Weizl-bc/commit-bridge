import "./index.scss";
import type { HTMLAttributes } from "react";
export default function Panel({
  className = "",
  ...props
}: HTMLAttributes<HTMLElement>) {
  return <section className={"panel " + className} {...props} />;
}
export function PanelHeader(props: HTMLAttributes<HTMLDivElement>) {
  return <div className="panel-head" {...props} />;
}

export function PanelBody(props: HTMLAttributes<HTMLDivElement>) {
  return <div className="panel-body" {...props} />;
}
