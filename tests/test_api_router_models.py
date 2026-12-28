# -*- coding: utf-8 -*-
import importlib.util
import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from core.bunker_core import BunkerDLP


def _load_api_router():
    root = Path(__file__).resolve().parent.parent
    fp = root / "plugins" / "ext_api_router" / "plugin.py"
    spec = importlib.util.spec_from_file_location("ext_api_router_test", str(fp))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _FakeHTTPResponse:
    def __init__(self, payload: dict, status: int = 200):
        self._buf = BytesIO(json.dumps(payload).encode("utf-8"))
        self.status = status

    def read(self):
        return self._buf.read()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestApiRouterModels(unittest.TestCase):
    def test_01_all_presets_valid_endpoints(self):
        mod = _load_api_router()
        self.assertTrue(len(mod.PRESETS) >= 5)
        for title, cfg in mod.PRESETS.items():
            url, model, _key, _hint = cfg
            self.assertTrue(url.startswith("http://") or url.startswith("https://"), title)
            self.assertFalse(url.endswith("/"), f"Trailing slash in {title}: {url}")
            self.assertTrue(bool(model.strip()), f"Empty model in {title}")

    def test_02_mock_models_and_chat_dlp_roundtrip(self):
        mod = _load_api_router()
        with tempfile.TemporaryDirectory() as td:
            dlp = BunkerDLP(td)
            test_ip = "10.20.30.40"
            test_key = "sk-proj-testkey1234567890abcdef"
            safe_in, masked = dlp.sanitize(f"Connect to {test_ip} with {test_key}")
            self.assertEqual(masked, 2)
            self.assertNotIn(test_ip, safe_in)

            def _fake_urlopen(req, timeout=20):
                if req.full_url.endswith("/models"):
                    return _FakeHTTPResponse({"data": [{"id": "model-b"}, {"id": "model-a:free"}]})
                body = json.loads(req.data.decode("utf-8"))
                msg = body["messages"][0]["content"]
                self.assertNotIn(test_ip, msg)
                return _FakeHTTPResponse({"choices": [{"message": {"content": f"Echo: {msg}"}}]})

            with patch("urllib.request.urlopen", side_effect=_fake_urlopen) as m_open:
                url, model, key, _ = next(iter(mod.PRESETS.values()))
                import urllib.request
                r1 = urllib.request.urlopen(urllib.request.Request(url + "/models"))
                data = json.loads(r1.read().decode("utf-8"))
                self.assertEqual(len(data["data"]), 2)
                req2 = urllib.request.Request(url + "/chat/completions", data=json.dumps({"model": model, "messages": [{"role": "user", "content": safe_in}]}).encode("utf-8"))
                r2 = urllib.request.urlopen(req2)
                ans = dlp.restore(json.loads(r2.read().decode("utf-8"))["choices"][0]["message"]["content"])
                self.assertIn(test_ip, ans)
                self.assertIn(test_key, ans)
                self.assertEqual(m_open.call_count, 2)


if __name__ == "__main__":
    unittest.main()
