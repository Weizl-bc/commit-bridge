import {
  IconGitBranch,
  IconBox,
  IconHistory,
  IconSettings,
  IconDeviceDesktop,
  IconFolder,
  IconPlus,
  IconSearch,
  IconArrowRight,
  IconArrowLeft,
  IconCheck,
  IconX,
  IconRefresh,
  IconUpload,
  IconDownload,
  IconInfoCircle,
  IconAlertTriangle,
  IconLink,
  IconHelp,
  IconTrash,
  IconChevronRight,
  IconCopy,
} from "@tabler/icons-react";
const icons = {
  branch: IconGitBranch,
  box: IconBox,
  history: IconHistory,
  settings: IconSettings,
  monitor: IconDeviceDesktop,
  folder: IconFolder,
  plus: IconPlus,
  search: IconSearch,
  arrow: IconArrowRight,
  back: IconArrowLeft,
  check: IconCheck,
  close: IconX,
  refresh: IconRefresh,
  push: IconUpload,
  download: IconDownload,
  info: IconInfoCircle,
  alert: IconAlertTriangle,
  link: IconLink,
  help: IconHelp,
  trash: IconTrash,
  chevron: IconChevronRight,
  copy: IconCopy,
};
export default function Icon({
  name,
  className = "",
}: {
  name: keyof typeof icons;
  className?: string;
}) {
  const Glyph = icons[name];
  return (
    <Glyph
      size={16}
      stroke={1.7}
      className={"icon " + className}
      aria-hidden="true"
    />
  );
}
