import {
  useId,
  type LabelHTMLAttributes,
  type InputHTMLAttributes,
  type ComponentPropsWithRef,
} from "react";
import "./index.scss";

export default function Field({
  className = "",
  ...props
}: LabelHTMLAttributes<HTMLLabelElement>) {
  return <label className={"field " + className} {...props} />;
}

export function Input(props: ComponentPropsWithRef<"input">) {
  return <input {...props} />;
}

export function Checkbox(props: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className="check-target">
      <input type="checkbox" {...props} />
    </label>
  );
}

export function TextField({
  label,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  const id = useId();
  return (
    <Field htmlFor={id}>
      <span>
        {label}
        {props.required && (
          <span className="required-mark" aria-hidden="true">
            {" "}
            *
          </span>
        )}
      </span>
      <Input id={id} {...props} />
    </Field>
  );
}
