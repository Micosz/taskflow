"""Windows notification-area (tray) icon built on ctypes only, so the release needs no extra packages.

The icon runs its own Win32 message loop on a background thread. Menu callbacks run on that thread,
so callers must hand work to their UI thread (TaskFlow queues it for Tk) instead of touching widgets.
"""
import ctypes
from ctypes import wintypes
from pathlib import Path
import sys
import threading

WM_NULL = 0x0000
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205
WM_TRAY = 0x0400 + 20
NIM_ADD, NIM_DELETE = 0, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 0x1, 0x2, 0x4
MF_STRING, MF_SEPARATOR = 0x0, 0x800
TPM_RIGHTBUTTON, TPM_NONOTIFY, TPM_RETURNCMD = 0x2, 0x80, 0x100
IMAGE_ICON, LR_LOADFROMFILE, LR_DEFAULTSIZE = 1, 0x10, 0x40
IDI_APPLICATION = 32512

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
                ("szInfo", wintypes.WCHAR * 256), ("uVersion", wintypes.UINT), ("szInfoTitle", wintypes.WCHAR * 64),
                ("dwInfoFlags", wintypes.DWORD), ("guidItem", ctypes.c_ubyte * 16), ("hBalloonIcon", wintypes.HICON)]


def _api():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    signatures = [
        (user32.DefWindowProcW, LRESULT, [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]),
        (user32.RegisterClassW, wintypes.ATOM, [ctypes.POINTER(WNDCLASSW)]),
        (user32.UnregisterClassW, wintypes.BOOL, [wintypes.LPCWSTR, wintypes.HINSTANCE]),
        (user32.CreateWindowExW, wintypes.HWND, [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                                 ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                                 wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]),
        (user32.DestroyWindow, wintypes.BOOL, [wintypes.HWND]),
        (user32.GetMessageW, wintypes.BOOL, [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]),
        (user32.TranslateMessage, wintypes.BOOL, [ctypes.POINTER(wintypes.MSG)]),
        (user32.DispatchMessageW, LRESULT, [ctypes.POINTER(wintypes.MSG)]),
        (user32.PostMessageW, wintypes.BOOL, [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]),
        (user32.PostQuitMessage, None, [ctypes.c_int]),
        (user32.RegisterWindowMessageW, wintypes.UINT, [wintypes.LPCWSTR]),
        (user32.CreatePopupMenu, wintypes.HMENU, []),
        (user32.AppendMenuW, wintypes.BOOL, [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]),
        (user32.TrackPopupMenu, wintypes.BOOL, [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                                ctypes.c_int, wintypes.HWND, wintypes.LPVOID]),
        (user32.DestroyMenu, wintypes.BOOL, [wintypes.HMENU]),
        (user32.GetCursorPos, wintypes.BOOL, [ctypes.POINTER(wintypes.POINT)]),
        (user32.SetForegroundWindow, wintypes.BOOL, [wintypes.HWND]),
        (user32.LoadIconW, wintypes.HICON, [wintypes.HINSTANCE, wintypes.LPVOID]),
        (user32.LoadImageW, wintypes.HANDLE, [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                                              ctypes.c_int, ctypes.c_int, wintypes.UINT]),
        (shell32.Shell_NotifyIconW, wintypes.BOOL, [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]),
        (shell32.ExtractIconW, wintypes.HICON, [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT]),
        (kernel32.GetModuleHandleW, wintypes.HMODULE, [wintypes.LPCWSTR]),
    ]
    for function, restype, argtypes in signatures:
        function.restype, function.argtypes = restype, argtypes
    return user32, shell32, kernel32


