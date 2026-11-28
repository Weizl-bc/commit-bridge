import { useEffect, useRef, useState } from "react";
import { IconFolder, IconArrowUp } from "@tabler/icons-react";
import { api } from "../../api";
import Modal, { ModalBody, ModalFooter } from "../modal";
import Button from "../button";
import Field, { TextField } from "../field";
import Select from "../select";
import { EmptyState, FormMessage } from "../feedback";
import "./index.scss";

interface Listing {
  path: string;
  parent: string | null;
  locations: string[];
  directories: { name: string; path: string }[];
}

export default function DirectoryPicker({
  initial,
  computer,
  onChoose,
  close,
}: {
  initial: string;
  computer?: string;
  onChoose: (path: string) => void;
  close: () => void;
}) {
  const [listing, setListing] = useState<Listing>();
  const [address, setAddress] = useState(initial);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const sequence = useRef(0);
  async function load(path: string) {
    const current = ++sequence.current;
    setLoading(true);
    setError("");
    try {
      const result = await api<Listing>(
        "/directories?path=" + encodeURIComponent(path),
      );
      if (current === sequence.current) {
        setListing(result);
        setAddress(result.path);
      }
    } catch (failure) {
      if (current === sequence.current)
        setError(failure instanceof Error ? failure.message : "目录读取失败");
    } finally {
      if (current === sequence.current) setLoading(false);
    }
  }
  useEffect(() => {
    void load(initial);
    return () => {
      sequence.current++;
    };
  }, [initial]);
  return (
    <Modal title="选择目录" close={close}>
      <ModalBody>
        <div className="directory-chooser">
          {computer && <p className="muted">正在浏览 {computer} 上的文件夹</p>}
          <div className="directory-address">
            <TextField
              label="目录地址"
              value={address}
              onChange={(event) => setAddress(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  void load(address);
                }
              }}
            />
            <Button disabled={loading} onClick={() => void load(address)}>
              打开
            </Button>
          </div>
          <div className="directory-toolbar">
            <Field>
              <span className="visually-hidden">磁盘或位置</span>
              <Select
                aria-label="磁盘或位置"
                value=""
                disabled={loading}
                onChange={(event) => void load(event.target.value)}
              >
                <option value="">切换磁盘或位置</option>
                {listing?.locations.map((path) => (
                  <option key={path} value={path}>
                    {path}
                  </option>
                ))}
              </Select>
            </Field>
            <Button
              disabled={loading || !listing?.parent}
              onClick={() => listing?.parent && void load(listing.parent)}
            >
              <IconArrowUp size={16} />
              上一级
            </Button>
            <Button disabled={loading} onClick={() => void load("")}>
              用户目录
            </Button>
          </div>
          {error && <FormMessage>{error}</FormMessage>}
          <div
            className="folder-list"
            aria-busy={loading}
            aria-label="文件夹列表"
          >
            {loading ? (
              <p role="status" className="folder-loading">
                正在读取文件夹…
              </p>
            ) : listing?.directories.length ? (
              listing.directories.map((folder) => (
                <Button
                  key={folder.path}
                  variant="text"
                  className="folder-row"
                  onClick={() => void load(folder.path)}
                >
                  <IconFolder size={18} />
                  <span>{folder.name}</span>
                </Button>
              ))
            ) : (
              !error && <EmptyState>暂无子目录，可选择当前目录</EmptyState>
            )}
          </div>
          <p className="directory-current">
            当前目录 <span className="mono">{listing?.path || "尚未选择"}</span>
          </p>
        </div>
      </ModalBody>
      <ModalFooter>
        <Button onClick={close}>取消选择</Button>
        <Button
          variant="primary"
          disabled={loading || !!error || !listing || address !== listing.path}
          onClick={() => listing && onChoose(listing.path)}
        >
          选择此目录
        </Button>
      </ModalFooter>
    </Modal>
  );
}
