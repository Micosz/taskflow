#!/usr/bin/env python3
"""Portable Windows / non-KDE Linux widget. No third-party Python runtime libraries."""
import argparse
import calendar
import datetime as dt
import json
import math
import os
from pathlib import Path
import queue
import random
import shutil
import sys
import threading
import tempfile
import time
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox
import webbrowser

# The release builder ships only the bridge source, never an installed account folder.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kde-widget"))
from bridge import Workspace, CloudError, save_private
from stage import Motion, Scene, Sprites, Surface, clamp, ease_in_out, ease_out, mix, spring

WEB_URL = "https://taskflow-ruddy-one.vercel.app/"
SETTINGS_KEYS = {"task_geometry", "calendar_geometry", "todo_geometry", "language", "theme", "motion", "layout"}

# The web app's notebook palettes (src/app/notebook.css): paper, ink, olive and a red margin rule,
# in its light theme and its dark theme. apply_theme() swaps these module-level colours.
THEMES = {
    "light": dict(PAPER="#fdfaf4", FIELD="#fffdf8", INK="#232d2d", QUIET="#56615c", FAINT="#a59d8e",
                  RULE="#e6dfd2", EDGE="#c7bca9", OLIVE="#526641", OLIVE_DARK="#43553a", OLIVE_INK="#fdfcf7",
                  WASH="#e7ebdc", MARGIN="#e88b77", WARM_INK="#843d28", WARM_WASH="#fae3cf"),
    "dark": dict(PAPER="#121613", FIELD="#1a201b", INK="#f1efe7", QUIET="#b8bfb3", FAINT="#7a8276",
                 RULE="#262d25", EDGE="#3d4739", OLIVE="#b7c6a9", OLIVE_DARK="#a3b394", OLIVE_INK="#152112",
                 WASH="#253024", MARGIN="#965e53", WARM_INK="#f6c4a9", WARM_WASH="#422e22"),
}

# Light sources of the painted background, per theme: the moon, its dark side, stars and fireflies.
SCENES = {
    "light": dict(name="light", moon="#f3cd86", moon_shade="#b9ae93", star="#d9b777", light="#e0a45c", light_low=0.05, light_high=0.34),
    "dark": dict(name="dark", moon="#f0ead2", moon_shade="#56634f", star="#e8ecd9", light="#ecdc8e", light_low=0.03, light_high=0.62),
}


def apply_theme(name):
    globals().update(THEMES.get(name, THEMES["light"]))


apply_theme("light")
SANS = "Leelawadee UI" if sys.platform == "win32" else "Noto Sans Thai"
SERIF = "Georgia"

TH_MONTHS = ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."]
TH_MONTHS_FULL = ["มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน",
                  "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม"]
TH_DAYS = ["จ.", "อ.", "พ.", "พฤ.", "ศ.", "ส.", "อา."]
TH_DAYS_FULL = ["วันจันทร์", "วันอังคาร", "วันพุธ", "วันพฤหัสบดี", "วันศุกร์", "วันเสาร์", "วันอาทิตย์"]
EN_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def data_dir():
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "TaskFlowWidget"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "taskflow-portable"


def bundled_config():
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return json.loads((base / "public-config.json").read_text(encoding="utf-8"))


def read_settings(path):
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return {k: v for k, v in raw.items() if k in SETTINGS_KEYS and isinstance(v, str)}
    except (OSError, ValueError, AttributeError):
        return {}


def install_windows():
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        raise RuntimeError("Install.cmd is for the packaged Windows executable.")
    import winreg
    target = data_dir() / "TaskFlowWidget.exe"
    target.parent.mkdir(parents=True, exist_ok=True)
    if Path(sys.executable).resolve() != target.resolve():
        shutil.copy2(sys.executable, target)
    # Current-user startup only. Uninstall.cmd removes this exact value.
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
        winreg.SetValueEx(key, "TaskFlowWidget", 0, winreg.REG_SZ, '"' + str(target) + '"')
    os.startfile(target)


def uninstall_windows():
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
        try:
            winreg.DeleteValue(key, "TaskFlowWidget")
        except FileNotFoundError:
            pass
    messagebox.showinfo("TaskFlow", "Startup disabled. Close TaskFlow, then delete %LOCALAPPDATA%\\TaskFlowWidget to remove the app. Cloud data is retained.")


COURSE_INKS = ["#9676b6", "#76916f", "#6085ac", "#b87986", "#b97e61", "#ac8b4f", "#638d8e"]


def course_ink(category):
    """The colour the website gives this course (src/features/courses/course-stationery.ts)."""
    value = 0
    for char in category.split(" — ")[0].strip().lower():
        value = (value * 31 + ord(char)) & 0xFFFFFFFF
    return COURSE_INKS[value % len(COURSE_INKS)]


def system_animations():
    """Respect Windows' "Animation effects" switch until the user chooses in Settings."""
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        shown = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(shown), 0)  # SPI_GETCLIENTAREAANIMATION
        return bool(shown.value)
    except Exception:
        return True


def no_taskbar_button(win):
    """Ask Tk itself for the tool window style. A frameless window starts with it, but Tk drops it on the first
    change of -alpha, and fading the widgets in then put a button with Tk's feather on the taskbar."""
    if sys.platform == "win32":
        win.attributes("-toolwindow", True)


def use_own_icon(root):
    """TaskFlow's icon instead of Tk's feather wherever Windows still shows one, such as native title bars."""
    if sys.platform == "win32":
        try:
            from tray_windows import icon_file
            root.iconbitmap(default=str(icon_file()))
        except (ImportError, tk.TclError):
            pass  # Decoration only.


def top_level_handle(win):
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32")
    user32.GetAncestor.restype, user32.GetAncestor.argtypes = wintypes.HWND, [wintypes.HWND, wintypes.UINT]
    return user32.GetAncestor(win.winfo_id(), 2)  # GA_ROOT


def soften_window(win, edge, dark, frameless):
    """Windows 11 rounds the corners and tints the edge; older Windows ignores this and gets a plain border."""
    if sys.platform != "win32":
        return
    rounded = False
    try:
        import ctypes
        from ctypes import wintypes
        win.update_idletasks()
        handle = top_level_handle(win)
        dwm = ctypes.WinDLL("dwmapi").DwmSetWindowAttribute
        dwm.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

        def assign(attribute, number):
            value = ctypes.c_int(number)
            return dwm(handle, attribute, ctypes.byref(value), 4) == 0
        assign(20, int(dark))  # DWMWA_USE_IMMERSIVE_DARK_MODE, for the settings title bar
        rounded = assign(33, 2)  # DWMWA_WINDOW_CORNER_PREFERENCE = round
        red, green, blue = (int(edge[i:i + 2], 16) for i in (1, 3, 5))
        assign(34, red | green << 8 | blue << 16)  # DWMWA_BORDER_COLOR
    except Exception:
        pass  # Decoration only.
    if frameless and not rounded:
        win.configure(highlightthickness=1, highlightbackground=edge, highlightcolor=edge)


