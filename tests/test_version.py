import json
from pathlib import Path
import unittest

from leetcode_agent import __version__


class VersionTests(unittest.TestCase):
    def test_extension_and_service_versions_match(self):
        manifest_path = Path(__file__).resolve().parents[1] / "browser-extension" / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["version"], __version__)


if __name__ == "__main__":
    unittest.main()
