"""Start on the computer that owns the Git working copies."""
import argparse
import asyncio
from getpass import getpass
import os
from pathlib import Path
import httpx
from ..api import create_app
from ..center.transport import HttpMailbox
from ..device import describe
from ..store import Store
from . import DEFAULT_DATA
from .client import CONNECTION, client, connection, enroll, request
from .worker import listen


DEFAULT_ROOT = DEFAULT_DATA / "agent"


async def show_pair_code(remote, device, url):
    result = await request(remote, "pair-code")
    print(f"电脑 {device['name']}（{device['id'][:8]}）\n打开 {url} 并输入本次配对码：{result['code']}\n配对码 10 分钟内有效。", flush=True)


async def run_agent(root, url=None, enrollment_key=None, announce_code=True):
    app = create_app(root, background=False)
    async with app.router.lifespan_context(app):
        center = app.state.workspace
        device = center.device()
        if not url and not center.store.get(CONNECTION, "connection"):
            url = input("服务器首页地址：")
        credentials = connection(center.store, url)
        async with client(credentials, device["id"]) as remote:
            if not credentials["registered"] or enrollment_key:
                key = enrollment_key or getpass("开发端邀请码或服务器加入密钥：")
                await enroll(remote, center.store, credentials, device, key)
            center.attach_portal(HttpMailbox(credentials["url"], credentials["token"], center.root, device=device["id"]), "B")
            center.start()
            app.state.scheduler.start()
            if announce_code:
                try:
                    await show_pair_code(remote, device, credentials["url"])
                except httpx.RequestError:
                    print("服务器暂不可达。恢复连接后可运行 pair 命令获取配对码。", flush=True)
            await listen(remote, app)


async def renew_code(root):
    store = Store(root)
    credentials = connection(store, None, existing_only=True)
    device = describe(store)
    async with client(credentials, device["id"]) as remote:
        await show_pair_code(remote, device, credentials["url"])


def main():
    parser = argparse.ArgumentParser(description="Commit Bridge 本机服务")
    parser.add_argument("action", choices=["start", "pair"], nargs="?", default="start")
    parser.add_argument("--server", help="服务器首页地址")
    args = parser.parse_args()
    root = Path(os.getenv("BRIDGE_DATA", str(DEFAULT_ROOT)))
    try:
        if args.action == "pair":
            asyncio.run(renew_code(root))
        else:
            asyncio.run(run_agent(root, args.server or os.getenv("BRIDGE_PORTAL_URL"),
                                  os.getenv("BRIDGE_ENROLLMENT_KEY")))
    except KeyboardInterrupt:
        print("本机服务已停止。")
    except (ValueError, RuntimeError) as error:
        raise SystemExit(str(error)) from None
    except (httpx.RequestError, EOFError):
        raise SystemExit("无法注册本机服务，请检查服务器连接或运行参数。") from None


if __name__ == "__main__":
    main()
