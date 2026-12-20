"""Small installer checks; touch only a temp folder."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import install


class InstallTest(unittest.TestCase):
    def test_secret_keys_are_refused(self):
        with mock.patch.object(install, "HERE", Path(tempfile.mkdtemp()) / "a" / "b"), \
                mock.patch.dict("os.environ", {"NEXT_PUBLIC_SUPABASE_URL": "https://x.supabase.co",
                                               "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY": "sb_secret_abc"}, clear=True):
            with self.assertRaises(SystemExit):
                install.public_config({})

    def test_widget_paths_are_written_as_js_strings(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "taskflow.widget"
            install.write_widget(target, Path("/usr/bin/python3"), Path('/Users/a b/Library/x "y"/taskflow_ctl.py'))
            text = (target / "lib/paths.js").read_text()
            self.assertIn(json.dumps('/Users/a b/Library/x "y"/taskflow_ctl.py'), text)
            self.assertTrue((target / "tasks.jsx").exists())


if __name__ == "__main__":
    unittest.main()
