#!/usr/bin/env python3
"""Command-line bridge between the Übersicht widgets and the local TaskFlow companion.

Übersicht widgets run in a WebView, whose fetch() sends an Origin header the companion
rejects on purpose. Shell commands send none, so widgets call this script instead, and the
companion token stays in the 0600 config file instead of widget JavaScript.
Every command prints one JSON line and exits 0, so widgets can always render a state.
"""
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

CONFIG = Path(os.environ.get("TASKFLOW_CONFIG",
                             Path.home() / "Library/Application Support/TaskFlowWidget/config.json"))


class Failure(Exception):
    pass


def load_config():
    try:
        if CONFIG.stat().st_mode & 0o077:
            raise Failure("config-permissions")  # Token readable by others: refuse to use it.
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Failure("not-installed")
    except ValueError:
        raise Failure("bad-config")


def call(config, method, path, body=None):
    port = int(config.get("port", 38471))
    raw = json.dumps(body or {}).encode() if method == "POST" else None
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        # http.client sends Host: 127.0.0.1:<port> and no Origin, as the companion requires.
        connection.request(method, path, body=raw, headers={
            "Authorization": "Bearer " + config["token"], "Content-Type": "application/json"})
        response = connection.getresponse()
        data = json.loads(response.read() or b"{}")
    except (OSError, ValueError):
        raise Failure("companion-offline")
    finally:
        connection.close()
    if response.status != 200:
        result = {"ok": False, "error": data.get("error") or f"http-{response.status}"}
        if isinstance(data.get("state"), dict):
            result["state"] = data["state"]
        return result
    return {"ok": True, "state": data}


def ask(prompt, hidden=False):
    script = ['on run argv',
              'display dialog (item 1 of argv) default answer "" with title "TaskFlow"'
              + (' with hidden answer' if hidden else ''),
              'return text returned of result', 'end run']
    args = ["osascript"] + [part for line in script for part in ("-e", line)] + [prompt]
    result = subprocess.run(args, capture_output=True, text=True, timeout=300)
    if result.returncode != 0:
        raise Failure("cancelled")
    return result.stdout.rstrip("\n")


def checked_id(value):
    try:
        return str(uuid.UUID(value))
    except (TypeError, ValueError):
        raise Failure("invalid-id")


def run(argv):
    command = argv[0] if argv else "state"
    if command == "open-web":
        url = load_config().get("web_url", "")
        if not url.startswith("https://"):
            raise Failure("no-web-url")
        subprocess.run(["open", url], check=False)
        return {"ok": True}
    config = load_config()
    if command == "state":
        return call(config, "GET", "/state")
    if command == "refresh":
        result = call(config, "POST", "/refresh")
        todos = call(config, "POST", "/todos/refresh")
        return todos if result["ok"] else result
    if command == "complete" and len(argv) == 2:
        return call(config, "POST", "/complete", {"id": checked_id(argv[1])})
    if command == "todo-toggle" and len(argv) == 3 and argv[2] in ("true", "false"):
        return call(config, "POST", "/todos/update",
                    {"id": checked_id(argv[1]), "completed": argv[2] == "true"})
    if command == "todo-add":
        title = (sys.stdin.read() if not sys.stdin.isatty() and len(argv) > 1 and argv[1] == "-"
                 else ask("เพิ่มรายการ Todo / New to-do")).strip()
        if not 1 <= len(title) <= 240:
            raise Failure("invalid-title")
        return call(config, "POST", "/todos/create", {"title": title})
    if command == "login":
        email = ask("อีเมล TaskFlow / TaskFlow email").strip()
        password = ask("รหัสผ่าน / Password", hidden=True)  # Never on argv: it would show in ps.
        if not email or not password:
            raise Failure("cancelled")
        return call(config, "POST", "/login", {"email": email, "password": password})
    if command == "logout":
        return call(config, "POST", "/logout")
    raise Failure("unknown-command")


def main():
    try:
        result = run(sys.argv[1:])
    except Failure as error:
        result = {"ok": False, "error": str(error)}
    except Exception:
        result = {"ok": False, "error": "unexpected"}  # Never print tracebacks that may hold data.
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
