import type { FormEvent, ReactNode } from "react";
import { useCenter } from "../../context/center";
import Modal, { ModalBody, ModalFooter } from "../modal";
import { FormMessage } from "../feedback";
import Badge from "../badge";
import Icon from "../icon";
import { roleName } from "../../center-utils";
export function ComputerContext() {
  const { state } = useCenter();
  return (
    <div className="view-context">
      <Icon name="monitor" />
      <b>{state.device.name}</b>
      <Badge className="blue">{roleName(state.settings.role)}</Badge>
      <small>{state.device.system} · 当前电脑</small>
    </div>
  );
}
export default function CenterForm({
  title,
  description,
  children,
  footer,
  onSubmit,
  wide = false,
  localError,
}: {
  title: string;
  description?: string;
  children: ReactNode;
  footer: ReactNode;
  onSubmit?: (event: FormEvent<HTMLFormElement>) => void;
  wide?: boolean;
  localError?: string;
}) {
  const ui = useCenter();
  const content = (
    <>
      <ModalBody>
        {children}
        {(localError || ui.error) && (
          <FormMessage>{localError || ui.error}</FormMessage>
        )}
      </ModalBody>
      <ModalFooter>{footer}</ModalFooter>
    </>
  );
  return (
    <Modal title={title} description={description} close={ui.close} wide={wide}>
      {onSubmit ? <form onSubmit={onSubmit}>{content}</form> : content}
    </Modal>
  );
}
