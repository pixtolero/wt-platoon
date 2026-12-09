import shutil
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


@unittest.skipUnless(shutil.which("dbus-run-session"), "dbus-run-session not installed")
class TrayTests(unittest.TestCase):
    def test_item_and_menu_over_a_private_session_bus(self):
        run = subprocess.run(
            ["dbus-run-session", "--", sys.executable, str(HERE / "tray_probe.py")],
            capture_output=True, text=True, timeout=60)
        if run.returncode == 77:
            self.skipTest("PyGObject / Gio not available")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)


if __name__ == "__main__":
    unittest.main()
