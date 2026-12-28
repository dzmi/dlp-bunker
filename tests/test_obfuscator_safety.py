# -*- coding: utf-8 -*-
import json
import tempfile
import unittest
from pathlib import Path

from obfuscate_release import obfuscate_project, obfuscate_source


class TestObfuscatorSafety(unittest.TestCase):
    def test_patterns_not_obfuscated(self):
        src = (
            "import re\n"
            "class BunkerDLP:\n"
            "    PATTERNS = [\n"
            "        (\"api_key\", re.compile(r\"sk-[A-Za-z0-9]{20,}\")),\n"
            "        (\"ip\", re.compile(r\"\\b\\d{1,3}(\\.\\d{1,3}){3}\\b\")),\n"
            "    ]\n"
        )
        mapping = {}
        obf, _ = obfuscate_source(src, mapping, 0)
        self.assertIn("sk-[A-Za-z0-9]{20,}", obf)
        self.assertIn(r"\b\d{1,3}", obf)
        self.assertEqual(mapping, {})

    def test_builtin_guides_not_obfuscated(self):
        src = (
            "BUILTIN_GUIDES = {\n"
            "    \"ext_doc_gen\": (\"Документация\", \"Что делает\", \"Как пользоваться\"),\n"
            "}\n"
        )
        mapping = {}
        obf, _ = obfuscate_source(src, mapping, 0)
        self.assertIn("Документация", obf)
        self.assertIn("ext_doc_gen", obf)
        self.assertEqual(mapping, {})

    def test_ast_names_preserved(self):
        src = (
            "def my_function(arg1, arg2):\n"
            "    return \"some string\"\n"
        )
        mapping = {}
        obf, _ = obfuscate_source(src, mapping, 0)
        self.assertIn("def my_function(arg1, arg2):", obf)
        self.assertIn("some string", mapping.values())
