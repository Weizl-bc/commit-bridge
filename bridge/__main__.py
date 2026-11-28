import os
import uvicorn
from .api import create_app

if __name__ == "__main__":
    uvicorn.run(create_app(), host=os.getenv("BRIDGE_HOST", "127.0.0.1"), port=int(os.getenv("BRIDGE_PORT", "8765")))
