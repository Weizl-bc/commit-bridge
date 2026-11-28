import os
import uvicorn


def app_for_mode():
    mode = os.getenv("BRIDGE_MODE", "portal").strip().lower()
    if mode == "portal":
        from .portal.app import create_portal
        return create_portal()
    if mode == "local":
        from .api import create_app
        return create_app()
    raise ValueError("BRIDGE_MODE 请选择 portal（共享网页）或 local（单机）")

if __name__ == "__main__":
    uvicorn.run(app_for_mode(), host=os.getenv("BRIDGE_HOST", "127.0.0.1"), port=int(os.getenv("BRIDGE_PORT", "8765")))
