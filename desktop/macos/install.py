#!/usr/bin/env python3
"""Install the TaskFlow Übersicht widgets and companion for the current Mac user (no sudo)."""
import argparse
import base64
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import urllib.parse

HERE = Path(__file__).resolve().parent
# Release zips ship bridge.py next to this file; a checkout keeps it in desktop/kde-widget.
BRIDGE_DIR = HERE if (HERE / "bridge.py").exists() else HERE.parent / "kde-widget"
sys.path.insert(0, str(BRIDGE_DIR))
from bridge import save_private  # noqa: E402
import launch_agent  # noqa: E402

APP_DIR = launch_agent.APP_DIR
CONFIG = APP_DIR / "config.json"
WIDGETS = Path.home() / "Library/Application Support/Übersicht/widgets"
WEB_URL = "https://taskflow-ruddy-one.vercel.app/"


def read_env(path):
    # Parse KEY=value lines only; never execute .env.local.
    env = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip().removeprefix("export ")
            if "=" in line and not line.startswith("#"):
                key, value = line.split("=", 1)
                env[key.strip()] = value.strip().strip("\"'")
    return env


def public_config(previous):
    bundled = HERE / "public-config.json"
    if bundled.exists():
        data = json.loads(bundled.read_text(encoding="utf-8"))
        url, key = data.get("url", ""), data.get("key", "")
    else:
        env = {**read_env(HERE.parent.parent / ".env.local"), **os.environ}
        url = env.get("NEXT_PUBLIC_SUPABASE_URL") or previous.get("url", "")
        key = (env.get("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY") or env.get("NEXT_PUBLIC_SUPABASE_ANON_KEY")
               or previous.get("key", ""))
    url = url.rstrip("/")
    parts = urllib.parse.urlparse(url)
    if parts.scheme != "https" or not parts.netloc or parts.path or parts.query or parts.username or not key:
        raise SystemExit("Need the public Supabase URL (HTTPS origin) and publishable key.")
    if not key.startswith("sb_publishable_"):
        # A desktop client must never hold a secret/service-role key.
        try:
            role = json.loads(base64.urlsafe_b64decode(key.split(".")[1] + "==")).get("role")
        except (ValueError, IndexError):
            role = None
        if role != "anon":
            raise SystemExit("Only a public publishable/anon key is allowed.")
    return url, key


def find_uebersicht():
    for base in (Path("/Applications"), Path.home() / "Applications"):
        if (base / "Übersicht.app").exists():
            return True
    return False


def write_widget(target, python, ctl):
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(HERE / "taskflow.widget", target)
    (target / "lib/paths.js").write_text(
        "// Written by install.py.\n"
        f"export const PYTHON = {json.dumps(str(python))};\n"
        f"export const CTL = {json.dumps(str(ctl))};\n", encoding="utf-8")


def uninstall(widgets, purge):
    launch_agent.uninstall()
    shutil.rmtree(widgets / "taskflow.widget", ignore_errors=True)
    shutil.rmtree(APP_DIR / "app", ignore_errors=True)
    if purge:
        shutil.rmtree(APP_DIR, ignore_errors=True)
    print("Removed the TaskFlow widgets and companion. Cloud tasks are untouched."
          + ("" if purge else " Local sign-in and cache were kept (use --purge to erase them)."))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web-url", help=f"Deployed TaskFlow URL (default {WEB_URL})")
    parser.add_argument("--widgets-dir", type=Path, default=WIDGETS, help="Übersicht widgets folder")
    parser.add_argument("--no-notifications", action="store_true")
    parser.add_argument("--uninstall", action="store_true")
    parser.add_argument("--purge", action="store_true", help="With --uninstall, also erase sign-in and cache")
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("This installer is for macOS.")
    if args.uninstall:
        return uninstall(args.widgets_dir, args.purge)
    if args.purge:
        parser.error("--purge requires --uninstall")
    if not find_uebersicht():
        raise SystemExit("Install Übersicht first: https://tracesof.net/uebersicht/ "
                         "(or: brew install --cask ubersicht), open it once, then run this again.")

    previous = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    url, key = public_config(previous)
    web_url = args.web_url or previous.get("web_url") or WEB_URL
    if not web_url.startswith("https://"):
        parser.error("--web-url must start with https://")
    launch_agent.uninstall()  # Stop the old companion before touching its files.
    if previous.get("url") and previous["url"] != url:
        # A different Supabase project must never reuse the old account or cache.
        shutil.rmtree(APP_DIR / "state", ignore_errors=True)
    save_private(CONFIG, {"url": url, "key": key, "token": previous.get("token") or secrets.token_urlsafe(32),
                          "port": previous.get("port", 38471), "web_url": web_url,
                          "notifications": not args.no_notifications})
    app = APP_DIR / "app"
    app.mkdir(parents=True, exist_ok=True, mode=0o700)
    for name in ("taskflow_ctl.py", "launch_agent.py"):
        shutil.copy2(HERE / name, app / name)
    shutil.copy2(BRIDGE_DIR / "bridge.py", app / "bridge.py")
    python = Path(sys.executable).resolve()
    args.widgets_dir.mkdir(parents=True, exist_ok=True)
    write_widget(args.widgets_dir / "taskflow.widget", python, app / "taskflow_ctl.py")
    launch_agent.install(app / "bridge.py", CONFIG, python)
    subprocess.run(["osascript", "-e", 'tell application id "tracesOf.Uebersicht" to refresh'],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    print("Installed. The TaskFlow widgets are on your desktop: click “เข้าสู่ระบบ / Sign in” on one of them.")


if __name__ == "__main__":
    main()