def icon_file():
    """The bundled TaskFlow .ico, next to this file in source or inside the PyInstaller bundle."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "taskflow.ico"


class TrayIcon:
    """`menu_items()` returns [(label, callback) | None] each time the menu opens; None draws a separator."""

    def __init__(self, tooltip, menu_items, on_click):
        self.tooltip, self.menu_items, self.on_click = tooltip, menu_items, on_click
        self.hwnd = None
        self.ready = threading.Event()
        self.ok = False
        self.thread = None

    def start(self, timeout=5):
        self.thread = threading.Thread(target=self._run, name="TaskFlowTray", daemon=True)
        self.thread.start()
        self.ready.wait(timeout)
        return self.ok

    def stop(self):
        if self.hwnd:
            self.user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
        if self.thread and self.thread is not threading.current_thread():
            self.thread.join(2)

    def _load_icon(self):
        path = icon_file()
        if path.exists():
            icon = self.user32.LoadImageW(None, str(path), IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE)
            if icon:
                return icon
        icon = self.shell32.ExtractIconW(self.hinstance, sys.executable, 0)
        if icon and icon > 1:
            return icon
        return self.user32.LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION))

    def _add_icon(self):
        data = NOTIFYICONDATAW()
        data.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        data.hWnd, data.uID = self.hwnd, 1
        data.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        data.uCallbackMessage, data.hIcon = WM_TRAY, self.icon
        data.szTip = self.tooltip[:127]
        return bool(self.shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(data)))

    def _remove_icon(self):
        data = NOTIFYICONDATAW()
        data.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        data.hWnd, data.uID = self.hwnd, 1
        self.shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(data))

    def _show_menu(self):
        items = self.menu_items()
        menu = self.user32.CreatePopupMenu()
        try:
            for index, item in enumerate(items, start=1):
                if item is None:
                    self.user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
                else:
                    self.user32.AppendMenuW(menu, MF_STRING, index, item[0])
            point = wintypes.POINT()
            self.user32.GetCursorPos(ctypes.byref(point))
            # Without the foreground call and trailing WM_NULL the menu would not close when clicking elsewhere.
            self.user32.SetForegroundWindow(self.hwnd)
            chosen = self.user32.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_NONOTIFY | TPM_RETURNCMD,
                                                point.x, point.y, 0, self.hwnd, None)
            self.user32.PostMessageW(self.hwnd, WM_NULL, 0, 0)
        finally:
            self.user32.DestroyMenu(menu)
        if chosen and items[chosen - 1] is not None:
            items[chosen - 1][1]()

    def _window_proc(self, hwnd, message, wparam, lparam):
        try:
            if message == WM_TRAY:
                event = lparam & 0xFFFF
                if event == WM_LBUTTONUP:
                    self.on_click()
                elif event == WM_RBUTTONUP:
                    self._show_menu()
                return 0
            if message == self.taskbar_created:
                self._add_icon()  # Explorer restarted; its tray forgot every icon.
                return 0
            if message == WM_CLOSE:
                self.user32.DestroyWindow(hwnd)
                return 0
            if message == WM_DESTROY:
                self._remove_icon()
                self.user32.PostQuitMessage(0)
                return 0
        except Exception:
            pass  # Never let a Python error unwind through the Win32 callback.
        return self.user32.DefWindowProcW(hwnd, message, wparam, lparam)

    def _run(self):
        try:
            self.user32, self.shell32, kernel32 = _api()
            self.hinstance = kernel32.GetModuleHandleW(None)
            self.taskbar_created = self.user32.RegisterWindowMessageW("TaskbarCreated")
            self._proc = WNDPROC(self._window_proc)  # Keep a reference or ctypes frees the callback.
            class_name = "TaskFlowTrayWindow"
            window_class = WNDCLASSW(lpfnWndProc=self._proc, hInstance=self.hinstance, lpszClassName=class_name)
            self.user32.RegisterClassW(ctypes.byref(window_class))
            # A hidden top-level window (not message-only) so it also receives the TaskbarCreated broadcast.
            self.hwnd = self.user32.CreateWindowExW(0, class_name, "TaskFlow tray", 0, 0, 0, 0, 0,
                                                    None, None, self.hinstance, None)
            if not self.hwnd:
                raise OSError("CreateWindowExW failed")
            self.icon = self._load_icon()
            self.ok = self._add_icon()
            if not self.ok:
                self.user32.DestroyWindow(self.hwnd)
                self.hwnd = None
        except Exception:
            self.ok = False
        finally:
            self.ready.set()
        if not self.ok:
            return
        message = wintypes.MSG()
        while self.user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            self.user32.TranslateMessage(ctypes.byref(message))
            self.user32.DispatchMessageW(ctypes.byref(message))
        self.hwnd = None
        self.user32.UnregisterClassW(class_name, self.hinstance)
