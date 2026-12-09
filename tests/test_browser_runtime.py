import hashlib
import unittest
from unittest.mock import patch

from nova_tools import browser_runtime


class BrowserRuntimeTests(unittest.TestCase):
    def test_https_origin_required(self):
        with patch.dict("os.environ", {"NOVA_BROWSER_RUNTIME_URL": "http://example.com"}):
            with self.assertRaisesRegex(ValueError, "HTTPS origin"):
                browser_runtime._base_url()

    def test_observation_hash_matches_exact_dom(self):
        dom = "<html><title>Test</title></html>"
        payload = {
            "ok": True,
            "url": "https://example.com/",
            "browserVersion": "Chromium test",
            "title": "Test",
            "dom": dom,
            "profile": "ephemeral",
            "credentialsImported": False,
        }
        with patch.dict("os.environ", {"NOVA_BROWSER_RUNTIME_URL": "https://browser.example", "NOVA_BROWSER_BRIDGE_SECRET": "secret", "NOVA_BROWSER_SNAPSHOT_ID": "snap_test"}):
            with patch.object(browser_runtime, "_request", return_value=payload):
                observation, summary = browser_runtime.inspect("https://example.com/")
        self.assertEqual(observation["sha256"], hashlib.sha256(dom.encode()).hexdigest())
        self.assertEqual(observation["text"], dom)
        self.assertEqual(observation["media_type"], "text/html")
        self.assertEqual(summary["title"], "Test")


if __name__ == "__main__":
    unittest.main()
