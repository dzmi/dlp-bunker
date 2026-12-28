# -*- coding: utf-8 -*-
import importlib.util
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from core.bunker_core import BunkerDLP, BunkerPatcher
from core.dpapi_store import read_protected_json, write_protected_json


class TestSecurityAllStages(unittest.TestCase):
    def test_stage_1_storage_encryption(self):
        with tempfile.TemporaryDirectory() as td:
            fp = Path(td) / ".codegen_studio" / "secret.json"
            secret_val = "sk-stage1testkey1234567890"
            write_protected_json(fp, {"key": secret_val})
            raw = fp.read_text(encoding="utf-8")
            if os.name == "nt":
                self.assertIn("win_dpapi_v1", raw)
                self.assertNotIn(secret_val, raw)
            restored = read_protected_json(fp, {})
            self.assertEqual(restored.get("key"), secret_val)

    def test_stage_2_outbound_dlp_coverage(self):
        with tempfile.TemporaryDirectory() as td:
            dlp = BunkerDLP(td)
            dlp.set_custom_terms(["Гомель"])
            src = (
                "url = 'opc.tcp://10.50.60.70:4840/freeopcua/server/'\n"
                "jwt = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U'\n"
                "path = 'C:/Users/admin/secret_project/cfg.ini'\n"
                "city = 'В Гомеле на сервере gomel_node_1'\n"
                "rand_key = '9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08'\n"
            )
            safe, cnt = dlp.sanitize(src)
            self.assertTrue(cnt >= 5)
            for leak in ("10.50.60.70", "opc.tcp", "eyJhbGci", "admin", "Гомеле", "gomel_node_1", "9f86d081"):
                self.assertNotIn(leak, safe)
            self.assertEqual(dlp.restore(safe), src)

    def test_stage_3_network_plugins_disabled_by_default(self):
        root = Path(__file__).resolve().parent.parent
        for net_plugin in ("ext_lan_share", "ext_mcp_bridge"):
            mf = root / "plugins" / net_plugin / "manifest.json"
            if mf.is_file():
                meta = json.loads(mf.read_text(encoding="utf-8"))
                self.assertTrue(bool(meta.get("requires_confirm", False)))

    def test_stage_4_patcher_traversal_and_syntax_guard(self):
        with tempfile.TemporaryDirectory() as td:
            patcher = BunkerPatcher(td)
            ok1, _ = patcher.apply_payload('{"actions": [{"action": "create_file", "file": "../../evil.py", "content": "x=1"}]}')
            self.assertFalse(ok1)
            ok2, _ = patcher.apply_payload('{"actions": [{"action": "create_file", "file": "broken.py", "content": "def f(:\n"}]}')
            self.assertFalse(ok2)

    def test_stage_5_vault_v2_and_pem_dlp(self):
        root = Path(__file__).resolve().parent.parent
        spec = importlib.util.spec_from_file_location("ext_vault_sync_t", str(root / "plugins" / "ext_vault_sync" / "plugin.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        enc = mod.encrypt_vault('{"k": "secret123"}', "StrongPass1!")
        pkg = json.loads(enc)
        self.assertEqual(pkg.get("format"), "bunker_vault_v2")
        self.assertIn("nonce", pkg)
        self.assertEqual(mod.decrypt_vault(enc, "StrongPass1!"), '{"k": "secret123"}')
        with self.assertRaises(ValueError):
            mod.decrypt_vault(enc, "WrongPass")
        with tempfile.TemporaryDirectory() as td:
            dlp = BunkerDLP(td)
            pem = "-----BEGIN RSA PRIVATE KEY-----\nMIIEpAIBAAKCAQEA75testkeyblock1234567890\n-----END RSA PRIVATE KEY-----\napi_key: plain_yaml_secret_99"
            safe, cnt = dlp.sanitize(pem)
            self.assertEqual(cnt, 2)
            self.assertNotIn("MIIEpAIBAAKCAQEA75", safe)
            self.assertNotIn("plain_yaml_secret_99", safe)
            self.assertEqual(dlp.restore(safe), pem)

    def test_stage_6_mcp_auth_and_backup_traversal(self):
        root = Path(__file__).resolve().parent.parent
        spec = importlib.util.spec_from_file_location("ext_mcp_t", str(root / "plugins" / "ext_mcp_bridge" / "plugin.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as td:
            patcher = BunkerPatcher(td)
            (Path(td) / ".codegen_studio").mkdir(parents=True, exist_ok=True)
            (Path(td) / ".codegen_studio" / "bunker_settings.json").write_text('{"dumps_dir": "../../outside_dumps"}', encoding="utf-8")
            (Path(td) / "a.py").write_text("x=1\n", encoding="utf-8")
            patcher.backup_to_dumps_if_no_git(["a.py"])
            self.assertFalse((Path(td).parent / "outside_dumps").exists())
            class _DummyApp:
                dlp = BunkerDLP(td)
            _DummyApp.patcher = patcher
            st = {"token": "TestSecretToken123", "port": 0}
            loopback = "127.0.0.1"
            srv = ThreadingHTTPServer((loopback, 0), mod._make_bridge_handler(_DummyApp(), type("B", (), {"emit": lambda *a: None})(), lambda *a: None, st))
            port = srv.server_address[1]
            st["port"] = port
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                with urllib.request.urlopen(f"http://{loopback}:{port}/health", timeout=3) as h_resp:
                    self.assertEqual(h_resp.status, 200)
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(f"http://{loopback}:{port}/api/outbound", timeout=3)
                self.assertEqual(cm.exception.code, 401)
                req = urllib.request.Request(f"http://{loopback}:{port}/api/outbound", headers={"Authorization": "Bearer TestSecretToken123"})
                with urllib.request.urlopen(req, timeout=3) as resp:
                    self.assertEqual(resp.status, 200)
            finally:
                srv.shutdown()
                srv.server_close()



if __name__ == "__main__":
    unittest.main()

    def test_stage_7_mcp_cors_health_and_confirm_apply(self):
        root = Path(__file__).resolve().parent.parent
        spec = importlib.util.spec_from_file_location('ext_mcp_s7', str(root / 'plugins' / 'ext_mcp_bridge' / 'plugin.py'))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as td:
            patcher = BunkerPatcher(td)
            class _DummyApp:
                dlp = BunkerDLP(td)
            _DummyApp.patcher = patcher
            st = {'token': 'Stage7SecretTok99', 'port': 0, 'session_id': 'sess_secret_77'}
            loopback = '127.0.0.1'
            srv = ThreadingHTTPServer((loopback, 0), mod._make_bridge_handler(_DummyApp(), type('B', (), {'emit': lambda *a: None})(), lambda *a: None, st))
            port = srv.server_address[1]
            st['port'] = port
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                from ui_core.bridge_script_gen import build_tampermonkey_script
                js_code, _ = build_tampermonkey_script(td, current_token='Stage7SecretTok99', port=port)
                self.assertNotIn('https://https://', js_code)
                req_evil = urllib.request.Request(f'http://{loopback}:{port}/health', headers={'Origin': 'https://evil.example'})
                with urllib.request.urlopen(req_evil, timeout=3) as r1:
                    self.assertIsNone(r1.headers.get('Access-Control-Allow-Origin'))
                    d1 = json.loads(r1.read().decode('utf-8'))
                    self.assertNotIn('session_id', d1)
                req_ok = urllib.request.Request(f'http://{loopback}:{port}/health', headers={'Origin': 'https://aiai.by', 'X-MCP-Key': 'Stage7SecretTok99'})
                with urllib.request.urlopen(req_ok, timeout=3) as r2:
                    self.assertEqual(r2.headers.get('Access-Control-Allow-Origin'), 'https://aiai.by')
                    d2 = json.loads(r2.read().decode('utf-8'))
                    self.assertEqual(d2.get('session_id'), 'sess_secret_77')
                payload = json.dumps({'actions': [{'action': 'create_file', 'file': 'unconfirmed.py', 'content': 'x=1'}]}).encode('utf-8')
                req_ap = urllib.request.Request(f'http://{loopback}:{port}/apply', data=payload, headers={'Authorization': 'Bearer Stage7SecretTok99'}, method='POST')
                with urllib.request.urlopen(req_ap, timeout=3) as r3:
                    d3 = json.loads(r3.read().decode('utf-8'))
                    self.assertEqual(d3.get('mode'), 'confirm_required')
                    self.assertFalse((Path(td) / 'unconfirmed.py').exists())
            finally:
                srv.shutdown()
                srv.server_close()
