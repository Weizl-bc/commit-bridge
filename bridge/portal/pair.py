"""Issue a relay browser pairing code or a one-time developer invitation."""
import argparse
import os
from pathlib import Path
from ..store import Store
from . import DEFAULT_DATA
from .registry import issue_invitation, issue_pair_code


def main():
    parser = argparse.ArgumentParser(description="中转电脑配对与开发端邀请")
    parser.add_argument("--invite", action="store_true", help="邀请一台开发电脑加入服务器")
    args = parser.parse_args()
    root = Path(os.getenv("BRIDGE_DATA", str(DEFAULT_DATA)))
    if not (root / "bridge.db").is_file():
        raise SystemExit("请先启动服务器模式，或将 BRIDGE_DATA 指向服务器的数据目录。")
    store = Store(root)
    device = store.get("portal-config", "host")
    if not device:
        raise SystemExit("请先在这台电脑以服务器模式启动 Commit Bridge。")
    if args.invite:
        print(f"开发端一次性邀请码：{issue_invitation(store)}\n请在开发电脑的本机服务终端输入，10 分钟内有效。")
        return
    code = issue_pair_code(store, device)
    print(f"中转电脑（{device[:8]}）的本次配对码：{code}\n请在服务器页面输入，10 分钟内有效。")


if __name__ == "__main__":
    main()
