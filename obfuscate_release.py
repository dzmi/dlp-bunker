# -*- coding: utf-8 -*-
"""Obfuscate release build: replace string literals with __STR_NNNN__ placeholders."""

import ast
import io
import json
import re
import tokenize
from pathlib import Path

DEFAULT_SKIP_DIRS = {
    ".git", ".codegen_studio", "dist", "dist_obf", "backups",
    "__pycache__", ".venv", "venv", ".tox",
}
SKIP_FILES = {"obfuscate_release.py"}
PROTECTED_ASSIGNMENTS = {"PATTERNS", "BUILTIN_GUIDES"}
PLACEHOLDER_RE = re.compile(r"^__STR_\d+__$")


def _protected_lines(source: str) -> set:
    """Return 1-based line numbers whose string literals must NOT be obfuscated."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set()
    protected = set()

    def _mark(node):
        s = getattr(node, "lineno", None)
        e = getattr(node, "end_lineno", s)
        if s is not None:
            for ln in range(s, (e or s) + 1):
                protected.add(ln)

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id in PROTECTED_ASSIGNMENTS:
                    _mark(node)
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.target.id in PROTECTED_ASSIGNMENTS:
                _mark(node)
    return protected


def _line_offsets(source: str) -> list:
    offsets = [0]
    for line in source.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    return offsets


def obfuscate_source(source: str, mapping: dict, seq_start: int = 0):
    """Replace STRING tokens with placeholders; skip protected and f-strings."""
    protected = _protected_lines(source)
    offsets = _line_offsets(source)
    replacements = []
    seq = seq_start
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except tokenize.TokenError:
        return source, seq
    for tok in tokens:
        if tok.type != tokenize.STRING:
            continue
        start_ln, start_col = tok.start
        end_ln, end_col = tok.end
        if start_ln in protected:
            continue
        start = offsets[start_ln - 1] + start_col
        end = offsets[end_ln - 1] + end_col
        original = source[start:end]
        m = re.match(r"^([a-zA-Z]*)(\x27\x27\x27|\x22\x22\x22|\x27|\x22)", original)
        if not m:
            continue
        prefix, quote = m.group(1), m.group(2)
        if "f" in prefix.lower():
            continue
        try:
            value = ast.literal_eval(original)
        except Exception:
            continue
        if not isinstance(value, str):
            continue
        if PLACEHOLDER_RE.match(value):
            continue
        seq += 1
        placeholder = f"__STR_{seq:04d}__"
        new_token = f"{prefix}{quote}{placeholder}{quote}"
        mapping[placeholder] = value
        replacements.append((start, end, new_token))
    for start, end, new in sorted(replacements, reverse=True):
        source = source[:start] + new + source[end:]
    return source, seq


def obfuscate_project(root, out_dir, mapping_path):
    """Obfuscate all .py files from root into out_dir; write mapping JSON."""
    root = Path(root)
    out_dir = Path(out_dir)
    mapping = {}
    seq = 0
    for item in root.rglob("*"):
        if not item.is_file():
            continue
        if any(part in DEFAULT_SKIP_DIRS for part in item.parts):
            continue
        if item.name in SKIP_FILES:
            continue
        rel = item.relative_to(root)
        dst = out_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if item.suffix == ".py":
            src = item.read_text(encoding="utf-8", errors="replace")
            obf, seq = obfuscate_source(src, mapping, seq)
            dst.write_text(obf, encoding="utf-8")
        else:
            dst.write_bytes(item.read_bytes())
    mapping_path = Path(mapping_path)
    mapping_path.parent.mkdir(parents=True, exist_ok=True)
    mapping_path.write_text(
        json.dumps(mapping, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return mapping, seq
