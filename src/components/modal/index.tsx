import "./index.scss";
import {
  useEffect,
  useRef,
  useId,
  type ReactNode,
  type HTMLAttributes,
} from "react";
import { IconX } from "@tabler/icons-react";
import Button from "../button";
export default function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const node = ref.current!;
    node.showModal();
    return () => node.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={(event) => {
        event.stopPropagation();
        close();
      }}
      aria-labelledby={titleId}
    >
      <header className="dialog-head">
        <h2 id={titleId}>{title}</h2>
        <Button type="button" iconOnly onClick={close} aria-label="关闭弹窗">
          <IconX size={18} />
        </Button>
      </header>
      {children}
    </dialog>
  );
}

export function ModalBody(props: HTMLAttributes<HTMLDivElement>) {
  return <div className="dialog-body" {...props} />;
}

export function ModalFooter(props: HTMLAttributes<HTMLElement>) {
  return <footer className="form-foot" {...props} />;
}
