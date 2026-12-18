"""S01 guardrails with no application, account, credential or network dependencies."""
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from deploy import bedside_demo, offline


class HelpOnly(unittest.TestCase):
    def setUp(self):
        self.html = offline.SOURCE.read_bytes().replace(b"\r\n", b"\n")

    def test_legacy_page_matches_reviewed_root(self):
        self.assertEqual(sha256(self.html).hexdigest(), offline.HELP_SHA256)
        self.assertEqual(offline.OUTPUT.read_bytes().replace(b"\r\n", b"\n"), self.html)

    def test_self_contained(self):
        page = self.html.decode("utf-8")
        self.assertEqual(re.findall(r'\bhref="([^"]*)"', page), ["data:,", "tel:120"])
        self.assertNotRegex(page.lower(), r"<(button|form|input|textarea|iframe|audio|video)\b|\bsrc=|http-equiv=.refresh")
        self.assertIn("本页不会自动呼救", page)
        self.assertIn("床边呼叫铃", page)
        self.assertIn("暂时停用", page)

    def test_only_the_device_bridge_script_is_allowed(self):
        page = self.html.decode("utf-8")
        script, = re.findall(r"<script>(.*?)</script>", page, re.S)
        digest = b64encode(sha256(script.encode()).digest()).decode()
        self.assertIn(f"script-src 'sha256-{digest}'", page)
        for rule in ["default-src", "connect-src", "base-uri", "form-action"]:
            self.assertIn(f"{rule} 'none'", page)

    def test_rebuilding_both_files_replaces_legacy_contents(self):
        with TemporaryDirectory() as temp:
            for module in [offline, bedside_demo]:
                destination = Path(temp) / module.OUTPUT.name
                destination.write_text("<button>old</button>", encoding="utf-8")
                with patch.object(module, "OUTPUT", destination):
                    self.assertEqual(module.build().read_bytes(), self.html)
                    self.assertEqual(module.build().read_bytes(), self.html)

    def test_refuse_changed_source_without_overwriting_good_export(self):
        with TemporaryDirectory() as temp:
            changed = Path(temp) / "unreviewed.html"
            changed.write_bytes(self.html + b"<script src='old.js'></script>")
            destination = Path(temp) / "previous.html"
            destination.write_bytes(self.html)
            with patch.object(offline, "SOURCE", changed):
                for module in [offline, bedside_demo]:
                    with patch.object(module, "OUTPUT", destination):
                        with self.assertRaises(ValueError):
                            module.build()
                        self.assertEqual(destination.read_bytes(), self.html)
