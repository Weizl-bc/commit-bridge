import "./index.scss";
import type { HTMLAttributes } from "react";
export function Alert({
  className = "",
  ...props
}: HTMLAttributes<HTMLDivElement>) {
  return <div className={"banner " + className} role="alert" {...props} />;
}
export function EmptyState(props: HTMLAttributes<HTMLDivElement>) {
  return <div className="empty" role="status" {...props} />;
}

export function FormMessage(props: HTMLAttributes<HTMLParagraphElement>) {
  return <p className="form-message" role="alert" {...props} />;
}
