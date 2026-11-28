import { useId, useRef, useState } from "react";
import { IconFolder } from "@tabler/icons-react";
import Button from "../button";
import Field, { Input } from "../field";
import DirectoryPicker from "../directory-picker";
import "./index.scss";

export default function DirectoryField({
  label,
  name,
  defaultValue = "",
  required = true,
  computer,
  onValueChange,
}: {
  label: string;
  name: string;
  defaultValue?: string;
  required?: boolean;
  computer?: string;
  onValueChange?: (value: string) => void;
}) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [initial, setInitial] = useState<string | null>(null);
  return (
    <div className="directory-field">
      <Field htmlFor={id}>
        <span>
          {label}
          {required && (
            <span className="required-mark" aria-hidden="true">
              {" "}
              *
            </span>
          )}
        </span>
      </Field>
      <div className="directory-control">
        <Input
          id={id}
          ref={input}
          name={name}
          defaultValue={defaultValue}
          required={required}
          aria-describedby={id + "-help"}
          onChange={(event) => onValueChange?.(event.target.value)}
        />
        <Button
          variant="secondary"
          onClick={() => setInitial(input.current?.value || "")}
        >
          <IconFolder size={16} />
          选择目录
        </Button>
      </div>
      <small id={id + "-help"}>
        {computer ? `浏览 ${computer} 的目录后确认` : "浏览本机目录后确认"}
        ，也可直接填写绝对路径。
      </small>
      {initial !== null && (
        <DirectoryPicker
          initial={initial}
          computer={computer}
          close={() => setInitial(null)}
          onChoose={(path) => {
            if (input.current) {
              input.current.value = path;
              onValueChange?.(path);
              input.current.focus();
            }
            setInitial(null);
          }}
        />
      )}
    </div>
  );
}
