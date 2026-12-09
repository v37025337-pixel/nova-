import hashlib
import tempfile
import unittest
from pathlib import Path

from nova_core.cognition.kernel import Kernel
from nova_core.contracts import ContractError
from unittest.mock import patch

from nova_tools import browser_runtime


class BrowserRuntimeTests(unittest.TestCase):
    def test_https_origin_required(self):
        with patch.dict("os.environ", {"NOVA_BROWSER_RUNTIME_URL": "http://example.com"}):
            with self.assertRaisesRegex(ValueError, "HTTPS origin"):
                browser_runtime._base_url()

    def test_browser_observation_enters_kernel_journal_and_replays_offline(self):
        dom = b"<html><title>Kernel observation</title></html>"
        url = "https://browser-source.example/page"
        receipt = {
            "url": url,
            "final_url": url,
            "status": 200,
            "hex": dom.hex(),
            "sha256": hashlib.sha256(dom).hexdigest(),
            "bytes": len(dom),
            "received_at": "2026-12-09T17:00:00+00:00",
            "transport": "browser_chromium",
            "dns_policy": "browser_sandbox_public_resolution",
        }
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "state.sqlite"
            replay = Path(directory) / "replay.sqlite"
            with Kernel(source, create=True) as kernel:
                kernel.sense([url, "https://second-source.example/page"])
                result = kernel.observe_browser(receipt)
                self.assertEqual(result["status"], "OBSERVED")
                self.assertEqual(kernel.recall(0), dom)
                exported = kernel.export()
                self.assertEqual(exported["events"][-1]["kind"], "browser.observe")
            restored = Kernel.restore(exported, replay)
            self.assertEqual(restored["status"], "PASS")
            with Kernel(replay) as kernel:
                self.assertEqual(kernel.recall(0), dom)
                self.assertEqual(kernel.status()["raw"]["observations"], 1)

    def test_browser_snapshot_must_match_reserved_source(self):
        with tempfile.TemporaryDirectory() as directory, Kernel(Path(directory) / "state.sqlite", create=True) as kernel:
            kernel.sense(["https://one.example/page", "https://two.example/page"])
            with self.assertRaisesRegex(ContractError, "reserved source"):
                kernel.observe_browser({"url": "https://not-reserved.example/page"})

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
