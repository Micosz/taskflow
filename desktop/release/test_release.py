"""Release boundaries: no private credentials in settings or public configuration."""
import datetime as dt
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
import zipfile
from build_release import validate_public
import portable
from portable import course_ink, read_settings
from stage import ART, GROW, SWAY, moon_phase


class ReleaseTests(unittest.TestCase):
    def test_widget_metadata_matches_release_version(self):
        root = Path(__file__).resolve().parents[2]
        version = json.loads((root / "package.json").read_text())["version"]
        for package in (root / "desktop/kde-widget").glob("*plasmoid/metadata.json"):
            self.assertEqual(json.loads(package.read_text(encoding="utf-8"))["KPlugin"]["Version"], version)

    def test_rejects_admin_and_malformed_public_config(self):
        for key in ["sb_secret_admin", "not-a-public-key", "ey.a.b"]:
            with self.assertRaises(ValueError):
                validate_public({"url": "https://example.supabase.co", "key": key})
        with self.assertRaises(ValueError):
            validate_public({"url": "http://example.test", "key": "sb_publishable_demo"})
        self.assertEqual(validate_public({"url": "https://example.supabase.co", "key": "sb_publishable_demo"})["key"], "sb_publishable_demo")

    def test_preferences_restore_excludes_credentials_and_task_data(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text(json.dumps({"language": "en", "task_geometry": "380x520+1+2", "session": {"access_token": "secret"}, "password": "secret", "tasks": ["private"], "calendar_geometry": {"not": "text"}}))
            self.assertEqual(read_settings(path), {"language": "en", "task_geometry": "380x520+1+2"})
            path.write_text("corrupt")
            self.assertEqual(read_settings(path), {})

    def test_artwork_has_every_frame_the_animation_asks_for(self):
        for theme in ("dark", "light"):
            for name in ("sky", "hills"):
                self.assertTrue((ART / f"{name}-{theme}.png").is_file())
            for plant in ("olive", "grass"):
                with zipfile.ZipFile(ART / f"{plant}-{theme}.zip") as archive:
                    self.assertEqual(archive.namelist(), [f"{index:02}.png" for index in range(GROW + SWAY)])

    def test_moon_phase_and_course_colour(self):
        self.assertAlmostEqual(moon_phase(dt.date(2026, 12, 24)), 0.5, delta=0.03)  # full moon
        self.assertLess(min(moon_phase(dt.date(2026, 12, 9)), 1 - moon_phase(dt.date(2026, 12, 9))), 0.03)  # new moon
        self.assertEqual(course_ink("CS361 — Software Eng"), course_ink("cs361"))  # same rule as the website

    @unittest.skipUnless(sys.platform == "win32", "taskbar buttons are a Windows matter")
    def test_widgets_never_get_a_taskbar_button(self):
        import ctypes
        import tkinter as tk
        from unittest import mock
        style = ctypes.WinDLL("user32").GetWindowLongW

        def settle(root, seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                root.update()
                time.sleep(0.01)

        def check(app, moment):
            windows = [(pane.kind, pane.win) for pane in app.panes] + ([("settings", app.dialog)] if app.dialog else [])
            for kind, win in windows:
                handle = ctypes.c_void_p(portable.top_level_handle(win))
                self.assertTrue(ctypes.WinDLL("user32").IsWindow(handle))
                bits = style(handle, -20)  # GWL_EXSTYLE
                self.assertTrue(bits & 0x80, f"{kind} has no tool window style {moment}: {bits & 0xFFFFFFFF:#x}")
                self.assertFalse(bits & 0x40000, f"{kind} asks for a taskbar button {moment}")

        with tempfile.TemporaryDirectory() as directory:
            settings = json.loads((Path(__file__).parent / "public-settings.json").read_text(encoding="utf-8"))
            workspace = portable.Workspace(settings, Path(directory) / "state")
            workspace.sync = workspace.sync_todos = workspace.snapshot
            root = tk.Tk()
            with mock.patch.object(portable.Widgets, "start_tray", lambda self: mock.Mock()):
                app = portable.Widgets(root, workspace, Path(directory))
                settle(root, 1.2)
                check(app, "after opening")
                app.toggle_visible()
                settle(root, 0.6)
                app.toggle_visible()
                settle(root, 0.8)
                check(app, "after hiding and showing")
                app.toggle_theme()
                settle(root, 1.5)
                check(app, "after changing theme")
                app.preferences()
                settle(root, 0.6)
                check(app, "with settings open")
                app.close()

    @unittest.skipUnless(sys.platform == "win32", "frameless widgets are a Windows matter")
    def test_locked_layout_comes_back(self):
        import tkinter as tk
        from unittest import mock
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            settings = json.loads((Path(__file__).parent / "public-settings.json").read_text(encoding="utf-8"))
            (folder / "preferences.json").write_text(json.dumps({"motion": "off", "task_geometry": "380x520+86+61"}))

            def start():
                workspace = portable.Workspace(settings, folder / "state")
                workspace.sync = workspace.sync_todos = workspace.snapshot
                root = tk.Tk()
                app = portable.Widgets(root, workspace, folder)
                root.update()
                return root, app

            with mock.patch.object(portable.Widgets, "start_tray", lambda self: mock.Mock()):
                root, app = start()
                app.toggle_lock()
                places = [pane.win.geometry() for pane in app.panes]
                self.assertEqual(places[0], "380x520+86+61")
                for pane in app.panes:
                    pane.win.geometry("400x500+5+5")
                root.update()
                for pane in app.panes:
                    pane.hold()
                root.update()
                self.assertEqual([pane.win.geometry() for pane in app.panes], places)
                root.destroy()  # Like a shutdown: close() never runs.
                root, app = start()
                self.assertTrue(app.locked)
                self.assertEqual([pane.win.geometry() for pane in app.panes], places)
                app.toggle_lock()
                self.assertFalse(app.locked)
                app.close()


if __name__ == "__main__":
    unittest.main()
