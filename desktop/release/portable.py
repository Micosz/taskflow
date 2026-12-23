#!/usr/bin/env python3
"""Portable Windows / non-KDE Linux widget. No third-party Python runtime libraries."""
import argparse
import calendar
import datetime as dt
import json
import os
from pathlib import Path
import queue
import shutil
import sys
import threading
import tempfile
import tkinter as tk
from tkinter import messagebox
import webbrowser

# The release builder ships only the bridge source, never an installed account folder.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kde-widget"))
from bridge import Workspace, CloudError, save_private

WEB_URL = "https://taskflow-ruddy-one.vercel.app/"
SETTINGS_KEYS = {"task_geometry", "calendar_geometry", "todo_geometry", "language", "theme"}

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


class Widgets:
    def __init__(self, root, workspace, folder):
        self.root, self.workspace, self.folder = root, workspace, folder
        self.settings = read_settings(folder / "preferences.json")
        self.jobs, self.results = queue.Queue(), queue.Queue()
        self.busy = False
        self.after_success = None
        self.todo_draft = tk.StringVar(root)
        self.show_completed = False
        self.state = workspace.snapshot()
        self.error = ""
        self.selected = dt.date.today()
        self.month = self.selected.replace(day=1)
        self.windows = []
        self.frames = []
        self.texts = []  # (widget, Thai, English) for chrome built once and re-labelled on language change.
        self.scrollables = set()
        self.commands = queue.Queue()  # Work handed over from the tray thread; only Tk's thread touches widgets.
        self.hidden = False
        self.tray = self.start_tray()
        # Windows: frameless desktop widgets with no close button; quit from the tray icon instead.
        # Without a tray icon there would be no way to quit, so keep native title bars then.
        self.frameless = self.tray is not None
        self.root.withdraw()
        self.build_windows()
        self.root.bind_all("<MouseWheel>", self.on_wheel)
        self.root.bind_all("<Button-4>", lambda e: self.on_wheel(e, -1))
        self.root.bind_all("<Button-5>", lambda e: self.on_wheel(e, 1))
        threading.Thread(target=self.worker, daemon=True).start()
        self.render()
        self.submit(self.sync_all)
        self.root.after(150, self.drain)
        self.root.after(30000, self.poll)

    def tr(self, th, en):
        return th if self.settings.get("language", "th") == "th" else en

    @property
    def thai(self):
        return self.settings.get("language", "th") == "th"

    # ---- small drawing kit -------------------------------------------------------------

    def font(self, size=10, weight="normal", family=None, slant="roman", overstrike=False):
        spec = [family or SANS, size, weight]
        if slant == "italic":
            spec.append("italic")
        if overstrike:
            spec.append("overstrike")
        return tuple(spec)

    def label(self, parent, text, fg=None, size=10, weight="normal", **kw):
        family, slant = kw.pop("family", None), kw.pop("slant", "roman")
        return tk.Label(parent, text=text, bg=kw.pop("bg", parent["bg"]), fg=fg or INK,
                        font=self.font(size, weight, family, slant, kw.pop("overstrike", False)), **kw)

    def text(self, widget, th, en):
        """Register chrome whose wording follows the language toggle."""
        self.texts.append((widget, th, en))
        widget.configure(text=self.tr(th, en))
        return widget

    def button(self, parent, text, command, kind="primary", size=10, **kw):
        bg = parent["bg"]
        normal, hover = {
            "primary": ((OLIVE, OLIVE_INK), (OLIVE_DARK, OLIVE_INK)),
            "outline": ((PAPER, INK), (WASH, INK)),
            "quiet": ((bg, QUIET), (WASH, INK)),
        }[kind]
        widget = tk.Label(parent, text=text, bg=normal[0], fg=normal[1], cursor="hand2",
                          font=self.font(size, "bold" if kind == "primary" else "normal"),
                          padx=kw.pop("padx", 12 if kind == "primary" else 8), pady=kw.pop("pady", 5),
                          highlightthickness=1 if kind == "outline" else 0, highlightbackground=EDGE, **kw)
        widget.bind("<Enter>", lambda _: widget.configure(bg=hover[0], fg=hover[1]))
        widget.bind("<Leave>", lambda _: widget.configure(bg=normal[0], fg=normal[1]))
        widget.bind("<ButtonRelease-1>", lambda _: command())
        return widget

    def entry(self, parent, **kw):
        return tk.Entry(parent, bg=FIELD, fg=INK, insertbackground=INK, relief="flat", bd=0,
                        font=self.font(10), highlightthickness=1, highlightbackground=EDGE,
                        highlightcolor=OLIVE, **kw)

    def rule(self, parent, **pack):
        line = tk.Frame(parent, bg=RULE, height=1)
        line.pack(fill="x", **pack)
        return line

    def check(self, parent, done, command):
        """A round checkbox like the web's: empty ring, olive fill when done, a check preview on hover."""
        bg = parent["bg"]
        canvas = tk.Canvas(parent, width=22, height=22, bg=bg, highlightthickness=0, cursor="hand2")
        def draw(hover=False):
            canvas.delete("all")
            if done:
                canvas.create_oval(3, 3, 19, 19, fill=OLIVE if not hover else OLIVE_DARK, outline="")
                canvas.create_line(7, 11, 10, 14, 15, 8, fill=OLIVE_INK, width=2, capstyle="round", joinstyle="round")
            else:
                canvas.create_oval(3, 3, 19, 19, outline=OLIVE if hover else EDGE, width=1.5, fill=WASH if hover else bg)
                if hover:
                    canvas.create_line(7, 11, 10, 14, 15, 8, fill=OLIVE, width=2, capstyle="round", joinstyle="round")
        draw()
        canvas.bind("<Enter>", lambda _: draw(True))
        canvas.bind("<Leave>", lambda _: draw(False))
        canvas.bind("<ButtonRelease-1>", lambda _: command())
        return canvas

    def scroll_area(self, parent):
        """A scrollable column without a visible scrollbar; the mouse wheel scrolls it."""
        canvas = tk.Canvas(parent, bg=parent["bg"], highlightthickness=0, height=60)
        canvas.pack(fill="both", expand=True)
        inner = tk.Frame(canvas, bg=parent["bg"])
        item = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(item, width=e.width))
        self.scrollables.add(canvas)
        return inner

    def on_wheel(self, event, step=None):
        widget = self.root.winfo_containing(event.x_root, event.y_root)
        while widget is not None:
            if widget in self.scrollables:
                top, bottom = widget.yview()
                if top > 0 or bottom < 1:
                    widget.yview_scroll(step if step is not None else int(-event.delta / 120) or (-1 if event.delta > 0 else 1), "units")
                return
            widget = widget.master

    def wrap_with(self, container, *labels, margin=0):
        container.bind("<Configure>", lambda e: [l.configure(wraplength=max(120, e.width - margin)) for l in labels], add="+")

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
            (self.tr("ตั้งค่า", "Settings"), run(self.preferences)),
            None,
            (self.tr("ออกจาก TaskFlow", "Quit TaskFlow"), run(self.close)),
        ]

    def toggle_visible(self):
        self.hidden = not self.hidden
        for win in self.windows:
            if self.hidden:
                win.withdraw()
            else:
                win.deiconify()
                win.lift()

    # ---- windows ------------------------------------------------------------------------

    def make_draggable(self, win, *handles):
        def press(event):
            win._drag_offset = (event.x_root - win.winfo_x(), event.y_root - win.winfo_y())
        def drag(event):
            dx, dy = win._drag_offset
            win.geometry(f"+{event.x_root - dx}+{event.y_root - dy}")
        for handle in handles:
            handle.configure(cursor="fleur")
            handle.bind("<ButtonPress-1>", press)
            handle.bind("<B1-Motion>", drag)

    def resize_grip(self, win, parent):
        grip = tk.Canvas(parent, width=14, height=14, bg=parent["bg"], highlightthickness=0, cursor="size_nw_se")
        for offset in (4, 8, 12):
            grip.create_line(offset, 13, 13, offset, fill=EDGE)
        def press(event):
            win._resize_start = (event.x_root, event.y_root, win.winfo_width(), win.winfo_height())
        def drag(event):
            x, y, width, height = win._resize_start
            min_width, min_height = win.minsize()
            win.geometry(f"{max(min_width, width + event.x_root - x)}x{max(min_height, height + event.y_root - y)}")
        grip.bind("<ButtonPress-1>", press)
        grip.bind("<B1-Motion>", drag)
        return grip

    def make_window(self, title, subtitle, setting, default):
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=PAPER)
        win.minsize(320, 420)
        if self.frameless:
            # No title bar, no taskbar button and not always-on-top: other apps cover it like a desktop widget.
            win.overrideredirect(True)
            win.configure(highlightthickness=1, highlightbackground=EDGE, highlightcolor=EDGE)
        try:
            win.geometry(self.settings.get(setting, default))
        except tk.TclError:
            win.geometry(default)
        # Framed fallback: native title bars retain move/resize/minimize and never force always-on-top over games.
        # Frameless: ignore Alt+F4 so the widgets close only from the tray menu.
        win.protocol("WM_DELETE_WINDOW", (lambda: None) if self.frameless else self.close)
        win.bind("<Configure>", lambda event: self.save_geometry(win, setting) if event.widget == win else None)

        # Header: the web's wordmark with its red margin rule, and what this widget shows beneath it.
        header = tk.Frame(win, bg=PAPER)
        header.pack(fill="x", padx=18, pady=(16, 0))
        brand = tk.Frame(header, bg=PAPER)
        brand.pack(side="left")
        tk.Frame(brand, bg=MARGIN, width=2).pack(side="left", fill="y", padx=(0, 10))
        words = tk.Frame(brand, bg=PAPER)
        words.pack(side="left")
        wordmark = tk.Frame(words, bg=PAPER)
        wordmark.pack(anchor="w")
        task = self.label(wordmark, "Task", size=15, weight="bold", family="Segoe UI", padx=0, bd=0)
        task.pack(side="left")
        flow = self.label(wordmark, "Flow", fg=OLIVE, size=15, weight="bold", family="Segoe UI", padx=0, bd=0)
        flow.pack(side="left")
        caption = self.text(self.label(words, "", fg=QUIET, size=9), *subtitle)
        caption.pack(anchor="w")
        self.text(self.button(header, "", self.toggle_language, kind="quiet", size=9), "EN", "TH").pack(side="right", anchor="n")
        self.button(header, "☀" if self.dark else "☾", self.toggle_theme, kind="quiet", size=10, pady=2).pack(side="right", anchor="n")
        self.button(header, "↻", lambda: self.submit(self.sync_all), kind="quiet", size=11, pady=1).pack(side="right", anchor="n", padx=(0, 2))
        self.rule(win, padx=18, pady=(12, 10))

        # Footer before the content: pack gives space in order, and the content expands into the rest.
        footer = tk.Frame(win, bg=PAPER)
        footer.pack(fill="x", padx=14, pady=(4, 8), side="bottom")
        self.rule(win, padx=18, side="bottom")
        frame = tk.Frame(win, bg=PAPER)
        frame.pack(fill="both", expand=True, padx=18)
        self.text(self.button(footer, "", lambda: webbrowser.open(WEB_URL), kind="quiet", size=9), "เปิดเว็บ ↗", "Open web ↗").pack(side="left")
        if self.frameless:
            self.make_draggable(win, header, brand, words, wordmark, task, flow, caption)
            self.resize_grip(win, footer).pack(side="right", anchor="se", padx=(6, 0))
        self.text(self.button(footer, "", self.preferences, kind="quiet", size=9), "ตั้งค่า", "Settings").pack(side="right")
        self.windows.append(win)
        self.frames.append(frame)

    def save_geometry(self, win, key):
        self.settings[key] = win.geometry()

    def close(self):
        save_private(self.folder / "preferences.json", self.settings)
        if self.tray:
            self.tray.stop()
        self.root.destroy()

    @property
    def dark(self):
        return self.settings.get("theme") == "dark"

    def build_windows(self):
        apply_theme(self.settings.get("theme", "light"))
        self.make_window("TaskFlow", ("งานที่ต้องทำ", "To do"), "task_geometry", "360x520+60+80")
        self.make_window("TaskFlow Calendar", ("ปฏิทิน", "Calendar"), "calendar_geometry", "360x580+450+80")
        self.make_window("TaskFlow Todo", ("Todo", "Todo"), "todo_geometry", "360x460+840+80")
        if self.hidden:
            for win in self.windows:
                win.withdraw()

    def toggle_theme(self):
        # Colours are baked into every widget, so rebuild the three windows in place.
        self.settings["theme"] = "light" if self.dark else "dark"
        save_private(self.folder / "preferences.json", self.settings)
        for win in self.windows:
            win.destroy()
        self.windows, self.frames, self.texts = [], [], []
        self.build_windows()
        self.render()

    def toggle_language(self):
        self.settings["language"] = "en" if self.thai else "th"
        save_private(self.folder / "preferences.json", self.settings)
        self.render()

    def preferences(self):
        from tkinter import filedialog
        dialog = tk.Toplevel(self.root)
        dialog.title(self.tr("ตั้งค่า TaskFlow", "TaskFlow settings"))
        dialog.configure(bg=PAPER, padx=20, pady=18)
        dialog.resizable(False, False)
        self.label(dialog, self.tr("ตั้งค่า", "Settings"), size=13, weight="bold").pack(anchor="w")
        self.label(dialog, self.tr("สำรองเฉพาะภาษา ขนาด และตำแหน่ง ไม่รวมบัญชี",
                                   "Backup language, size and position only; no account tokens."),
                   fg=QUIET, size=9, wraplength=300, justify="left").pack(anchor="w", pady=(2, 14))
        def export():
            name = filedialog.asksaveasfilename(defaultextension=".json", initialfile="taskflow-preferences.json", parent=dialog)
            if name:
                Path(name).write_text(json.dumps({k: v for k,v in self.settings.items() if k in SETTINGS_KEYS}, ensure_ascii=False, indent=2), encoding="utf-8")
        def restore():
            name = filedialog.askopenfilename(filetypes=[("JSON", "*.json")], parent=dialog)
            if name:
                restored = read_settings(Path(name))
                self.settings.update(restored)
                for win, key in zip(self.windows, ["task_geometry", "calendar_geometry", "todo_geometry"]):
                    if key in restored:
                        try:
                            win.geometry(restored[key])
                        except tk.TclError:
                            pass
                save_private(self.folder / "preferences.json", self.settings)
                self.render()
        self.button(dialog, self.tr("ส่งออกการตั้งค่า", "Export settings"), export, kind="outline").pack(fill="x", pady=3)
        self.button(dialog, self.tr("กู้คืนการตั้งค่า", "Restore settings"), restore, kind="outline").pack(fill="x", pady=3)
        self.rule(dialog, pady=12)
        if self.state["signedIn"]:
            self.button(dialog, self.tr("ออกจากบัญชี", "Sign out"), lambda: (dialog.destroy(), self.submit(self.workspace.clear)), kind="quiet").pack(anchor="w")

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

    def submit(self, action, on_success=None):
        if self.busy:
            return
        self.busy = True
        self.error = ""
        self.after_success = on_success
        self.jobs.put(action)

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
            self.state = self.workspace.snapshot()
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

    def render(self):
        for widget, th, en in self.texts:
            widget.configure(text=self.tr(th, en))
        self.scrollables.clear()
        for frame in self.frames:
            for child in frame.winfo_children():
                child.destroy()
        if self.error:
            for frame in self.frames:
                note = self.label(frame, self.error, fg=WARM_INK, size=9, bg=WARM_WASH, padx=10, pady=6, anchor="w", justify="left")
                note.pack(side="bottom", fill="x", pady=(6, 4))
                self.wrap_with(frame, note, margin=24)
        if not self.state["signedIn"]:
            self.render_login(self.frames[0])
            for frame in self.frames[1:]:
                self.empty(frame, self.tr("เข้าสู่ระบบใน widget TaskFlow ก่อน", "Sign in in the TaskFlow widget first."))
        else:
            self.render_tasks(self.frames[0], self.state["tasks"])
            self.render_calendar(self.frames[1])
            self.render_todos(self.frames[2])

    def empty(self, frame, message):
        holder = tk.Frame(frame, bg=PAPER)
        holder.pack(fill="both", expand=True)
        self.label(holder, message, fg=FAINT, size=10, justify="center", wraplength=240).place(relx=0.5, rely=0.4, anchor="center")

    def render_login(self, frame):
        self.label(frame, self.tr("เข้าสู่ระบบ", "Sign in"), size=14, weight="bold").pack(anchor="w")
        self.label(frame, self.tr("ใช้บัญชีเดียวกับเว็บ TaskFlow", "Use your TaskFlow web account"), fg=QUIET, size=9).pack(anchor="w", pady=(0, 10))
        self.label(frame, self.tr("อีเมล", "Email"), fg=QUIET, size=9).pack(anchor="w", pady=(6, 3))
        email = self.entry(frame)
        email.pack(fill="x", ipady=7, ipadx=6)
        self.label(frame, self.tr("รหัสผ่าน", "Password"), fg=QUIET, size=9).pack(anchor="w", pady=(12, 3))
        password = self.entry(frame, show="•")
        password.pack(fill="x", ipady=7, ipadx=6)
        def login():
            mail, secret = email.get().strip(), password.get()
            if not mail or not secret or self.busy:
                return
            password.delete(0, "end")
            def sign_in():
                self.workspace.login(mail, secret)
                return self.workspace.sync_todos()
            self.submit(sign_in)
        email.bind("<Return>", lambda _: password.focus_set())
        password.bind("<Return>", lambda _: login())
        label = self.tr("กำลังเข้าสู่ระบบ…", "Signing in…") if self.busy else self.tr("เข้าสู่ระบบ", "Sign in")
        self.button(frame, label, login, pady=8).pack(fill="x", pady=(18, 0))

    def due(self, task):
        """('พฤ. 25 ธ.ค. · 18:00', 'อีก 3 วัน', colour) for a task's deadline."""
        day = dt.date.fromisoformat(task["due_date"])
        if self.thai:
            when = f"{TH_DAYS[day.weekday()]} {day.day} {TH_MONTHS[day.month - 1]}"
        else:
            when = f"{EN_DAYS[day.weekday()]} {day.day} {calendar.month_abbr[day.month]}"
        if task.get("due_time"):
            when += " · " + task["due_time"][:5]
        days = (day - dt.date.today()).days
        if days < 0:
            return when, self.tr(f"เลยกำหนด {-days} วัน", f"{-days}d overdue"), WARM_INK
        if days == 0:
            return when, self.tr("วันนี้", "Today"), WARM_INK
        if days == 1:
            return when, self.tr("พรุ่งนี้", "Tomorrow"), OLIVE
        return when, self.tr(f"อีก {days} วัน", f"in {days} days"), QUIET

    def section(self, frame, title, count=None):
        row = tk.Frame(frame, bg=PAPER)
        row.pack(fill="x", pady=(0, 6))
        self.label(row, title, size=11, weight="bold").pack(side="left")
        if count is not None:
            self.label(row, str(count), fg=OLIVE, size=9, weight="bold", bg=WASH, padx=7, pady=0).pack(side="left", padx=8)
        return row

    def render_tasks(self, frame, tasks, heading=True):
        if heading:
            self.section(frame, self.tr("งานที่ยังไม่เสร็จ", "Unfinished work"), len(tasks))
        if not tasks:
            self.empty(frame, self.tr("ไม่มีงานค้าง พักได้เลย", "Nothing due. Enjoy the break.") if heading
                       else self.tr("ไม่มีงานในวันนี้", "Nothing on this day"))
            return
        inner = self.scroll_area(frame)
        for task in tasks:
            row = tk.Frame(inner, bg=PAPER)
            row.pack(fill="x")
            self.check(row, False, lambda task_id=task["id"]: self.submit(lambda: self.workspace.complete(task_id))).pack(side="left", anchor="n", pady=(9, 0), padx=(0, 10))
            body = tk.Frame(row, bg=PAPER)
            body.pack(side="left", fill="x", expand=True, pady=8)
            title = self.label(body, task["title"], size=10, weight="bold", anchor="w", justify="left")
            title.pack(fill="x")
            when, relative, colour = self.due(task)
            meta = tk.Frame(body, bg=PAPER)
            meta.pack(anchor="w", pady=(1, 0))
            self.label(meta, when, fg=QUIET, size=9).pack(side="left")
            self.label(meta, "  " + relative, fg=colour, size=9, weight="bold").pack(side="left")
            if task.get("category"):
                self.label(meta, "  ·  " + task["category"], fg=FAINT, size=9).pack(side="left")
            wrapped = [title]
            if task.get("description"):
                note = self.label(body, task["description"], fg=QUIET, size=9, anchor="w", justify="left")
                note.pack(fill="x", pady=(2, 0))
                wrapped.append(note)
            self.wrap_with(body, *wrapped, margin=4)
            self.rule(inner)

    def render_todos(self, frame):
        todos = self.state.get("todos", [])
        open_count = sum(1 for todo in todos if not todo["completed"])
        self.section(frame, self.tr("จดไว้ก่อน ไม่ต้องกำหนดวัน", "Reminders, no deadline"), open_count)
        form = tk.Frame(frame, bg=PAPER)
        form.pack(fill="x", pady=(2, 8))
        entry = self.entry(form, textvariable=self.todo_draft)
        entry.pack(side="left", fill="x", expand=True, ipady=6, ipadx=6)
        def add():
            title = self.todo_draft.get().strip()
            if not 1 <= len(title) <= 240:
                return
            self.submit(lambda: self.workspace.save_todo(title=title), lambda: self.todo_draft.set(""))
        entry.bind("<Return>", lambda _: add())
        self.button(form, self.tr("เพิ่ม", "Add"), add, pady=6).pack(side="right", padx=(8, 0))
        done_count = len(todos) - open_count
        def toggle_completed():
            self.show_completed = not self.show_completed
            self.render()
        if done_count:
            text = (self.tr(f"ซ่อนที่เสร็จแล้ว ({done_count})", f"Hide completed ({done_count})") if self.show_completed
                    else self.tr(f"แสดงที่เสร็จแล้ว ({done_count})", f"Show completed ({done_count})"))
            self.button(frame, text, toggle_completed, kind="quiet", size=9, padx=0, pady=2).pack(anchor="e")
        visible = [todo for todo in todos if self.show_completed or not todo["completed"]]
        if not visible:
            self.empty(frame, self.tr("โล่งแล้ว จดเพิ่มได้เลย", "All clear. Add a reminder above."))
            return
        inner = self.scroll_area(frame)
        for todo in visible:
            row = tk.Frame(inner, bg=PAPER)
            row.pack(fill="x")
            toggle = lambda record=todo: self.submit(lambda: self.workspace.save_todo(todo_id=record["id"], completed=not record["completed"]))
            self.check(row, todo["completed"], toggle).pack(side="left", anchor="n", pady=(8, 0), padx=(0, 10))
            title = self.label(row, todo["title"], fg=FAINT if todo["completed"] else INK, size=10,
                               overstrike=todo["completed"], anchor="w", justify="left")
            title.pack(side="left", fill="x", expand=True, pady=9)
            self.wrap_with(row, title, margin=36)
            self.rule(inner)

    def shift(self, amount):
        year, month = divmod(self.month.year * 12 + self.month.month - 1 + amount, 12)
        self.month = dt.date(year, month + 1, 1)
        self.render()

    def pick(self, day):
        self.selected = day
        if day.month != self.month.month or day.year != self.month.year:
            self.month = day.replace(day=1)
        self.render()

    def render_calendar(self, frame):
        toolbar = tk.Frame(frame, bg=PAPER)
        toolbar.pack(fill="x", pady=(0, 4))
        month_name = TH_MONTHS_FULL[self.month.month - 1] if self.thai else calendar.month_name[self.month.month]
        self.label(toolbar, month_name, size=15, weight="bold").pack(side="left")
        self.label(toolbar, f" {self.month.year}", fg=OLIVE, size=15, family=SERIF, slant="italic").pack(side="left")
        self.button(toolbar, "›", lambda: self.shift(1), kind="outline", size=11, padx=7, pady=0).pack(side="right")
        self.button(toolbar, "‹", lambda: self.shift(-1), kind="outline", size=11, padx=7, pady=0).pack(side="right", padx=4)
        self.button(toolbar, self.tr("วันนี้", "Today"), self.today, kind="quiet", size=9).pack(side="right", padx=2)

        days = list(calendar.Calendar(calendar.SUNDAY).itermonthdates(self.month.year, self.month.month))
        weeks = len(days) // 7
        cell_h, head_h = 34, 24
        grid = tk.Canvas(frame, bg=PAPER, highlightthickness=0, height=head_h + weeks * cell_h + 4)
        grid.pack(fill="x", pady=(4, 6))
        tasks = self.state["tasks"]
        marked = {task["due_date"] for task in tasks}
        today = dt.date.today()
        names = TH_DAYS if self.thai else [d[0] for d in EN_DAYS]
        names = names[-1:] + names[:-1]  # The lists follow date.weekday(), which starts on Monday.

        def draw(width):
            grid.delete("all")
            cell_w = width / 7
            for col, name in enumerate(names):
                grid.create_text(cell_w * (col + 0.5), head_h / 2, text=name, fill=FAINT, font=self.font(9))
            grid.create_line(0, head_h, width, head_h, fill=RULE)
            for index, day in enumerate(days):
                x = cell_w * (index % 7 + 0.5)
                y = head_h + cell_h * (index // 7 + 0.5)
                r = 14
                in_month = day.month == self.month.month
                colour = INK if in_month else EDGE
                weight = "normal"
                if day == self.selected:
                    grid.create_oval(x - r, y - r, x + r, y + r, fill=OLIVE, outline="")
                    colour, weight = OLIVE_INK, "bold"
                elif day == today:
                    grid.create_oval(x - r, y - r, x + r, y + r, outline=OLIVE, width=1.5)
                    colour, weight = OLIVE, "bold"
                grid.create_text(x, y - (3 if day.isoformat() in marked else 0), text=str(day.day), fill=colour, font=self.font(10, weight))
                if day.isoformat() in marked:
                    dot = OLIVE_INK if day == self.selected else (WARM_INK if day < today else OLIVE)
                    grid.create_oval(x - 2, y + 7, x + 2, y + 11, fill=dot, outline="")

        def click(event):
            width = grid.winfo_width()
            if event.y < head_h or width <= 1:
                return
            index = (event.y - head_h) // cell_h * 7 + int(event.x // (width / 7))
            if 0 <= index < len(days):
                self.pick(days[index])

        grid.bind("<Configure>", lambda e: draw(e.width))
        grid.bind("<ButtonRelease-1>", click)
        grid.configure(cursor="hand2")

        chosen = [task for task in tasks if task["due_date"] == self.selected.isoformat()]
        day_row = tk.Frame(frame, bg=WASH)
        day_row.pack(fill="x", pady=(2, 4))
        tk.Frame(day_row, bg=MARGIN, width=2).pack(side="left", fill="y")
        if self.thai:
            heading = f"{TH_DAYS_FULL[self.selected.weekday()]}ที่ {self.selected.day} {TH_MONTHS_FULL[self.selected.month - 1]}"
        else:
            heading = self.selected.strftime("%A %d %B")
        self.label(day_row, heading, fg=INK, size=10, weight="bold", padx=10, pady=5).pack(side="left")
        self.label(day_row, self.tr(f"{len(chosen)} งาน", f"{len(chosen)} tasks"), fg=QUIET, size=9, padx=10).pack(side="right")
        self.render_tasks(frame, chosen, heading=False)

    def today(self):
        self.selected = dt.date.today()
        self.month = self.selected.replace(day=1)
        self.render()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--uninstall", action="store_true")
    parser.add_argument("--smoke-test", action="store_true", help="Construct all three windows without connecting to the cloud, then exit")
    parser.add_argument("--preview", action="store_true", help="Like --smoke-test with sample data, but stay open until quit (for design checks)")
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
