import type { TableHTMLAttributes } from "react";
import "./index.scss";
export default function Table({
  className = "",
  ...props
}: TableHTMLAttributes<HTMLTableElement>) {
  return (
    <table role="table" className={"data-table " + className} {...props} />
  );
}
