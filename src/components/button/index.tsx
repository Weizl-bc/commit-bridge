import type { ButtonHTMLAttributes, AnchorHTMLAttributes } from "react";
import "./index.scss";

type Props = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?:
    "default" | "primary" | "secondary" | "danger" | "text" | "navigation";
  size?: "default" | "small";
  iconOnly?: boolean;
};

export default function Button({
  variant = "default",
  size = "default",
  iconOnly = false,
  className = "",
  type = "button",
  ...props
}: Props) {
  const base =
    variant === "text"
      ? "text-btn"
      : variant === "navigation"
        ? "nav-button"
        : "btn";
  return (
    <button
      type={type}
      className={[
        base,
        variant,
        size === "small" && "compact",
        iconOnly && "icon-only",
        className,
      ]
        .filter(Boolean)
        .join(" ")}
      {...props}
    />
  );
}

export function ButtonLink({
  variant = "default",
  className = "",
  ...props
}: AnchorHTMLAttributes<HTMLAnchorElement> & { variant?: "default" | "text" }) {
  return (
    <a
      className={(variant === "text" ? "text-btn " : "btn ") + className}
      {...props}
    />
  );
}
