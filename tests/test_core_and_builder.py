# -*- coding: utf-8 -*-
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from build_bunker_zip import build_zip
from core.bunker_core import BunkerDLP, BunkerPatcher, extract_clean_json
from core.plugin_manager import EventBus, PluginRegistry


class TestCoreAndBuilder(unittest.TestCase):
    def test_01_build_bunker_zip_excludes_plugins_and_secrets(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "main.py").write_text("print('ok')\n", encoding="utf-8")
            (root / "core").mkdir()
            (root / "core" / "bunker_core.py").write_text("X = 1\n", encoding="utf-8")
            (root / "ui_core").mkdir()
            (root / "ui_core" / "bunker_window.py").write_text("Y = 2\n", encoding="utf-8")
            (root / "plugins" / "ext_secret").mkdir(parents=True)
            (root / "plugins" / "ext_secret" / "plugin.py").write_text("Z = 3\n", encoding="utf-8")
            (root / ".codegen_studio").mkdir()
            (root / ".codegen_studio" / "dlp_vault.json").write_text("{}", encoding="utf-8")

            zp = build_zip(str(root))
            self.assertTrue(zp.is_file())
            with zipfile.ZipFile(zp, "r") as zf:
                names = zf.namelist()
                self.assertIn("dlp_bunker_core/main.py", names)
                self.assertIn("dlp_bunker_core/core/bunker_core.py", names)
                self.assertIn("dlp_bunker_core/README_RUN.txt", names)
                self.assertFalse(any("plugins/" in n for n in names))
                self.assertFalse(any(".codegen_studio" in n for n in names))

    def test_02_event_bus_and_plugin_registry_disabled(self):
        bus = EventBus()
        seen = []
        bus.on("demo", lambda x: (_ for _ in ()).throw(RuntimeError("boom")))
        bus.on("demo", lambda x: seen.append(x) or x * 2)
        res = bus.emit("demo", 21)
        self.assertEqual(seen, [21])
        self.assertEqual(res, [42])

        with tempfile.TemporaryDirectory() as td:
            pdir = Path(td)
            (pdir / "ext_on").mkdir()
            (pdir / "ext_on" / "manifest.json").write_text(json.dumps({"enabled": True}), encoding="utf-8")
            (pdir / "ext_on" / "plugin.py").write_text("LOADED = True\ndef setup(app, bus): bus.on('ping', lambda: 'pong')\n", encoding="utf-8")
            (pdir / "ext_off").mkdir()
            (pdir / "ext_off" / "manifest.json").write_text(json.dumps({"enabled": False}), encoding="utf-8")
            (pdir / "ext_off" / "plugin.py").write_text("LOADED = True\n", encoding="utf-8")

            reg = PluginRegistry(str(pdir))
            loaded = reg.discover_and_load(None)
            self.assertIn("ext_on", loaded)
            self.assertNotIn("ext_off", loaded)
            self.assertEqual(reg.bus.emit("ping"), ["pong"])

    def test_03_patcher_closest_snippet_and_slices(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "mod.py").write_text("class Engine:\n    def run(self):\n        return 99\n\ndef calc(a, b):\n    res = a + b\n    return res\n", encoding="utf-8")
            patcher = BunkerPatcher(td)
            payload = json.dumps({"actions": [{"action": "replace_block", "file": "mod.py", "old": "def calc(a, b):\n    res = a - b\n    return res", "new": "pass"}]})
            ok, err = patcher.apply_payload(payload)
            self.assertFalse(ok)
            self.assertIn("ближайшее совпадение", err)
            self.assertIn("Реальный код в файле", err)

            ok_s, sl = patcher.extract_slices('{"need_ast": true, "need_slices": [{"file": "mod.py", "symbols": ["Engine.run", "calc"]}]}')
            self.assertTrue(ok_s)
            self.assertIn("def run(self)", sl)
            self.assertIn("def calc(a, b)", sl)

            ok_rng, sl_rng = patcher.extract_slices('{"need_context": [{"file": "mod.py", "start_line": 1, "end_line": 3}]}')
            self.assertTrue(ok_rng)
            self.assertIn("class Engine:", sl_rng)

    def test_04_export_filters_temp_bundles_and_logs(self):
        from plugins.ext_bundle_builder.plugin import _collect_clean_files
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "main.py").write_text("print(1)\n", encoding="utf-8")
            (root / "Ai_2_clean_bundle.json").write_text("{}", encoding="utf-8")
            (root / "debug_log.txt").write_text("log", encoding="utf-8")
            collected = {p.name for p in _collect_clean_files(root)}
            self.assertIn("main.py", collected)
            self.assertNotIn("Ai_2_clean_bundle.json", collected)
            self.assertNotIn("debug_log.txt", collected)

    def test_05_line_range_replace_upsert_and_dlp_escape_guard(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = (
                "class Worker:\n"
                "    def step(self):\n"
                "        return 1\n"
                "\n"
                "def helper():\n"
                "    return 'old'\n"
            )
            (root / "app.py").write_text(src, encoding="utf-8")
            patcher = BunkerPatcher(td)

            p_lines = json.dumps({
                "actions": [{
                    "action": "replace_block",
                    "file": "app.py",
                    "start_line": 5,
                    "end_line": 6,
                    "new_text": "def helper():\n    return 'new'"
                }]
            })
            ok_p, _ = patcher.preview_payload(p_lines)
            self.assertTrue(ok_p)
            ok_a, _ = patcher.apply_payload(p_lines)
            self.assertTrue(ok_a)
            self.assertIn("return 'new'", (root / "app.py").read_text(encoding="utf-8"))

            p_upsert = json.dumps({
                "actions": [{
                    "action": "py_upsert_method",
                    "file": "app.py",
                    "class_name": "Worker",
                    "code": "    def extra(self):\n        return 42"
                }]
            })
            ok_up_p, _ = patcher.preview_payload(p_upsert)
            self.assertTrue(ok_up_p)
            ok_up_a, _ = patcher.apply_payload(p_upsert)
            self.assertTrue(ok_up_a)
            updated = (root / "app.py").read_text(encoding="utf-8")
            self.assertIn("def extra(self):", updated)

            ok_m, merged = patcher.extract_slices(json.dumps({
                "need_slices": [
                    {"file": "app.py", "start_line": 1, "end_line": 3},
                    {"file": "app.py", "start_line": 2, "end_line": 6}
                ]
            }))
            self.assertTrue(ok_m)
            self.assertEqual(merged.count("=== app.py ["), 1)

            dirty_json = 'json\n1\n2\n{"need_ast":\u00a0\u200btrue}'
            self.assertEqual(json.loads(extract_clean_json(dirty_json)), {"need_ast": True})

            dlp = BunkerDLP(td)
            sample = 'with open(x) as s:\\n    pass  # real path: C:\\Users\\admin\\secret.txt'
            sanitized, _ = dlp.sanitize(sample)
            self.assertIn("as s:\\n", sanitized)
            self.assertIn("<DLP_PATH_", sanitized)

    def test_06_multi_upsert_stacking_and_dlp_vault_lru(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = (
                "class Service:\n"
                "    def ping(self):\n"
                "        return 'pong'\n"
            )
            (root / "svc.py").write_text(src, encoding="utf-8")
            patcher = BunkerPatcher(td)
            payload = json.dumps({
                "actions": [
                    {
                        "action": "py_upsert_method",
                        "file": "svc.py",
                        "class_name": "Service",
                        "code": "def alpha(self):\n    return 1"
                    },
                    {
                        "action": "py_upsert_method",
                        "file": "svc.py",
                        "class_name": "Service",
                        "code": "def beta(self):\n    return 2"
                    }
                ]
            })
            ok_p, _ = patcher.preview_payload(payload)
            self.assertTrue(ok_p)
            ok_a, _ = patcher.apply_payload(payload)
            self.assertTrue(ok_a)
            res = (root / "svc.py").read_text(encoding="utf-8")
            self.assertIn("def alpha(self):", res)
            self.assertIn("def beta(self):", res)

            dlp = BunkerDLP(td, max_vault_entries=100)
            sample = 'host: "https://example.com"\n' + "\n".join(f"ip_{i} = 10.0.{i // 250}.{i % 250 + 1}" for i in range(120))
            masked, cnt = dlp.sanitize(sample)
            self.assertIn("https://example.com", masked)
            self.assertEqual(cnt, 120)
            self.assertLessEqual(len(dlp._forward), 100)


if __name__ == "__main__":
    unittest.main()
