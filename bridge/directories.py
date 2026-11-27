"""Browse directories on the machine running the local service."""
import os
from pathlib import Path


def locations():
    if os.name == "nt":
        import ctypes
        drives = ctypes.windll.kernel32.GetLogicalDrives()
        return [f"{chr(65 + index)}:\\" for index in range(26) if drives & (1 << index)]
    return ["/", str(Path.home())]


def browse_directory(value=""):
    path = Path(value).expanduser() if value else Path.home()
    if not path.is_absolute():
        raise ValueError("请填写目录的绝对路径")
    try:
        path = path.resolve(strict=True)
        if not path.is_dir():
            raise ValueError("请选择文件夹")
        directories = []
        with os.scandir(path) as entries:
            for entry in entries:
                try:
                    if entry.is_dir():
                        directories.append({"name": entry.name, "path": str(Path(entry.path))})
                except OSError:
                    continue
    except (OSError, RuntimeError) as error:
        raise ValueError("目录无法访问，请检查路径及读取权限") from error
    directories.sort(key=lambda entry: entry["name"].casefold())
    return {"path": str(path), "parent": str(path.parent) if path.parent != path else None,
            "locations": locations(), "directories": directories}
