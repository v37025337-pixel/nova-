import io
import json
import unittest
from unittest.mock import patch

from nova_tools import astra_client


class FakeResponse:
    def __init__(self, payload):
        self.payload = io.BytesIO(json.dumps(payload).encode())

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def read(self):
        return self.payload.read()


class AstraClientTests(unittest.TestCase):
    def test_requires_api_key(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(ValueError, "OPENAI_API_KEY"):
                astra_client.respond("test")

    def test_extracts_responses_api_output_text(self):
        payload = {
            "output": [
                {"type": "reasoning", "summary": []},
                {"type": "message", "content": [
                    {"type": "output_text", "text": "Astra answer"}
                ]},
            ]
        }
        with patch.object(astra_client, "urlopen", return_value=FakeResponse(payload)) as mocked:
            answer = astra_client.respond("test prompt", api_key="test-key")
        self.assertEqual(answer, "Astra answer")
        request = mocked.call_args.args[0]
        sent = json.loads(request.data.decode())
        self.assertEqual(sent["model"], "gpt-6.3-astra")
        self.assertFalse(sent["store"])
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")

    def test_rejects_non_https_endpoint(self):
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            astra_client.respond("test", api_key="test-key", endpoint="http://localhost")


if __name__ == "__main__":
    unittest.main()
