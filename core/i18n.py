# -*- coding: utf-8 -*-
"""Простая i18n-подсистема: JSON-словари в locales/, fallback на ключ."""
import json
import os
from pathlib import Path

_LANG = os.environ.get("BUNKER_LANG", "en")
_STRINGS = {}
_LOADED = False


def _locales_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "locales"


def _load_saved_lang(project_path: str = "") -> str:
    if project_path:
        p = Path(project_path) / ".codegen_studio" / "bunker_settings.json"
        if p.is_file():
            try:
                v = json.loads(p.read_text(encoding="utf-8")).get("lang", "")
                if v:
                    return str(v).strip().lower()
            except Exception:
                pass
    return ""


def load(lang: str = "", project_path: str = "") -> None:
    global _LANG, _STRINGS, _LOADED
    resolved = (lang or _load_saved_lang(project_path) or os.environ.get("BUNKER_LANG", "") or _LANG or "en").strip().lower()
    _LANG = resolved
    _STRINGS = {}
    p = _locales_dir() / f"{resolved}.json"
    if p.is_file():
        try:
            _STRINGS = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            _STRINGS = {}
    _LOADED = True


def tr(key: str, default: str = "") -> str:
    if not _LOADED:
        load()
    val = _STRINGS.get(key)
    if isinstance(val, str):
        return val
    return default if default else key


def language() -> str:
    if not _LOADED:
        load()
    return _LANG


def set_language(lang: str) -> None:
    load(lang)
