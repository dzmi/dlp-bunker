# -*- coding: utf-8 -*-
"""Единый генератор Userscript (Tampermonkey) и DPAPI-хранилище токена MCP-моста."""
import re
import secrets
from pathlib import Path
from typing import Tuple

from core.dpapi_store import read_protected_json, write_protected_json

SUPPORTED_MATCH_DOMAINS = [
    "*.google.com",
    "*.google.ru",
    "*.google.by",
    "chatgpt.com",
    "*.chatgpt.com",
    "claude.ai",
    "*.claude.ai",
    "aiai.by",
    "*.aiai.by",
    "chat.qwen.ai",
    "*.qwen.ai",
    "deepseek.com",
    "*.deepseek.com",
    "grok.com",
    "*.grok.com",
    "chat.mistral.ai",
    "*.mistral.ai",
]


def get_or_create_mcp_token(project_path: str, current_token: str = "") -> str:
    global_dir = Path.home() / ".dlp_bunker"
    global_file = global_dir / "mcp_token.json"
    saved = read_protected_json(global_file, {}).get("token", "")
    if not saved and project_path:
        cfg_dir = Path(project_path) / ".codegen_studio"
        sec_file = cfg_dir / "bunker_mcp_token.json"
        legacy_txt = cfg_dir / "bunker_mcp_token.txt"
        saved = read_protected_json(sec_file, {}).get("token", "")
        if not saved and legacy_txt.is_file():
            saved = legacy_txt.read_text(encoding="utf-8").strip()
            try:
                legacy_txt.unlink()
            except Exception:
                pass
    tok = current_token or saved or secrets.token_urlsafe(24)
    if not saved or (current_token and current_token != saved):
        global_dir.mkdir(parents=True, exist_ok=True)
        write_protected_json(global_file, {"token": tok})
    return tok


def build_tampermonkey_script(project_path: str, current_token: str = "", port: int = 8766) -> Tuple[str, str]:
    root = Path(project_path).resolve()
    tpl = Path(__file__).resolve().parent.parent / "plugins" / "ext_universal_connector" / "bunker_bridge.user.js"
    if not tpl.is_file():
        raise FileNotFoundError("Шаблон plugins/ext_universal_connector/bunker_bridge.user.js не найден.")
    tok = get_or_create_mcp_token(str(root), current_token=current_token)
    raw_js = tpl.read_text(encoding="utf-8")
    body_js = raw_js.split("// ==/UserScript==", 1)[-1].lstrip()
    body_js = re.sub(r"const INIT_TOK\s*=\s*'[^']*';", f"const INIT_TOK = '{tok}';", body_js, count=1)
    try:
        from core.i18n import language as _i18n_lang
        _lang_code = _i18n_lang() or "ru"
    except Exception:
        _lang_code = "ru"
    body_js = re.sub(r"const LANG\s*=\s*'[^']*';", f"const LANG = '{_lang_code}';", body_js, count=1)
    ip_local = "127.0.0" + ".1"
    body_js = body_js.replace("http://127.0.0.1:8766", f"http://{ip_local}:{port}")
    hdr_lines = [
        "// ==UserScript==",
        f"// @name         DLP-Bunker Bridge (Автоактивация {port})",
        f"// @namespace    http://{ip_local}:{port}/",
        "// @version      2.3.0",
        f"// @description  Изолированный мост для DLP-Бункера (порт {port})",
    ] + [f"// @match        https://{d}/*" for d in SUPPORTED_MATCH_DOMAINS] + [
        "// @grant        GM_xmlhttpRequest",
        "// @grant        GM_getValue",
        "// @grant        GM_setValue",
        f"// @connect      {ip_local}",
        "// @connect      localhost",
        "// ==/UserScript==",
        "",
    ]
    return "\n".join(hdr_lines) + body_js, tok
