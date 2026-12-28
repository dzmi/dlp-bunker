# -*- coding: utf-8 -*-
import ast
import os
import tempfile
import unittest
from pathlib import Path
from core.bunker_core import BunkerDLP, BunkerPatcher
from core.plugin_manager import PluginRegistry


class TestBunkerPortability(unittest.TestCase):
    def test_01_dlp_roundtrip_and_vault(self):
        with tempfile.TemporaryDirectory() as td:
            dlp = BunkerDLP(td)
            dlp.set_custom_terms(["PLC_MAIN_SRV"])
            test_key = "sk-testsecretkey1234567890"
            src = f'api_key = "{test_key}"\nhost = "10.10.10.5"\nsrv = "PLC_MAIN_SRV"'
            safe, cnt = dlp.sanitize(src)
            self.assertEqual(cnt, 3)
            self.assertNotIn(test_key, safe)
            self.assertEqual(BunkerDLP(td).restore(safe), src)

    def test_02_patcher_safety_preview_and_rollback(self):
        with tempfile.TemporaryDirectory() as td:
            patcher = BunkerPatcher(td)
            ok_trav, _ = patcher.apply_payload('{"actions": [{"action": "create_file", "file": "../bad.py", "content": "x=1"}]}')
            self.assertFalse(ok_trav)
            fp = Path(td) / "app.py"
            fp.write_text("VAL = 1\n", encoding="utf-8")
            ok_prev, diff_txt = patcher.preview_payload('{"actions": [{"action": "replace_block", "file": "app.py", "old": "VAL = 1", "new": "VAL = 2"}]}')
            self.assertTrue(ok_prev)
            self.assertIn("+VAL = 2", diff_txt)
            ok_app, _ = patcher.apply_payload('{"actions": [{"action": "replace_block", "file": "app.py", "old": "VAL = 1", "new": "VAL = 2"}]}')
            self.assertTrue(ok_app)
            ok_rb, _ = patcher.rollback_last()
            self.assertTrue(ok_rb)
            self.assertEqual(fp.read_text(encoding="utf-8"), "VAL = 1\n")

    def test_03_core_isolation_and_all_plugins(self):
        root = Path(__file__).resolve().parent.parent
        for fp in list((root / "core").glob("*.py")) + list((root / "ui_core").glob("*.py")) + [root / "main.py"]:
            if not fp.is_file():
                continue
            tree = ast.parse(fp.read_text(encoding="utf-8"), filename=str(fp))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for al in node.names:
                        self.assertFalse(al.name.startswith("plugins"))
                elif isinstance(node, ast.ImportFrom) and node.module:
                    self.assertFalse(node.module.startswith("plugins"))
        reg = PluginRegistry(str(root / "plugins"))
        loaded = reg.discover_and_load(None)
        self.assertTrue(len(loaded) >= 12)

    def test_04_protected_vault_no_plaintext_secrets(self):
        with tempfile.TemporaryDirectory() as td:
            dlp = BunkerDLP(td)
            test_tok = "sk-vaultsecrettoken12345678"
            dlp.sanitize(f'token = "{test_tok}"')
            raw_disk = (Path(td) / ".codegen_studio" / "dlp_vault.json").read_text(encoding="utf-8")
            if os.name == "nt":
                self.assertIn("win_dpapi_v1", raw_disk)
                self.assertNotIn(test_tok, raw_disk)

    def test_05_dlp_masks_absolute_paths_preserves_relative(self):
        with tempfile.TemporaryDirectory() as td:
            dlp = BunkerDLP(td)
            abs_p = "/home/operator/secret_proj/log.txt"
            src = f'err_path = "{abs_p}"\nrel_file = "core/bunker_core.py"'
            safe, cnt = dlp.sanitize(src)
            self.assertEqual(cnt, 1)
            self.assertNotIn("operator", safe)
            self.assertIn("core/bunker_core.py", safe)
            self.assertEqual(dlp.restore(safe), src)

    def test_06_dlp_morphology_and_translit(self):
        with tempfile.TemporaryDirectory() as td:
            dlp = BunkerDLP(td)
            dlp.set_custom_terms(["Гомель"])
            src = "Филиал в Гомеле, сервер gomel_srv_01 и узел Homiel_PLC"
            safe, cnt = dlp.sanitize(src)
            self.assertEqual(cnt, 3)
            self.assertNotIn("Гомеле", safe)
            self.assertNotIn("gomel", safe.lower())
            self.assertNotIn("homiel", safe.lower())
            self.assertEqual(dlp.restore(safe), src)


if __name__ == "__main__":
    unittest.main()