def window_covered(win):
    """True while a maximised or full-screen app hides this widget's monitor, so its background can rest."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32")
        for function in (user32.GetForegroundWindow, user32.MonitorFromWindow):
            function.restype = ctypes.c_void_p
        user32.MonitorFromWindow.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        user32.IsZoomed.argtypes = [ctypes.c_void_p]
        user32.GetClassNameW.argtypes = [ctypes.c_void_p, wintypes.LPWSTR, ctypes.c_int]
        front, mine = user32.GetForegroundWindow(), top_level_handle(win)
        if not front or user32.MonitorFromWindow(front, 2) != user32.MonitorFromWindow(mine, 2):
            return False
        name = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(front, name, 64)
        if name.value in ("Progman", "WorkerW", "TkTopLevel"):
            return False  # The desktop itself, or one of our own windows.
        if user32.IsZoomed(front):
            return True
        outer, inner = wintypes.RECT(), wintypes.RECT()
        user32.GetWindowRect(front, ctypes.byref(outer))
        user32.GetWindowRect(mine, ctypes.byref(inner))
        return outer.left <= inner.left and outer.top <= inner.top and outer.right >= inner.right and outer.bottom >= inner.bottom
    except Exception:
        return False


SIDE, TOP, BAR = 18, 74, 36  # Side margin, where the content starts, height of the bottom toolbar.


class Pane:
    """One widget window: a painted scene with the header, content and toolbar drawn over it."""

    def __init__(self, app, kind, title, subtitle, setting, default):
        self.app, self.kind, self.subtitle, self.setting = app, kind, subtitle, setting
        self.motion, self.sprites, self.tr = app.motion, app.sprites, app.tr
        self.size, self.known = (0, 0), None
        self.tops = {}      # Task or todo id -> where its row was, so rows glide when the list changes.
        self.widgets = []   # Real Tk entries sitting on the canvas.
        self.covered, self.spinning, self.fresh = False, False, True
        self.clock_text, self.lead = None, None
        self.holding, self.generation = 0, 0  # Rows on their way out; and a counter that keeps old row tags apart.

        win = self.win = tk.Toplevel(app.root)
        win.withdraw()
        win.title(title)
        win.configure(bg=PAPER)
        win.minsize(320, 420)
        if app.frameless:
            # No title bar, no taskbar button and not always-on-top: other apps cover it like a desktop widget.
            win.overrideredirect(True)
            no_taskbar_button(win)
        try:
            win.geometry(app.settings.get(setting, default))
        except tk.TclError:
            app.settings.pop(setting, None)
            win.geometry(default)
        # Framed fallback: native title bars retain move/resize/minimize and never force always-on-top over games.
        # Frameless: ignore Alt+F4 so the widgets close only from the tray menu.
        win.protocol("WM_DELETE_WINDOW", (lambda: None) if app.frameless else app.close)

        self.main = Surface(self.motion, self.sprites, win, PAPER)
        self.main.cv.pack(fill="both", expand=True)
        self.list = Surface(self.motion, self.sprites, self.main.cv, PAPER)
        theme = SCENES["dark" if app.dark else "light"]
        plant = {"tasks": "olive", "calendar": None, "todo": "grass"}[kind]
        offset = {"tasks": 0, "calendar": 360, "todo": 720}[kind]
        self.scene = Scene(app, self.main, plant, offset, theme, moon=kind == "calendar")
        self.scene.paused = lambda: self.covered or app.hidden
        self.main.cv.bind("<Configure>", self.on_configure)
        if not app.frameless:  # Frameless windows save when a drag ends, so moves made by Windows itself are not remembered.
            win.bind("<Configure>", lambda event: self.save_geometry() if event.widget == win else None)
        for surface in (self.main, self.list):
            surface.cv.bind("<Motion>", self.follow, add="+")
            surface.cv.bind("<Leave>", lambda _: setattr(self.scene, "pointer", None), add="+")
        if kind == "calendar":
            self.scene.set_day(app.selected)
            self.motion.ambient.append(self.pulse)

    def save_geometry(self):
        self.app.settings[self.setting] = self.win.geometry()

    def moved(self):
        """Keep a new place at once: signing out or shutting down never reaches close()."""
        self.win.update_idletasks()
        self.save_geometry()
        self.app.save_settings()

    def hold(self):
        """Locked layout: go back if a resolution change, a monitor or another program moved this window."""
        saved = self.app.settings.get(self.setting)
        if self.app.locked and saved and self.win.state() == "normal" and self.win.geometry() != saved:
            self.win.geometry(saved)

    def destroy(self):
        self.scene.close()
        if self.pulse in self.motion.ambient:
            self.motion.ambient.remove(self.pulse)
        self.win.destroy()

    def follow(self, event):
        self.scene.pointer = (event.x_root - self.win.winfo_rootx(), event.y_root - self.win.winfo_rooty())

    def on_configure(self, event):
        size = (event.width, event.height)
        if size == self.size or size[0] < 50:
            return
        self.size = size
        self.main.width, self.main.height = size
        self.scene.resize(*size)
        if self.known is None:
            self.draw("first")
        else:  # Repaint once the drag pauses; the scene itself already follows the corner.
            if getattr(self, "resizing", None):
                self.win.after_cancel(self.resizing)
            self.resizing = self.win.after(40, lambda: self.draw("resize"))

    # ---- parts --------------------------------------------------------------------------

    def text(self, surface, x, y, text, size=10, fill=None, weight="normal", group="ui", tags=(), **options):
        font = self.app.face(size, weight, options.pop("family", None), options.pop("slant", "roman"), options.pop("overstrike", False))
        return surface.text(x, y, text, font, fill or INK, tags=(group, *tags), **options)

    def panel(self, surface, x, y, width, height, radius, group="ui", tags=(), behind=False, **look):
        """A rounded card that can fade. behind=True slips it under text that is already drawn."""
        def draw(level=1.0):
            faded = dict(look, alpha=look.get("alpha", 1.0) * level, line_alpha=look.get("line_alpha", 1.0) * level)
            return self.sprites.panel(width, height, radius, **faded)
        item = surface.image(x, y, draw(), tags=(group, *tags), fade=draw)
        if behind:
            surface.cv.tag_raise(item, "scene")
        return item

    def button(self, surface, x, y, text, command, kind="quiet", size=9, height=28, pad=10, anchor="w", width=None, icon=None, group="ui", tags=(), scrolls=False):
        """A text and/or icon button centred on y. Returns its items and width."""
        fills = {"primary": (OLIVE, OLIVE_DARK, 1.0, 1.0), "outline": (WASH, WASH, 0.0, 0.95), "quiet": (WASH, WASH, 0.0, 0.95)}[kind]
        inks = {"primary": (OLIVE_INK, OLIVE_INK), "outline": (INK, INK), "quiet": (QUIET, INK)}[kind]
        line = EDGE if kind == "outline" else None
        face = self.app.face(size, "bold" if kind == "primary" else "normal")
        text_width, icon_size = face.measure(text) if text else 0, 17
        width = width or round(pad * 2 + text_width + (icon_size if icon else 0) + (5 if icon and text else 0))
        left = round(x - width if anchor == "e" else x - width / 2 if anchor == "center" else x)
        cv, glow = surface.cv, [0.0]

        def back(level=1.0):
            hover = glow[0]
            return self.sprites.panel(width, height, 9 if kind != "primary" else 10, mix(fills[0], fills[1], hover), (fills[2] + (fills[3] - fills[2]) * hover) * level, line, level)

        def front(level=1.0):
            return self.sprites.icon(icon, mix(inks[0], inks[1], round(glow[0] * 4) / 4), icon_size, alpha=level)
        items = [surface.image(left, y - height / 2, back(), tags=(group, *tags), fade=back)]
        inner = left + (width - text_width - (icon_size if icon else 0) - (5 if icon and text else 0)) / 2
        if icon:
            items.append(surface.image(inner, y - icon_size / 2, front(), tags=(group, *tags), fade=front))
            inner += icon_size + 5
        if text:
            items.append(surface.text(inner, y, text, face, inks[0], anchor="w", tags=(group, *tags)))

        def hover(on):
            start = glow[0]

            def step(t):
                glow[0] = round((start + ((1.0 if on else 0.0) - start) * t) * 6) / 6
                cv.itemconfigure(items[0], image=back())
                if icon:
                    cv.itemconfigure(items[1], image=front())
                if text:
                    cv.itemconfigure(items[-1], fill=mix(inks[0], inks[1], glow[0]))
                    if icon == "out":  # The arrow leans the way it points.
                        lean = 2 * glow[0]
                        cv.coords(items[1], inner - icon_size - 5 + lean, y - icon_size / 2 - lean)
            self.motion.run(0.16, step, key=(surface, items[0]))
        down = [0]

        def press(offset):
            for item in items:
                cv.move(item, 0, offset - down[0])
            down[0] = offset
        surface.spot((left, y - height / 2, left + width, y + height / 2), command, enter=lambda: hover(True), leave=lambda: hover(False),
                     press=lambda _: press(1.5), release=lambda _: press(0), group=group, scrolls=scrolls)
        return items, width

    def check(self, surface, x, y, done, command, row_hover, group="ui", tags=()):
        """A round checkbox: the ring previews its tick on hover and pops full of olive when ticked."""
        cv, state = surface.cv, {"p": 1.0 if done else 0.0, "h": 0.0, "size": 20}
        disc = surface.image(x, y, self.sprites.panel(1, 1, 0), anchor="center", tags=(group, *tags))
        mark = surface.image(x, y, self.sprites.panel(1, 1, 0), anchor="center", tags=(group, *tags))

        def ring(level=1.0):
            p, h = state["p"], state["h"]
            return self.sprites.panel(state["size"], state["size"], state["size"] / 2, mix(WASH, OLIVE_DARK if done and h else OLIVE, p), max(p, h * 0.8) * level,
                                      mix(EDGE, OLIVE, max(p, h)), level, 1.5)

        def tick(level=1.0):
            p, h = state["p"], state["h"]
            return self.sprites.tick(20, OLIVE_INK if p >= 0.5 else OLIVE, p if p else h, level)

        def paint():
            cv.itemconfigure(disc, image=ring())
            cv.itemconfigure(mark, image=tick())
        surface.faders[disc], surface.faders[mark] = ring, tick
        paint()

        def hover(on):
            row_hover(on)
            start = state["h"]

            def step(t):
                state["h"] = round((start + ((1.0 if on else 0.0) - start) * t) * 6) / 6
                paint()
            self.motion.run(0.18, step, key=(surface, disc))

        def pop():
            self.motion.stop((surface, disc))

            def step(t):
                state["p"] = clamp(round(t * 8) / 8)
                state["size"] = 20 + round(5 * math.sin(math.pi * clamp(t)))
                paint()
            self.motion.run(0.34, step, ease=ease_out)
        surface.spot((x - 14, y - 14, x + 14, y + 14), lambda: command(pop), enter=lambda: hover(True), leave=lambda: hover(False), group=group, scrolls=surface is self.list)

    def burst(self, surface, x, y):
        """Olive leaves fall from a finished task; seeds float up from a finished reminder."""
        if not self.motion.enabled:
            return
        rise = self.kind == "todo"
        bits = []
        for i in range(11):
            angle = random.uniform(-2.9, -0.25)
            speed = random.uniform(46, 118)
            item = surface.cv.create_image(x, y, tags=("fx", "content"))
            bits.append((item, math.cos(angle) * speed * (0.8 if rise else 1), math.sin(angle) * speed * (0.55 if rise else 1), random.uniform(0, 360), random.uniform(-420, 420),
                         mix(OLIVE, INK if i % 3 == 0 else OLIVE_DARK, 0.35)))
        sprites, cv, seed = self.sprites, surface.cv, SCENES["dark" if self.app.dark else "light"]["light"]

        def step(t):
            for item, vx, vy, turn, spin, colour in bits:
                drop = -34 * t * t if rise else 128 * t * t
                cv.coords(item, x + vx * t + (6 * math.sin(t * 9 + turn) if rise else 0), y - surface.scroll + vy * t + drop)
                cv.itemconfigure(item, image=sprites.glow(9, seed, round(0.95 * (1 - t), 1), core=0.3) if rise else sprites.leaf(colour, turn + spin * t, 1 - t ** 3))
        self.motion.run(1.0, step, ease=lambda t: t, done=lambda: cv.delete("fx"))

    def strike(self, surface, item, tags):
        """Draw a pen stroke through every line of a title."""
        box, height = surface.cv.bbox(item), self.app.face(10, "bold").metrics("linespace")
        lines = max(1, round((box[3] - box[1]) / height))
        step_y = (box[3] - box[1]) / lines
        for index in range(lines):
            y = box[1] + step_y * (index + 0.56)
            line = surface.cv.create_line(box[0], y, box[0], y, fill=OLIVE, width=2, capstyle="round", tags=tags)
            self.motion.run(0.26, lambda t, line=line, y=y: surface.cv.coords(line, box[0], y + 1, box[0] + (box[2] - box[0]) * t, y - 1),
                            delay=0.1 + index * 0.12, ease=ease_in_out)

    def message(self, surface, x, y, text, width=240):
        item = self.text(surface, x, y, text, 10, QUIET, anchor="center", justify="center", width=width, tags=("content",))
        surface.appear([item], delay=0.12)

    # ---- frame: header, toolbar, dragging -----------------------------------------------

    def draw_frame(self, first):
        surface, cv, (width, height) = self.main, self.main.cv, self.size
        surface.clear("frame")
        # Header: the web's wordmark with its red margin rule, and what this widget shows beneath it.
        rule = cv.create_line(SIDE + 1, 18, SIDE + 1, 58, fill=MARGIN, width=2, tags="frame")
        face = self.app.face(15, "bold", "Segoe UI")
        task = surface.text(SIDE + 12, 14, "Task", face, INK, tags="frame")
        flow = surface.text(SIDE + 12 + face.measure("Task"), 14, "Flow", face, OLIVE, tags="frame")
        caption = self.text(surface, SIDE + 13, 14 + face.metrics("linespace"), self.tr(*self.subtitle), 9, QUIET, group="frame")
        if self.app.frameless and not self.app.locked:
            self.draggable()
        # Toolbar: a frosted strip, so the buttons stay readable over the hills and grass.
        middle = height - 12 - BAR / 2
        bar = self.panel(surface, 12, height - 12 - BAR, width - 24, BAR, 13, group="frame", fill=PAPER, alpha=0.80, line=EDGE, line_alpha=0.55)
        parts = [bar]
        parts += self.button(surface, 17, middle, self.tr("เปิดเว็บ", "Open web"), lambda: webbrowser.open(WEB_URL), icon="out", group="frame")[0]
        right = width - (32 if self.app.frameless else 17)
        for icon, text, command in (("settings", "", self.app.preferences), (None, "EN" if self.app.thai else "TH", self.app.toggle_language),
                                    ("sun" if self.app.dark else "moon", "", self.app.toggle_theme), ("sync", "", lambda: self.app.submit(self.app.sync_all))):
            items, used = self.button(surface, right, middle, text, command, icon=icon, pad=7, anchor="e", group="frame")
            if icon == "sync":
                self.sync_icon = items[1]
            parts += items
            right -= used + 1
        if self.app.frameless and not self.app.locked:
            self.resize_grip(width, height)
        if first:
            self.motion.run(0.5, lambda t: cv.coords(rule, SIDE + 1, 18, SIDE + 1, 18 + 40 * t), delay=0.1)
            surface.appear([task, flow], delay=0.12, dx=-8, dy=0)
            surface.appear([caption], delay=0.22, dx=-8, dy=0)
            surface.appear(parts, delay=0.3, dy=12)

    def draggable(self):
        win = self.win

        def press(event):
            win._drag_offset = (event.x_root - win.winfo_x(), event.y_root - win.winfo_y())
            self.app.fade_window(win, 0.9, 0.12)

        def drag(event):
            dx, dy = win._drag_offset
            win.geometry(f"+{event.x_root - dx}+{event.y_root - dy}")

        def release(_):
            self.app.fade_window(win, 1.0, 0.2)
            self.moved()
        self.main.spot((0, 0, self.size[0], TOP - 8), press=press, drag=drag, release=release, cursor="fleur", group="frame")

    def resize_grip(self, width, height):
        win, cv = self.win, self.main.cv
        for offset in (0, 4, 8):
            cv.create_line(width - 27 + offset, height - 19, width - 18, height - 28 + offset, fill=FAINT, tags="frame")

        def press(event):
            win._resize_start = (event.x_root, event.y_root, win.winfo_width(), win.winfo_height())

        def drag(event):
            x, y, start_width, start_height = win._resize_start
            min_width, min_height = win.minsize()
            win.geometry(f"{max(min_width, start_width + event.x_root - x)}x{max(min_height, start_height + event.y_root - y)}")
        self.main.spot((width - 32, height - 33, width, height), press=press, drag=drag, release=lambda _: self.moved(), cursor="size_nw_se", group="frame")

    def spin(self):
        """Turn the sync icon for as long as work is running, always finishing the turn."""
        if self.spinning or not self.motion.enabled or not hasattr(self, "sync_icon"):
            return
        self.spinning = True

        def step(t):
            self.main.cv.itemconfigure(self.sync_icon, image=self.sprites.icon("sync", OLIVE if t < 1 else QUIET, 17, turn=360 * t))

        def finished():
            self.spinning = False
            if self.app.busy:
                self.spin()
        self.motion.run(0.9, step, ease=ease_in_out, done=finished)

    # ---- content ------------------------------------------------------------------------

    def signature(self):
        app = self.app
        shared = (app.state["signedIn"], app.error, app.thai, dt.date.today())
        if not app.state["signedIn"]:
            return shared + (app.busy,)
        if self.kind == "todo":
            return shared + (json.dumps(app.todos()), app.show_completed)
        extra = (app.selected, app.month) if self.kind == "calendar" else ()
        return shared + (json.dumps(app.tasks()),) + extra

    def update(self, reason="state"):
        """Redraw only when something this widget shows has changed, so the 30 second sync never flickers."""
        if self.known is None:
            return  # Not mapped yet; the first <Configure> draws it.
        now = self.signature()
        if reason == "state":
            if now == self.known or self.holding:
                return  # Nothing new, or a finished row is still leaving and will redraw when it has gone.
            if now[0] != self.known[0]:
                reason = "first"
        self.draw(reason)

    def draw(self, reason):
        first = reason == "first"
        previous_error = self.known[1] if self.known else ""
        refocus = self.win.focus_get() in self.widgets
        if first or reason in ("resize", "language"):
            self.draw_frame(first)
        for widget in self.widgets:
            widget.destroy()
        self.widgets = []
        self.known = self.signature()
        keep_month = self.kind == "calendar" and reason in ("pick", "state") and self.app.state["signedIn"] and self.main.cv.find_withtag("month")
        self.main.clear("ui")
        if not keep_month:
            self.main.clear("month") if reason not in ("next", "previous") else None
        self.bottom = self.size[1] - 12 - BAR - 8
        self.draw_error(previous_error)
        if not self.app.state["signedIn"]:
            self.main.clear("month")
            self.list.cv.place_forget()
            if self.kind == "tasks":
                self.draw_login(first)
            else:
                self.message(self.main, self.size[0] / 2, self.size[1] * 0.42, self.tr("เข้าสู่ระบบใน widget TaskFlow ก่อน", "Sign in in the TaskFlow widget first."))
            return
        if self.kind == "tasks":
            self.draw_heading(self.tr("งานที่ยังไม่เสร็จ", "Unfinished work"), len(self.app.tasks()), reason)
            self.draw_tasks(TOP + 32, self.app.tasks(), reason, hero=True)
        elif self.kind == "calendar":
            self.draw_calendar(reason, keep_month)
        else:
            self.draw_todos(reason, refocus)
        self.sprites.sweep([surface.cv for pane in self.app.panes for surface in (pane.main, pane.list)])

    def draw_heading(self, title, count, reason):
        surface = self.main
        item = self.text(surface, SIDE, TOP, title, 11, weight="bold")
        face = self.app.face(9, "bold")
        width = max(22, face.measure(str(count)) + 14)
        x, y = surface.cv.bbox(item)[2] + 9, TOP + self.app.face(11, "bold").metrics("linespace") / 2
        badge = self.panel(surface, x, y - 10, width, 20, 10, fill=mix(WASH, OLIVE, 0.14))
        number = self.text(surface, x + width / 2, y, str(count), 9, OLIVE, "bold", anchor="center")
        if reason == "first":
            surface.appear([item, badge, number], delay=0.2)
        elif count != getattr(self, "count", count):  # The number rolls when it changes.
            surface.appear([number], dy=8 if count < self.count else -8, seconds=0.3)
        self.count = count

    def draw_error(self, previous):
        error = self.app.error
        if not error:
            return
        width = self.size[0] - 24
        item = self.text(self.main, 26, 0, error, 9, WARM_INK, width=width - 28, tags=("error",))
        box = self.main.cv.bbox(item)
        height = box[3] - box[1] + 16
        self.bottom -= height + 4
        self.main.cv.move(item, 0, self.bottom + 12 - box[1])
        self.panel(self.main, 12, self.bottom + 4, width, height, 10, tags=("error",), behind=True, fill=WARM_WASH, alpha=0.95)
        if error != previous:
            items = self.main.cv.find_withtag("error")
            self.main.appear(items, dy=14, seconds=0.3)
            swing = [0.0]

            def shake(t):
                offset = 7 * math.sin(t * math.pi * 5) * (1 - t)
                for item in items:
                    self.main.cv.move(item, offset - swing[0], 0)
                swing[0] = offset
            self.motion.run(0.45, shake, delay=0.25, ease=lambda t: t)

    def open_list(self, top):
        """Place the scrolling list between `top` and the toolbar and paint the scene behind it."""
        surface = self.list
        self.generation += 1
        x, width, height = 10, self.size[0] - 20, max(10, round(self.bottom - top))
        surface.clear("ui")
        surface.width, surface.height = width, height
        surface.cv.place(x=x, y=top, width=width, height=height)
        self.scene.attach(surface, x, top)
        return surface, width

    def close_list(self, surface, y, tops, items, reason):
        """Settle a freshly drawn list: rows that were already there glide, new ones fade in one after another."""
        surface.set_reach(y + 6, EDGE, keep=reason in ("state", "resize", "language"))
        if reason != "resize":
            order = 0
            for key, group in items.items():
                if key in self.tops and reason == "state":
                    shift = self.tops[key] - tops[key]
                    if abs(shift) > 1:
                        surface.slide(group, 0, shift, 0.42, ease=ease_out)
                else:
                    surface.appear(group, delay=(0.28 if reason == "first" else 0.04) + 0.06 * min(order, 7), dy=0 if reason == "language" else 12)
                    order += 1
        self.tops = tops

    def draw_tasks(self, top, tasks, reason, hero=False):
        self.clock_text = None
        surface, width = self.open_list(top)
        if not tasks:
            self.tops = {}
            self.message(surface, width / 2, min(surface.height * 0.42, 120), self.tr("ไม่มีงานค้าง พักได้เลย", "Nothing due. Enjoy the break.") if hero
                         else self.tr("ไม่มีงานในวันนี้", "Nothing on this day"))
            surface.set_reach(0, EDGE)
            return
        if hero and self.lead != tasks[0]["id"]:  # A row that grows into the large card fades in instead of gliding.
            self.lead = tasks[0]["id"]
            self.tops.pop(self.lead, None)
        y, tops, items = 2, {}, {}
        for index, task in enumerate(tasks):
            tag = f"row{self.generation}-{index}"
            tops[task["id"]] = y
            y += self.draw_task(surface, task, y, width, tag, hero and index == 0, index == len(tasks) - 1)
            items[task["id"]] = surface.cv.find_withtag(tag)
        self.close_list(surface, y, tops, items, reason)

    def row_highlight(self, surface, y, width, height, tag):
        level = [0.0]
        item = surface.image(0, y, self.sprites.panel(width, height, 10, WASH, 0.0), tags=("ui", "content", tag))
        surface.cv.tag_raise(item, "scene")

        def hover(on):
            start = level[0]

            def step(t):
                level[0] = start + ((1.0 if on else 0.0) - start) * t
                surface.cv.itemconfigure(item, image=self.sprites.panel(width, height, 10, WASH, round(level[0] * 6) / 6 * 0.6))
            self.motion.run(0.18, step, key=(surface, item))
        return hover

    def draw_task(self, surface, task, y, width, tag, hero, last):
        cv, tags = surface.cv, ("content", tag)
        inset = 12 if hero else 8
        left, right = inset + 32, width - inset - 4
        cursor = y + (13 if hero else 9)
        title = self.text(surface, left, cursor, task["title"], 12 if hero else 10, weight="bold", width=right - left, tags=tags)
        check_y = cursor + self.app.face(12 if hero else 10, "bold").metrics("linespace") / 2
        cursor = cv.bbox(title)[3] + (6 if hero else 2)
        when, relative, colour = self.app.due(task)
        if hero:
            self.clock_text = (surface, task, left, cursor, tag)
            cursor += self.draw_countdown(surface, task, left, cursor, tag) + 5
        line = self.app.face(9).metrics("linespace")
        date = self.text(surface, left, cursor, when, 9, QUIET, tags=tags)
        x = cv.bbox(date)[2] + 8
        if not hero:
            x = cv.bbox(self.text(surface, x, cursor, relative, 9, colour, "bold", tags=tags))[2] + 8
        if task.get("category"):
            self.course_pill(surface, x, cursor + line / 2, right, task["category"], tags)
        cursor += line
        if task.get("description"):
            note = self.text(surface, left, cursor + 3, task["description"], 9, QUIET, width=right - left, tags=tags)
            cursor = cv.bbox(note)[3]
        height = cursor - y + (13 if hero else 9)
        if hero:
            self.panel(surface, 0, y, width, height, 14, tags=tags, behind=True, fill=mix(PAPER, WASH, 0.7), alpha=0.82, line=EDGE, line_alpha=0.7)
            hover = lambda _on: None
        else:
            hover = self.row_highlight(surface, y, width, height, tag)
            if not last:
                cv.create_line(left, y + height, width - 8, y + height, fill=RULE, tags=("ui", *tags))
        surface.spot((0, y, width, y + height), enter=lambda: hover(True), leave=lambda: hover(False), cursor="", group="ui", scrolls=True)
        self.check(surface, inset + 12, check_y, False, lambda pop: self.finish(surface, task["id"], title, inset + 12, check_y, tag, pop), hover, tags=tags)
        return height + (8 if hero else 1)

    def course_pill(self, surface, x, y, right, category, tags):
        name, face = category.split(" — ")[0].strip(), self.app.face(8, "bold")
        ink = course_ink(category)
        room = right - x - 16
        if room < 24:
            return
        while face.measure(name) > room and len(name) > 1:
            name = name[:-2] + "…"
        width = face.measure(name) + 16
        self.panel(surface, x, y - 9, width, 18, 9, tags=tags, fill=ink, alpha=0.26 if self.app.dark else 0.20)
        self.text(surface, x + width / 2, y, name, 8, mix(ink, INK, 0.45), "bold", anchor="center", tags=tags)

    def draw_countdown(self, surface, task, x, y, tag, before=None):
        """Time left on the first task, in large figures. Changed figures roll in when the minute turns."""
        parts, late = self.app.countdown(task)
        big, small = self.app.face(21, "normal", SERIF), self.app.face(9)
        base = y + big.metrics("ascent")
        for index, (number, unit) in enumerate(parts):
            figure = surface.text(x, base + big.metrics("descent"), number, big, WARM_INK if late else OLIVE, anchor="sw", tags=("ui", "content", tag, "clock"))
            if before and (len(before) != len(parts) or before[index] != (number, unit)):
                surface.appear([figure], dy=9, seconds=0.35)
            x += big.measure(number) + 5
            surface.text(x, base + small.metrics("descent"), unit, small, QUIET, anchor="sw", tags=("ui", "content", tag, "clock"))
            x += small.measure(unit) + 9
        self.clock_parts = parts
        return big.metrics("linespace")

    def minute(self):
        """Called every second; redraws the countdown only when its figures change."""
        if self.known and self.known[3] != dt.date.today():
            self.draw("first")
        elif self.clock_text and self.app.countdown(self.clock_text[1])[0] != self.clock_parts:
            surface, task, x, y, tag = self.clock_text
            surface.cv.delete("clock")
            self.draw_countdown(surface, task, x, y - surface.scroll, tag, before=self.clock_parts)

    def finish(self, surface, key, title, x, y, tag, pop, todo=None):
        """Tick, strike through, scatter, then let the row go while the change is saved."""
        app = self.app
        if key in app.leaving:
            return
        app.leaving.add(key)
        self.holding += 1
        pop()
        self.motion.later(0.12, lambda: self.burst(surface, x, y))
        self.strike(surface, title, ("ui", "content", tag))

        def leave():
            items = surface.cv.find_withtag(tag)
            surface.fade(items, 0.28, out=True, done=settle)
            surface.slide(items, 18, 0, 0.28, start_shifted=False)

        def settle():
            self.holding -= 1
            if key in app.leaving:  # Still being saved; hide it until the answer arrives.
                if todo is None:
                    app.done.add(key)
                else:
                    app.flipped[key] = not todo["completed"]
            app.render()
        self.motion.later(0.62, leave)

        def saved():
            app.done.discard(key)
            app.flipped.pop(key, None)
            app.leaving.discard(key)
        action = (lambda: app.workspace.complete(key)) if todo is None else (lambda: app.workspace.save_todo(todo_id=key, completed=not todo["completed"]))
        app.submit(action, saved, queue=True)

    def draw_login(self, first):
        app, surface, width = self.app, self.main, self.size[0]
        items = [self.text(surface, SIDE, 128, self.tr("เข้าสู่ระบบ", "Sign in"), 15, weight="bold"),
                 self.text(surface, SIDE, 158, self.tr("ใช้บัญชีเดียวกับเว็บ TaskFlow", "Use your TaskFlow web account"), 9, QUIET)]
        items.append(self.text(surface, SIDE, 192, self.tr("อีเมล", "Email"), 9, QUIET))
        email = self.entry(surface, SIDE, 212, width - SIDE * 2, app.email_draft)
        items.append(self.text(surface, SIDE, 262, self.tr("รหัสผ่าน", "Password"), 9, QUIET))
        password = self.entry(surface, SIDE, 282, width - SIDE * 2, show="•")

        def login():
            mail, secret = email.get().strip(), password.get()
            if not mail or not secret or app.busy:
                return
            password.delete(0, "end")

            def sign_in():
                app.workspace.login(mail, secret)
                return app.workspace.sync_todos()
            app.submit(sign_in)
            app.render()
        email.bind("<Return>", lambda _: password.focus_set())
        password.bind("<Return>", lambda _: login())
        label = self.tr("กำลังเข้าสู่ระบบ…", "Signing in…") if app.busy else self.tr("เข้าสู่ระบบ", "Sign in")
        items += self.button(surface, SIDE, 354, label, login, kind="primary", size=10, height=40, width=width - SIDE * 2)[0]
        if first:
            for index, item in enumerate(items):
                surface.appear([item], delay=0.2 + 0.05 * index)

    def entry(self, surface, x, y, width, variable=None, hint=None, **options):
        """A text field whose outline warms to olive while it has the focus."""
        height, level = 38, [0.0]

        def back(shown=1.0):
            return self.sprites.panel(width, height, 10, FIELD, shown, mix(EDGE, OLIVE, level[0]), shown, 1 + round(level[0], 1) * 0.6)
        item = surface.image(x, y, back(), tags=("ui",), fade=back)
        field = tk.Entry(surface.cv, bg=FIELD, fg=INK, insertbackground=OLIVE, relief="flat", bd=0, highlightthickness=0,
                         selectbackground=OLIVE, selectforeground=OLIVE_INK, font=self.app.face(10), textvariable=variable, **options)
        surface.cv.create_window(x + 12, y + 6, window=field, anchor="nw", width=width - 24, height=height - 12, tags="ui")
        self.widgets.append(field)
        note = tk.Label(field, text=hint, bg=FIELD, fg=QUIET, font=self.app.face(10), bd=0, padx=0, pady=0, cursor="xterm") if hint else None

        def show_hint(*_):
            if note:
                note.place(x=0, rely=0.5, anchor="w") if not field.get() else note.place_forget()

        def focus(on):
            start = level[0]

            def step(t):
                level[0] = round((start + (on - start) * t) * 5) / 5
                surface.cv.itemconfigure(item, image=back())
            self.motion.run(0.2, step, key=(surface, item))
        field.bind("<FocusIn>", lambda _: focus(1.0))
        field.bind("<FocusOut>", lambda _: focus(0.0))
        if note:
            field.bind("<KeyRelease>", show_hint)
            note.bind("<ButtonPress-1>", lambda _: field.focus_set())
            show_hint()
        return field

    def draw_todos(self, reason, refocus):
        app, surface, width = self.app, self.main, self.size[0]
        todos = app.todos()
        open_count = sum(1 for todo in todos if not todo["completed"])
        self.draw_heading(self.tr("จดไว้ก่อน ไม่ต้องกำหนดวัน", "Reminders, no deadline"), open_count, reason)
        top = TOP + 34
        add_width = app.face(10, "bold").measure(self.tr("เพิ่ม", "Add")) + 30
        entry = self.entry(surface, SIDE, top, width - SIDE * 2 - add_width - 8, app.todo_draft, hint=self.tr("จดอะไรไว้ดี", "Write a reminder"))

        def add():
            title = app.todo_draft.get().strip()
            if not 1 <= len(title) <= 240:
                return
            app.submit(lambda: app.workspace.save_todo(title=title), lambda: app.todo_draft.set(""))
        entry.bind("<Return>", lambda _: add())
        parts = self.button(surface, width - SIDE, top + 19, self.tr("เพิ่ม", "Add"), add, kind="primary", size=10, height=38, width=add_width, anchor="e")[0]
        if refocus:
            entry.focus_set()
            entry.icursor("end")
        top += 46
        done_count = len(todos) - open_count
        if done_count:
            text = (self.tr(f"ซ่อนที่เสร็จแล้ว ({done_count})", f"Hide completed ({done_count})") if app.show_completed
                    else self.tr(f"แสดงที่เสร็จแล้ว ({done_count})", f"Show completed ({done_count})"))
            parts += self.button(surface, width - SIDE + 4, top + 12, text, app.toggle_completed, height=24, pad=8, anchor="e")[0]
            top += 28
        if reason == "first":
            surface.appear(parts, delay=0.25)
        visible = [todo for todo in todos if app.show_completed or not todo["completed"]]
        surface, width = self.open_list(top)
        if not visible:
            self.tops = {}
            self.message(surface, width / 2, min(surface.height * 0.35, 90), self.tr("โล่งแล้ว จดเพิ่มได้เลย", "All clear. Add a reminder above."))
            surface.set_reach(0, EDGE)
            return
        y, tops, items = 2, {}, {}
        for index, todo in enumerate(visible):
            tag = f"row{self.generation}-{index}"
            tops[todo["id"]] = y
            y += self.draw_todo(surface, todo, y, width, tag, index == len(visible) - 1)
            items[todo["id"]] = surface.cv.find_withtag(tag)
        self.close_list(surface, y, tops, items, reason)

    def draw_todo(self, surface, todo, y, width, tag, last):
        tags, done = ("content", tag), todo["completed"]
        title = self.text(surface, 40, y + 9, todo["title"], 10, QUIET if done else INK, overstrike=done, width=width - 52, tags=tags)
        height = surface.cv.bbox(title)[3] - y + 9
        check_y = y + 9 + self.app.face(10).metrics("linespace") / 2
        hover = self.row_highlight(surface, y, width, height, tag)
        if not last:
            surface.cv.create_line(40, y + height, width - 8, y + height, fill=RULE, tags=("ui", *tags))
        surface.spot((0, y, width, y + height), enter=lambda: hover(True), leave=lambda: hover(False), cursor="", group="ui", scrolls=True)

        def toggle(pop):
            if done:  # Reopening is quiet: no strike, no seeds.
                self.app.flipped[todo["id"]] = False
                self.app.submit(lambda: self.app.workspace.save_todo(todo_id=todo["id"], completed=False), lambda: self.app.flipped.pop(todo["id"], None), queue=True)
                self.app.render()
            else:
                self.finish(surface, todo["id"], title, 20, check_y, tag, pop, todo=todo)
        self.check(surface, 20, check_y, done, toggle, hover, tags=tags)
        return height + 1

    # ---- calendar -----------------------------------------------------------------------

    CELL, HEAD = 34, 24

    def draw_calendar(self, reason, keep_month):
        app = self.app
        surface, width = self.main, self.size[0] - SIDE * 2
        if keep_month:
            self.move_selection()
            if reason == "state":
                self.draw_dots()
        else:
            self.draw_month(reason, width)
        self.scene.set_day(app.selected, animate=reason != "first")
        top = TOP + 34 + self.HEAD + len(self.days) // 7 * self.CELL + 8
        chosen = [task for task in app.tasks() if task["due_date"] == app.selected.isoformat()]
        day = app.selected
        if app.thai:
            heading = f"{TH_DAYS_FULL[day.weekday()]}ที่ {day.day} {TH_MONTHS_FULL[day.month - 1]}"
        else:
            heading = day.strftime("%A %d %B")
        band = self.panel(surface, SIDE - 8, top, width + 16, 30, 9, fill=WASH, alpha=0.85)
        if reason == "first":
            surface.appear([band], delay=0.35)
        accent = surface.cv.create_line(SIDE + 1, top + 8, SIDE + 1, top + 22, fill=MARGIN, width=2, tags="ui")
        words = [self.text(surface, SIDE + 11, top + 15, heading, 10, weight="bold", anchor="w"),
                 self.text(surface, SIDE + width - 2, top + 15, self.tr(f"{len(chosen)} งาน", f"{len(chosen)} tasks"), 9, QUIET, anchor="e")]
        if reason in ("pick", "next", "previous", "first"):
            surface.appear(words, dx=-10, dy=0, seconds=0.3, delay=0.35 if reason == "first" else 0)
            self.motion.run(0.35, lambda t: surface.cv.coords(accent, SIDE + 1, top + 8, SIDE + 1, top + 8 + 14 * t))
        self.draw_tasks(top + 34, chosen, reason)

    def centre(self, index):
        width = (self.size[0] - SIDE * 2) / 7
        return SIDE + width * (index % 7 + 0.5), TOP + 34 + self.HEAD + self.CELL * (index // 7 + 0.5)

    def draw_month(self, reason, width):
        app, surface, cv = self.app, self.main, self.main.cv
        turn = {"next": 1, "previous": -1}.get(reason, 0)
        self.motion.finish((self, "turn"))
        if turn:  # The old month drifts out one side while the new one arrives from the other.
            old = [item for item in cv.find_withtag("month") if cv.type(item) != "line"]
            for item in cv.find_withtag("month"):
                cv.itemconfigure(item, tags="old") if item in old else cv.delete(item)
            surface.spots = [spot for spot in surface.spots if spot["group"] != "month"]
            surface.fade(old, 0.2, out=True)
            surface.slide(old, -44 * turn, 0, 0.24, start_shifted=False, done=lambda: cv.delete("old"))
        self.days = list(calendar.Calendar(calendar.SUNDAY).itermonthdates(app.month.year, app.month.month))
        month_name = TH_MONTHS_FULL[app.month.month - 1] if app.thai else calendar.month_name[app.month.month]
        middle = TOP + 13
        name = self.text(surface, SIDE, middle, month_name, 15, weight="bold", group="month", anchor="w")
        year = self.text(surface, cv.bbox(name)[2] + 8, middle, str(app.month.year), 15, OLIVE, family=SERIF, slant="italic", group="month", anchor="w")
        right, controls = SIDE + width, []
        for icon, step in (("right", 1), ("left", -1)):
            parts, used = self.button(surface, right, middle, "", lambda step=step: app.shift(step), kind="outline", icon=icon, pad=5, height=27, anchor="e", group="month")
            controls += parts
            right -= used + 5
        controls += self.button(surface, right - 1, middle, self.tr("วันนี้", "Today"), app.today, height=27, pad=8, anchor="e", group="month")[0]
        if reason == "first":
            surface.appear(controls, delay=0.2, dx=10, dy=0)

        moving = [name, year]
        names = TH_DAYS if app.thai else [day[0] for day in EN_DAYS]
        names = names[-1:] + names[:-1]  # The lists follow date.weekday(), which starts on Monday.
        for column, label in enumerate(names):
            self.text(surface, self.centre(column)[0], TOP + 34 + self.HEAD / 2 - 1, label, 9, MARGIN if column == 0 else FAINT, group="month", anchor="center")
        cv.create_line(SIDE, TOP + 34 + self.HEAD - 2, SIDE + width, TOP + 34 + self.HEAD - 2, fill=RULE, tags="month")

        self.halo = self.hover_disc = None
        x, y = self.centre(0)
        self.hover_disc = surface.image(x, y, self.sprites.panel(30, 30, 15, WASH, 0.0), anchor="center", tags="month")
        self.halo = surface.image(x, y, self.sprites.panel(30, 30, 15), anchor="center", tags="month")
        self.today_ring = surface.image(x, y, self.sprites.panel(28, 28, 14), anchor="center", tags="month")
        self.disc = surface.image(x, y, self.sprites.panel(29, 29, 14.5, OLIVE), anchor="center", tags="month")
        self.numbers, self.lifted = {}, set()
        rows = {}
        for index, day in enumerate(self.days):
            x, y = self.centre(index)
            item = self.text(surface, x, y, str(day.day), 10, group="month", anchor="center")
            self.numbers[day] = item
            rows.setdefault(index // 7, []).append(item)
            surface.spot((x - width / 14, y - self.CELL / 2, x + width / 14, y + self.CELL / 2), lambda day=day: app.pick(day),
                         enter=lambda x=x, y=y: self.hover_day(x, y), leave=lambda: self.hover_day(None, None), group="month")
        self.selected_at = None
        self.move_selection(jump=True)
        self.draw_dots()
        dots = list(cv.find_withtag("dots"))
        marks = [self.disc, self.today_ring]
        if turn:
            surface.fade(moving + [item for row in rows.values() for item in row], 0.32, delay=0.08)
            surface.slide(moving + marks + dots + [item for row in rows.values() for item in row], 44 * turn, 0, 0.36, key=(self, "turn"))
        elif reason in ("first", "language"):
            surface.appear(moving, delay=0.15, dx=-10, dy=0)
            for index, row in rows.items():
                surface.appear(row, delay=0.18 + 0.05 * index, dy=8 if reason == "first" else 0)

    def day_look(self, day):
        app = self.app
        if day == app.selected:
            return OLIVE_INK, "bold"
        if day == dt.date.today():
            return OLIVE, "bold"
        if day.month != app.month.month:
            return EDGE, "normal"
        return (mix(INK, MARGIN, 0.55) if day.weekday() == 6 else INK), "normal"

    def move_selection(self, jump=False):
        """The olive disc glides from the old day to the new one."""
        cv, app, today = self.main.cv, self.app, dt.date.today()
        self.motion.finish((self, "turn"))
        for day, item in self.numbers.items():
            ink, weight = self.day_look(day)
            cv.itemconfigure(item, fill=ink, font=self.app.face(10, weight))
        if today in self.numbers and today != app.selected:
            cv.coords(self.today_ring, *self.centre(self.days.index(today)))
            cv.itemconfigure(self.today_ring, image=self.sprites.panel(28, 28, 14, None, 1, OLIVE, 1, 1.5))
        else:
            cv.itemconfigure(self.today_ring, image=self.sprites.panel(28, 28, 14))
        if app.selected not in self.numbers:
            cv.itemconfigure(self.disc, state="hidden")
            self.selected_at = None
            return
        goal = self.centre(self.days.index(app.selected))
        start, self.selected_at = self.selected_at, goal
        cv.itemconfigure(self.disc, state="normal")
        if jump or start is None:
            cv.coords(self.disc, *goal)
            if self.motion.enabled:
                self.motion.run(0.4, lambda t: cv.itemconfigure(self.disc, image=self.disc_image(t)), ease=spring, key=(self, "disc"))
            return

        def step(t):
            cv.coords(self.disc, start[0] + (goal[0] - start[0]) * t, start[1] + (goal[1] - start[1]) * t)
        self.motion.run(0.42, step, ease=spring, key=(self, "disc"))
        cv.itemconfigure(self.disc, image=self.disc_image(1))
        self.draw_dots()

    def disc_image(self, t):
        size = max(3, round(29 * t))
        return self.sprites.panel(size, size, size / 2, OLIVE)

    def hover_day(self, x, y):
        cv, start = self.main.cv, getattr(self, "hover_at", None)
        shown = self.hover_disc
        if x is None:
            self.motion.run(0.2, lambda t: cv.itemconfigure(shown, image=self.sprites.panel(30, 30, 15, WASH, round((1 - t) * 5) / 5 * 0.9)), key=(self, "hover"))
            self.hover_left = time.monotonic()
            return
        near = start and time.monotonic() - getattr(self, "hover_left", 0) < 0.15
        self.hover_at = (x, y)
        origin = start if near else (x, y)

        def step(t):
            cv.coords(shown, origin[0] + (x - origin[0]) * t, origin[1] + (y - origin[1]) * t)
            cv.itemconfigure(shown, image=self.sprites.panel(30, 30, 15, WASH, 0.9 if near else round(t * 5) / 5 * 0.9))
        self.motion.run(0.16, step, key=(self, "hover"))

    def draw_dots(self):
        """Up to three dots under a day, one per course, in the course's colour."""
        cv, today = self.main.cv, dt.date.today()
        cv.delete("dots")
        due = {}
        for task in self.app.tasks():
            due.setdefault(task["due_date"], []).append(task)
        for index, day in enumerate(self.days):
            x, y = self.centre(index)
            tasks = due.get(day.isoformat(), [])[:3]
            if bool(tasks) != (day in self.lifted):  # Make room for the dots; relative, as the number may be moving.
                cv.move(self.numbers[day], 0, -3 if tasks else 3)
                self.lifted ^= {day}
            for place, task in enumerate(tasks):
                ink = OLIVE_INK if day == self.app.selected else WARM_INK if day < today else course_ink(task.get("category") or "")
                cv.create_image(x + (place - (len(tasks) - 1) / 2) * 6, y + 9, image=self.sprites.panel(5, 5, 2.5, ink), tags=("month", "dots"))

    def pulse(self, now):
        """Today breathes: a ring slowly opens around it and fades."""
        if self.covered or self.app.hidden or not getattr(self, "halo", None):
            return
        today = dt.date.today()
        if today not in self.numbers or not self.app.state["signedIn"]:
            return
        t = now / 2.8 % 1
        size = 28 + 2 * round(6 * ease_out(t))
        self.main.cv.coords(self.halo, *self.centre(self.days.index(today)))
        self.main.cv.itemconfigure(self.halo, image=self.sprites.panel(size, size, size / 2, None, 1, OLIVE, round(0.55 * (1 - t), 1), 1.5))


