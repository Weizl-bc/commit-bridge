"""Enable or disable startup after the current user logs in."""
import argparse
import hashlib
import os
import plistlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABEL = "commit-bridge-" + hashlib.sha256(str(ROOT).encode()).hexdigest()[:10]


def configure(enable):
    executable = sys.executable
    entry = ROOT / "scripts" / "manage.py"
    if sys.platform == "win32":
        startup = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
        target = startup / (LABEL + ".vbs")
        if enable:
            startup.mkdir(parents=True, exist_ok=True)
            command = f'"{executable}" "{entry}" start'
            literal = command.replace('"', '""')
            target.write_text('Set shell = CreateObject("WScript.Shell")\n'
                              f'shell.Run "{literal}", 0, False\n', encoding="utf-16")
        else:
            target.unlink(missing_ok=True)
    elif sys.platform == "darwin":
        target = Path.home() / "Library" / "LaunchAgents" / (LABEL + ".plist")
        if enable:
            target.parent.mkdir(parents=True, exist_ok=True)
            settings = {"Label": LABEL, "ProgramArguments": [executable, str(entry), "start"],
                        "RunAtLoad": True, "WorkingDirectory": str(ROOT)}
            target.write_bytes(plistlib.dumps(settings))
            subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(target)], check=True)
        else:
            subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"], check=True)
            target.unlink(missing_ok=True)
    else:
        raise SystemExit("登录后自启动目前支持 Windows 和 macOS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["enable", "disable"])
    configure(parser.parse_args().action == "enable")
