#!/usr/bin/env python3
"""Start the TaskFlow companion at login on macOS (current user only, no sudo)."""
import argparse
import os
from pathlib import Path
import plistlib
import subprocess
import sys

LABEL = "com.github.micosz.taskflow"
APP_DIR = Path.home() / "Library/Application Support/TaskFlowWidget"
PLIST = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"


def plist_bytes(python, bridge, config):
    # No StandardOutPath/ErrorPath: the companion must never log tokens or task text.
    return plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": [str(python), str(bridge), "--config", str(config)],
        "RunAtLoad": True,
        "KeepAlive": True,
        "ProcessType": "Background",
    })


def domain():
    return f"gui/{os.getuid()}"


def uninstall():
    subprocess.run(["launchctl", "bootout", f"{domain()}/{LABEL}"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    PLIST.unlink(missing_ok=True)


def install(bridge, config, python=sys.executable):
    if not config.exists():
        raise SystemExit(f"Missing {config}; run the TaskFlow installer first.")
    uninstall()  # Replace an older agent cleanly.
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    PLIST.write_bytes(plist_bytes(Path(python).resolve(), Path(bridge).resolve(), Path(config).resolve()))
    subprocess.run(["launchctl", "bootstrap", domain(), str(PLIST)], check=True)


def main():
    if sys.platform != "darwin":
        raise SystemExit("This helper is for macOS.")
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["install", "uninstall"])
    parser.add_argument("--bridge", type=Path,
                        default=Path(__file__).resolve().parent.parent / "kde-widget/bridge.py")
    parser.add_argument("--config", type=Path, default=APP_DIR / "config.json")
    args = parser.parse_args()
    if args.action == "install":
        install(args.bridge, args.config)
    else:
        uninstall()


if __name__ == "__main__":
    main()