class Widgets:
    def __init__(self, root, workspace, folder):
        self.root, self.workspace, self.folder = root, workspace, folder
        self.settings = read_settings(folder / "preferences.json")
        self.jobs, self.results = queue.Queue(), queue.Queue()
        self.busy = False
        self.after_success = None
        self.waiting = []  # Ticks made while a sync is running; they are sent as soon as it ends.
        self.todo_draft, self.email_draft = tk.StringVar(root), tk.StringVar(root)
        self.show_completed = False
        self.state = workspace.snapshot()
        self.error = ""
        self.leaving, self.done, self.flipped = set(), set(), {}  # Changes already shown but not yet confirmed.
        self.selected = dt.date.today()
        self.month = self.selected.replace(day=1)
        self.faces = {}
        self.panes = []
        self.dialog = None
        self.commands = queue.Queue()  # Work handed over from the tray thread; only Tk's thread touches widgets.
        self.hidden = False
        self.sprites = Sprites(root)
        self.motion = Motion(root, self.settings.get("motion", "on" if system_animations() else "off") == "on")
        self.frameless = False
        self.tray = self.start_tray()
        # Windows: frameless desktop widgets with no close button; quit from the tray icon instead.
        # Without a tray icon there would be no way to quit, so keep native title bars then.
        self.frameless = self.tray is not None
        self.root.withdraw()
        use_own_icon(root)
        self.build_windows()
        self.root.bind_all("<MouseWheel>", self.on_wheel)
        self.root.bind_all("<Button-4>", lambda e: self.on_wheel(e, -1))
        self.root.bind_all("<Button-5>", lambda e: self.on_wheel(e, 1))
        threading.Thread(target=self.worker, daemon=True).start()
        self.submit(self.sync_all)
        self.root.after(150, self.drain)
        self.root.after(1000, self.every_second)
        self.root.after(30000, self.poll)

    def tr(self, th, en):
        return th if self.settings.get("language", "th") == "th" else en

    @property
    def thai(self):
        return self.settings.get("language", "th") == "th"

    @property
    def dark(self):
        return self.settings.get("theme") == "dark"

    def face(self, size=10, weight="normal", family=None, slant="roman", overstrike=False):
        key = (size, weight, family or SANS, slant, overstrike)
        if key not in self.faces:
            self.faces[key] = tkfont.Font(root=self.root, size=size, weight=weight, family=family or SANS, slant=slant, overstrike=overstrike)
        return self.faces[key]

    def on_wheel(self, event, step=None):
        widget = self.root.winfo_containing(event.x_root, event.y_root)
        for pane in self.panes:
            if widget is pane.list.cv:
                pane.list.wheel(step if step is not None else -event.delta / 120)

    # ---- what the widgets show: the last snapshot plus ticks that are still being saved ---

    def tasks(self):
        return [task for task in self.state["tasks"] if task["id"] not in self.done]

    def todos(self):
        return [dict(todo, completed=self.flipped.get(todo["id"], todo["completed"])) for todo in self.state.get("todos", [])]

    def due(self, task):
        """('พฤ. 25 ธ.ค. 18:00', 'อีก 3 วัน', colour) for a task's deadline."""
        day = dt.date.fromisoformat(task["due_date"])
        if self.thai:
            when = f"{TH_DAYS[day.weekday()]} {day.day} {TH_MONTHS[day.month - 1]}"
        else:
            when = f"{EN_DAYS[day.weekday()]} {day.day} {calendar.month_abbr[day.month]}"
        if task.get("due_time"):
            when += " " + task["due_time"][:5]
        days = (day - dt.date.today()).days
        if days < 0:
            return when, self.tr(f"เลยกำหนด {-days} วัน", f"{-days}d overdue"), WARM_INK
        if days == 0:
            return when, self.tr("วันนี้", "Today"), WARM_INK
        if days == 1:
            return when, self.tr("พรุ่งนี้", "Tomorrow"), OLIVE
        return when, self.tr(f"อีก {days} วัน", f"in {days} days"), QUIET

    def countdown(self, task):
        """([('3', 'วัน'), ('4', 'ชม.'), ('12', 'นาที')], overdue). No time means the end of that day."""
        clock = dt.time.fromisoformat(task["due_time"][:8]).replace(tzinfo=None) if task.get("due_time") else dt.time(23, 59, 59)
        left = int((dt.datetime.combine(dt.date.fromisoformat(task["due_date"]), clock) - dt.datetime.now()).total_seconds() // 60)
        late, left = left < 0, abs(left)
        days, hours, minutes = left // 1440, left // 60 % 24, left % 60
        tail = self.tr("ที่แล้ว", "ago")
        parts = [(str(days), self.tr("วัน", "d"))] if days else []
        if hours or days:
            parts.append((str(hours), self.tr("ชม.", "h")))
        if days < 100:
            parts.append((str(minutes), self.tr("นาที", "min")))
        if late:
            number, unit = parts[-1]
            parts[-1] = (number, unit + tail if self.thai else f"{unit} {tail}")
        return parts, late

    # ---- tray ---------------------------------------------------------------------------

    def start_tray(self):
        if sys.platform != "win32":
            return None
        try:
            from tray_windows import TrayIcon
        except Exception:
            return None
        tray = TrayIcon("TaskFlow", self.tray_items, lambda: self.commands.put(self.toggle_visible))
        return tray if tray.start() else None

    def tray_items(self):
        # Called on the tray thread: read state only, and queue every action for Tk's thread.
        run = lambda action: (lambda: self.commands.put(action))
        return [
            (self.tr("แสดง widget", "Show widgets") if self.hidden else self.tr("ซ่อน widget", "Hide widgets"), run(self.toggle_visible)),
            (self.tr("เปิดเว็บ TaskFlow", "Open TaskFlow web"), run(lambda: webbrowser.open(WEB_URL))),
            (self.tr("ธีมสว่าง", "Light theme") if self.dark else self.tr("ธีมมืด", "Dark theme"), run(self.toggle_theme)),
            (self.tr("ปลดล็อกตำแหน่ง", "Unlock layout") if self.locked else self.tr("ล็อกตำแหน่ง", "Lock layout"), run(self.toggle_lock)),
            (self.tr("ตั้งค่า", "Settings"), run(self.preferences)),
            None,
            (self.tr("ออกจาก TaskFlow", "Quit TaskFlow"), run(self.close)),
        ]

    def toggle_visible(self):
        self.hidden = not self.hidden
        for index, pane in enumerate(self.panes):
            if self.hidden:
                # Check again at the end: a second click may have asked for them back meanwhile.
                self.fade_window(pane.win, 0.0, 0.2, 0.05 * index, done=lambda win=pane.win: self.hidden and win.withdraw())
            else:
                pane.win.deiconify()
                pane.win.lift()
                self.fade_window(pane.win, 1.0, 0.3, 0.07 * index)

    # ---- windows ------------------------------------------------------------------------

    def fade_window(self, win, goal, seconds, delay=0.0, done=None):
        start = win.attributes("-alpha")
        self.motion.run(seconds, lambda t: win.attributes("-alpha", start + (goal - start) * t), delay, done=done, key=(str(win), "alpha"))

    def save_settings(self):
        save_private(self.folder / "preferences.json", self.settings)

    def close(self):
        self.save_settings()
        if self.tray:
            self.tray.stop()
        self.root.destroy()

    def build_windows(self):
        apply_theme(self.settings.get("theme", "light"))
        self.panes = [
            Pane(self, "tasks", "TaskFlow", ("งานที่ต้องทำ", "To do"), "task_geometry", "360x520+60+80"),
            Pane(self, "calendar", "TaskFlow Calendar", ("ปฏิทิน", "Calendar"), "calendar_geometry", "360x580+450+80"),
            Pane(self, "todo", "TaskFlow Todo", ("Todo", "Todo"), "todo_geometry", "360x460+840+80"),
        ]
        for index, pane in enumerate(self.panes):
            pane.win.attributes("-alpha", 0.0 if self.motion.enabled else 1.0)
            if not self.hidden:
                pane.win.deiconify()
                soften_window(pane.win, EDGE, self.dark, self.frameless)
                self.fade_window(pane.win, 1.0, 0.45, 0.10 * index)

    def rebuild(self):
        for pane in self.panes:
            pane.destroy()
        self.motion.tweens.clear()
        self.sprites = Sprites(self.root)
        self.build_windows()

    def toggle_theme(self):
        # Colours are baked into every sprite, so fade out, rebuild the three windows in place, and fade back in.
        self.settings["theme"] = "light" if self.dark else "dark"
        self.save_settings()
        if self.dialog:
            self.dialog.destroy()
        if not self.motion.enabled or self.hidden:
            self.rebuild()
            return
        for pane in self.panes:
            self.fade_window(pane.win, 0.0, 0.18)
        self.motion.run(0.001, lambda _: None, delay=0.22, done=lambda: self.root.after_idle(self.rebuild), key="theme")

    @property
    def locked(self):
        return self.frameless and self.settings.get("layout") == "locked"

    def toggle_lock(self):
        """Lock the three widgets where they are now, or let them be dragged again."""
        lock = not self.locked
        if lock:
            for pane in self.panes:
                pane.save_geometry()
        self.settings["layout"] = "locked" if lock else "free"
        self.save_settings()
        for pane in self.panes:
            pane.draw("resize")

    def toggle_language(self):
        self.settings["language"] = "en" if self.thai else "th"
        self.save_settings()
        self.render("language")

    def toggle_motion(self):
        self.motion.enabled = not self.motion.enabled
        self.settings["motion"] = "on" if self.motion.enabled else "off"
        self.save_settings()
        if not self.motion.enabled:  # Finish whatever was moving, so nothing stops half way.
            for tween in self.motion.tweens:
                try:
                    tween[2](1.0)
                    if tween[4]:
                        tween[4]()
                except tk.TclError:
                    pass
            self.motion.tweens = []
            for pane in self.panes:
                pane.scene.settle()

    def preferences(self):
        if self.dialog and self.dialog.winfo_exists():
            self.dialog.lift()
            return
        width, signed_in = 330, self.state["signedIn"]
        dialog = self.dialog = tk.Toplevel(self.root)
        dialog.withdraw()
        dialog.title(self.tr("ตั้งค่า TaskFlow", "TaskFlow settings"))
        dialog.resizable(False, False)
        if self.frameless:
            no_taskbar_button(dialog)
        surface = Surface(self.motion, self.sprites, dialog, PAPER, width=width, height=300 if signed_in else 250)
        surface.cv.pack()
        surface.cv.create_image(width, 0, anchor="ne", image=self.sprites.art("sky-dark" if self.dark else "sky-light"), tags="scene")
        kit = self.panes[0]
        kit.text(surface, 20, 18, self.tr("ตั้งค่า", "Settings"), 14, weight="bold")

        kit.text(surface, 20, 66, self.tr("ภาพเคลื่อนไหว", "Animation"), 10, weight="bold")
        kit.text(surface, 20, 87, self.tr("ปิดได้ถ้าอยากประหยัดแบต", "Turn off to save battery"), 9, QUIET)
        state = [1.0 if self.motion.enabled else 0.0]
        track = surface.image(width - 20, 84, self.sprites.panel(44, 24, 12), anchor="e", tags="ui")
        knob = surface.image(0, 84, self.sprites.panel(18, 18, 9), anchor="center", tags="ui")

        def paint(t):
            t = clamp(round(t * 8) / 8)
            surface.cv.itemconfigure(track, image=self.sprites.panel(44, 24, 12, mix(FIELD, OLIVE, t), 1, mix(EDGE, OLIVE, t), 1))
            surface.cv.itemconfigure(knob, image=self.sprites.panel(18, 18, 9, mix(FAINT, OLIVE_INK, t)))
            surface.cv.coords(knob, width - 52 + 20 * t, 84)
        paint(state[0])

        def switch():
            start, goal = state[0], 0.0 if self.motion.enabled else 1.0
            if goal:
                self.toggle_motion()
            self.motion.run(0.22, lambda t: paint(start + (goal - start) * t), key="switch")
            state[0] = goal
            if not goal:
                self.motion.later(0.24, self.toggle_motion)
        surface.spot((width - 74, 66, width - 10, 102), switch)
        surface.cv.create_line(20, 120, width - 20, 120, fill=RULE)

        kit.text(surface, 20, 134, self.tr("สำรองเฉพาะภาษา ธีม ขนาด และตำแหน่ง ไม่รวมบัญชี", "Backs up language, theme, size and position. No account data."), 9, QUIET, width=width - 40)

        def export():
            name = filedialog.asksaveasfilename(defaultextension=".json", initialfile="taskflow-preferences.json", parent=dialog)
            if name:
                Path(name).write_text(json.dumps({k: v for k, v in self.settings.items() if k in SETTINGS_KEYS}, ensure_ascii=False, indent=2), encoding="utf-8")

        def restore():
            name = filedialog.askopenfilename(filetypes=[("JSON", "*.json")], parent=dialog)
            if name:
                self.settings.update(read_settings(Path(name)))
                self.save_settings()
                self.motion.enabled = self.settings.get("motion", "on") == "on"
                dialog.destroy()
                self.rebuild()
        half = (width - 48) // 2
        kit.button(surface, 20, 198, self.tr("ส่งออก", "Export"), export, kind="outline", size=10, height=36, width=half)
        kit.button(surface, width - 20, 198, self.tr("กู้คืน", "Restore"), restore, kind="outline", size=10, height=36, width=half, anchor="e")
        if signed_in:
            surface.cv.create_line(20, 236, width - 20, 236, fill=RULE)

            def sign_out():
                dialog.destroy()
                self.waiting.clear()  # Nothing may be sent for an account that has just left.
                self.submit(self.workspace.clear, queue=True)
            kit.button(surface, 12, 264, self.tr("ออกจากบัญชี", "Sign out"), sign_out, size=10, pad=8, height=32)
        anchor = self.panes[0].win
        dialog.geometry(f"+{anchor.winfo_x() + 24}+{anchor.winfo_y() + 90}")
        dialog.attributes("-alpha", 0.0 if self.motion.enabled else 1.0)
        dialog.deiconify()
        soften_window(dialog, EDGE, self.dark, False)
        self.fade_window(dialog, 1.0, 0.25)
        surface.appear(surface.cv.find_withtag("ui"), dy=8, seconds=0.35)

    def every_second(self):
        for pane in self.panes:
            pane.hold()
            pane.covered = window_covered(pane.win)
            pane.minute()
        self.root.after(1000, self.every_second)

    # ---- data and sync ------------------------------------------------------------------

    def worker(self):
        while True:
            action = self.jobs.get()
            try:
                action()
                self.results.put("")
            except CloudError as exc:
                self.results.put(str(exc))
            except Exception:
                self.results.put("TaskFlow could not save or load data. Check your connection and retry.")
            finally:
                del action

    def submit(self, action, on_success=None, queue=False):
        if self.busy:
            if queue:
                self.waiting.append((action, on_success))
            return
        self.busy = True
        self.error = ""
        self.after_success = on_success
        self.jobs.put(action)
        for pane in self.panes:
            pane.spin()

    def drain(self):
        while True:
            try:
                command = self.commands.get_nowait()
            except queue.Empty:
                break
            command()
            if command == self.close:
                return  # Tk is gone; schedule nothing more.
        try:
            self.error = self.results.get_nowait()
            self.busy = False
            if not self.error and self.after_success:
                self.after_success()
            self.after_success = None
            if self.error:  # Whatever was ticked did not save: show it again next to the message.
                self.leaving.clear()
                self.done.clear()
                self.flipped.clear()
            self.state = self.workspace.snapshot()
            if self.waiting:
                error = self.error
                self.submit(*self.waiting.pop(0))
                self.error = error
            self.render()
        except queue.Empty:
            pass
        self.root.after(150, self.drain)

    def sync_all(self):
        self.workspace.sync()
        return self.workspace.sync_todos()

    def poll(self):
        self.submit(self.sync_all)
        self.root.after(30000, self.poll)

    # ---- content ------------------------------------------------------------------------

    def render(self, reason="state"):
        for pane in self.panes:
            pane.update(reason)

    def toggle_completed(self):
        self.show_completed = not self.show_completed
        self.render()

    def show(self, day, reason=None):
        """Select a day; the grid turns only when the month really changes."""
        month = day.replace(day=1)
        reason = reason or ("pick" if month == self.month else "next" if month > self.month else "previous")
        self.selected, self.month = day, month
        self.panes[1].update(reason)

    def pick(self, day):
        self.show(day)

    def today(self):
        self.show(dt.date.today())

    def shift(self, amount):
        year, month = divmod(self.month.year * 12 + self.month.month - 1 + amount, 12)
        self.month = dt.date(year, month + 1, 1)
        self.panes[1].update("next" if amount > 0 else "previous")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--uninstall", action="store_true")
    parser.add_argument("--smoke-test", action="store_true", help="Construct all three windows without connecting to the cloud, then exit")
    parser.add_argument("--preview", action="store_true", help="Like --smoke-test with sample data, but stay open until quit (for design checks)")
    parser.add_argument("--theme", choices=THEMES, help="Theme for --preview")
    args = parser.parse_args()
    if args.install:
        install_windows()
        return
    if args.uninstall:
        uninstall_windows()
        return
    offline = args.smoke_test or args.preview
    instance = None
    if sys.platform == "win32" and not offline:
        # Closing no longer quits, so a second launch from Start/startup must not open a duplicate set.
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        instance = kernel32.CreateMutexW(None, False, "Local\\TaskFlowWidget")
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            messagebox.showinfo("TaskFlow", "TaskFlow กำลังทำงานอยู่แล้ว ดูไอคอนที่ถาดขวาล่างของ taskbar\nTaskFlow is already running; look for its icon in the taskbar tray.")
            return
    temporary = tempfile.TemporaryDirectory() if offline else None
    folder = Path(temporary.name) if temporary else data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    if offline and args.theme:
        save_private(folder / "preferences.json", {"theme": args.theme})
    workspace = Workspace(bundled_config(), folder / "state")
    if offline:
        workspace.sync = workspace.snapshot  # No auth or network in smoke tests.
        workspace.sync_todos = workspace.snapshot
    root = tk.Tk()
    callback_errors = []
    def callback_failed(kind, value, traceback):
        callback_errors.append(value)
        root.quit()
    if args.smoke_test:
        root.report_callback_exception = callback_failed
    app = Widgets(root, workspace, folder)
    if offline:
        def preview_calendar():
            today = dt.date.today()
            workspace.session = {"user": {"email": "smoke@example.invalid"}}
            workspace.tasks = [
                {"id": "smoke", "title": "TaskFlow calendar preview", "due_date": today.isoformat(), "due_time": "18:00:00", "category": "Demo", "description": "No live account or network"},
                {"id": "smoke-2", "title": "ส่งรายงาน CS361 บทที่ 3", "due_date": (today + dt.timedelta(days=3)).isoformat(), "due_time": "23:59:00", "category": "CS361", "description": ""},
                {"id": "smoke-3", "title": "อ่านสไลด์ก่อนสอบ CS364", "due_date": (today + dt.timedelta(days=1)).isoformat(), "category": "CS364"},
            ]
            workspace.todos = [{"id": "smoke-todo", "title": "Undated Todo preview", "completed": False},
                               {"id": "smoke-todo-2", "title": "ซื้อกระดาษ A4", "completed": True}]
            app.state = workspace.snapshot()
            app.render()
        root.after(200, preview_calendar)
        if args.smoke_test:
            root.after(700, app.close)
    root.mainloop()
    if temporary:
        temporary.cleanup()
    if callback_errors:
        raise callback_errors[0]


if __name__ == "__main__":
    try:
        main()
    except Exception:
        if "--smoke-test" in sys.argv:
            raise
        messagebox.showerror("TaskFlow", "TaskFlow could not start or install. Close existing widgets and try again. Check the release README for requirements.")
        raise
