"""Small checks for taskflow_ctl; no companion or network needed."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).with_name("taskflow_ctl.py")


def ctl(config, *args):
    env = dict(os.environ, TASKFLOW_CONFIG=str(config))
    out = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env)
    assert out.returncode == 0 and not out.stderr
    return out.stdout


class CtlTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.config = Path(self.dir.name) / "config.json"
        self.config.write_text(json.dumps({"token": "secret-token-value", "port": 9}))
        self.config.chmod(0o600)

    def tearDown(self):
        self.dir.cleanup()

    def test_bad_id_is_rejected_before_any_request(self):
        self.assertEqual(json.loads(ctl(self.config, "complete", "1; rm -rf ~"))["error"], "invalid-id")

    def test_config_readable_by_others_is_refused(self):
        self.config.chmod(0o644)
        self.assertEqual(json.loads(ctl(self.config, "state"))["error"], "config-permissions")

    def test_offline_companion_gives_json_without_token(self):
        out = ctl(self.config, "state")
        self.assertEqual(json.loads(out), {"ok": False, "error": "companion-offline"})
        self.assertNotIn("secret-token-value", out)


if __name__ == "__main__":
    unittest.main()
