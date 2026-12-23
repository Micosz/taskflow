"""Release boundaries: no private credentials in settings or public configuration."""
import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from build_release import validate_public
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


if __name__ == "__main__":
    unittest.main()
