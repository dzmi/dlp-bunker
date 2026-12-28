# -*- coding: utf-8 -*-
import ast
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from core.bunker_core import BunkerDLP, BunkerPatcher, get_ast_char_limit, load_project_rules


class TestUxAndSwarm(unittest.TestCase):
    def test_01_ast_ranking_and_char_limits(self):
        self.assertEqual(get_ast_char_limit('Google AI (Поиск)'), 2400)
        self.assertGreaterEqual(get_ast_char_limit('DeepSeek'), 40000)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / 'alpha.py').write_text('def helper():\n    return 1\n', encoding='utf-8')
            (root / 'beta.py').write_text('import alpha\ndef run_beta():\n    return alpha.helper()\n', encoding='utf-8')
            (root / 'target_billing.py').write_text('def calc_invoice():\n    return 42\n', encoding='utf-8')
            patcher = BunkerPatcher(td)
            ranked = patcher.build_ast_map(task_hint='fix calc_invoice in target_billing', max_chars=95)
            self.assertIn('target_billing.py', ranked)
            self.assertIn('скрыто по лимиту', ranked)

    def test_02_project_rules_and_dlp(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.assertEqual(load_project_rules(root), '')
            (root / '.cursorrules').write_text('Rule C: use type hints', encoding='utf-8')
            self.assertIn('type hints', load_project_rules(root))
            self.assertEqual(len(load_project_rules(root, max_chars=6)), 6)
            (root / 'AGENTS.md').write_text('Rule 1: stdlib only', encoding='utf-8')
            self.assertIn('stdlib only', load_project_rules(root))
            (root / '.bunkerrules').write_text("Rule 0: token = 'sk-1234567890abcdef123456'", encoding='utf-8')
            rules = load_project_rules(root)
            self.assertIn('Rule 0', rules)
            dlp = BunkerDLP(td)
            safe, cnt = dlp.sanitize(rules)
            self.assertGreaterEqual(cnt, 1)
            self.assertNotIn('sk-1234567890abcdef123456', safe)

    def test_03_api_swarm_plugin_and_bridge_js(self):
        root = Path(__file__).resolve().parent.parent
        swarm_fp = root / 'plugins' / 'ext_api_swarm' / 'plugin.py'
        self.assertTrue(swarm_fp.is_file())
        spec = importlib.util.spec_from_file_location('ext_api_swarm_t', str(swarm_fp))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(len(mod.ROLES_SPEC), 4)
        fence = chr(96) * 3
        sample = fence + 'json\n' + json.dumps({'need_ast': True}) + '\n' + fence
        self.assertEqual(mod._is_context_request(sample), {'need_ast': True})
        self.assertIsNone(mod._is_context_request(json.dumps({'actions': []})))
        js_txt = (root / 'plugins' / 'ext_universal_connector' / 'bunker_bridge.user.js').read_text(encoding='utf-8')
        self.assertIn('pumpQueue', js_txt)
        self.assertIn('_bunkerAutoDrain', js_txt)
        for py_fp in sorted(root.rglob('*.py')):
            if any(x in {'.git', '__pycache__', '.codegen_studio', 'venv', '.venv'} for x in py_fp.parts):
                continue
            ast.parse(py_fp.read_text(encoding='utf-8'), filename=str(py_fp))
    def test_04_manual_chunking_and_protocol_guards(self):
        from ui_core.bunker_window import BunkerApp
        class _DummyVar:
            def __init__(self, val):
                self._val = val
            def get(self):
                return self._val
        dummy = BunkerApp.__new__(BunkerApp)
        dummy._target_chat_var = _DummyVar('Google AI (Поиск)')
        big_text = '=== file_a.py ===\n' + ('x = 1\n' * 600) + '\n\n=== file_b.py ===\n' + ('y = 2\n' * 600)
        parts = BunkerApp._split_manual_chunks(dummy, big_text)
        self.assertGreaterEqual(len(parts), 3)
        self.assertTrue(parts[0].startswith('[Часть 1/'))
        self.assertIn('Жду', parts[0])
        self.assertIn('выполняй задачу', parts[-1])
        root = Path(__file__).resolve().parent.parent
        bw_src = (root / 'ui_core' / 'bunker_window.py').read_text(encoding='utf-8')
        dlg_src = (root / 'ui_core' / 'debug_log_dialog.py').read_text(encoding='utf-8')
        self.assertIn('НЕ перезапрашивай уже полученные', bw_src)
        self.assertIn('actions', bw_src)
        self.assertIn('e.keycode == 86', dlg_src)
    def test_05_line_shift_ordering_and_fence_escape(self):
        from core.bunker_core import extract_clean_json
        fence = chr(96) * 3
        inner = json.dumps({'actions': [{'action': 'create_file', 'file': 'a.md', 'content': 'code: ' + fence + 'py\nx=1\n' + fence}]})
        raw = fence + 'json\n' + inner + '\n' + fence
        cleaned = extract_clean_json(raw)
        parsed = json.loads(cleaned)
        self.assertEqual(len(parsed['actions']), 1)
        with tempfile.TemporaryDirectory() as td:
            fp = Path(td) / 'sample.py'
            fp.write_text('a = 1\nb = 2\nc = 3\nd = 4\n', encoding='utf-8')
            patcher = BunkerPatcher(td)
            patch = json.dumps({'actions': [
                {'action': 'replace_block', 'file': 'sample.py', 'start_line': 1, 'end_line': 1, 'new_text': 'a = 10\na2 = 11'},
                {'action': 'replace_block', 'file': 'sample.py', 'start_line': 4, 'end_line': 4, 'new_text': 'd = 40'}
            ]})
            ok, _ = patcher.apply_payload(patch)
            self.assertTrue(ok)
            self.assertEqual(fp.read_text(encoding='utf-8'), 'a = 10\na2 = 11\nb = 2\nc = 3\nd = 40\n')


if __name__ == '__main__':
    unittest.main()
