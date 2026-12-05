import re, subprocess, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class VersionTests(unittest.TestCase):
    def test_cli_version(self):
        src = (ROOT / "wt-platoon.py").read_text(encoding="utf-8")
        ver = re.search(r'^__version__ = "([^"]+)"', src, re.M).group(1)
        out = subprocess.run([sys.executable, str(ROOT / "wt-platoon.py"), "--version"],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), f"wt-platoon {ver}")


if __name__ == "__main__":
    unittest.main()
