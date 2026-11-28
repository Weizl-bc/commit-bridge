"""Start, stop or restart this checkout's local service."""
import argparse
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".data"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["start", "stop", "restart"])
    args = parser.parse_args()
    RUNTIME.mkdir(exist_ok=True)
    pidfile = RUNTIME / "service.pid"
    port = int(os.getenv("BRIDGE_PORT", "8765"))
    url = f"http://127.0.0.1:{port}/api/health"
    if args.action in ("stop", "restart") and pidfile.exists():
        pid = int(pidfile.read_text())
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                running = json.load(response)
            if running.get("pid") != pid:
                raise SystemExit("PID does not match this service. Check the listening instance before restarting.")
            os.kill(pid, signal.SIGTERM)
        except (ProcessLookupError, OSError):
            pass
        pidfile.unlink(missing_ok=True)
        time.sleep(1)
    if args.action == "stop":
        return
    try:
        with urllib.request.urlopen(url, timeout=1):
            print("Service already listening", url)
            return
    except OSError:
        pass
    log = (RUNTIME / "service.log").open("a", encoding="utf-8")
    env = {**os.environ, "BRIDGE_DATA": os.getenv("BRIDGE_DATA", str(RUNTIME))}
    public_origin_file = RUNTIME / "public-origin.txt"
    if "BRIDGE_PUBLIC_ORIGIN" not in env and public_origin_file.is_file():
        env["BRIDGE_PUBLIC_ORIGIN"] = public_origin_file.read_text(encoding="utf-8").strip()
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    process = subprocess.Popen([sys.executable, "-m", "bridge"], cwd=ROOT, stdout=log, stderr=log, env=env, **options)
    pidfile.write_text(str(process.pid))
    for _ in range(30):
        if process.poll() is not None:
            raise SystemExit("Service exited. Inspect .data/service.log")
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                result = json.load(response)
                if result["ok"] and result["scheduler"]:
                    pidfile.write_text(str(result["pid"]))
                    print("Healthy", url, "mode=" + result.get("mode", "unknown"))
                    return
        except OSError:
            time.sleep(.3)
    raise SystemExit("Health check timed out")


if __name__ == "__main__":
    main()
