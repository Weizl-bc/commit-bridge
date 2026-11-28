import os
import uvicorn


def app_for_mode():
    if os.getenv("BRIDGE_MODE") == "portal":
        from .portal.app import create_portal
        return create_portal()
    from .api import create_app
    return create_app()

if __name__ == "__main__":
    uvicorn.run(app_for_mode(), host=os.getenv("BRIDGE_HOST", "127.0.0.1"), port=int(os.getenv("BRIDGE_PORT", "8765")))
