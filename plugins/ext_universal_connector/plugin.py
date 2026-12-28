# -*- coding: utf-8 -*-
"""Опциональный плагин универсального подключения внешних IDE, браузеров, MCP и REST/Webhook (stdlib)."""
import json, tkinter as tk
from tkinter import scrolledtext, ttk
from core.i18n import tr

def setup(app, bus):
    if app is None or not hasattr(app, "nb"):
        return
    tab = ttk.Frame(app.nb, padding=8)
    app.nb.add(tab, text=tr("univ_conn.tab", "🔌 Коннекторы"))
    ttk.Label(tab, text=tr("univ_conn.policy_note", "🛡️ Политика СЗИ / Kaspersky: плагин MCP-моста (ext_mcp_bridge) отключён по умолчанию в manifest.json и заблокирован до ручного подтверждения пользователем."), foreground="#b45309", font=("Segoe UI", 8, "bold"), wraplength=760).pack(anchor="w", pady=(0, 6))
    box = scrolledtext.ScrolledText(tab, wrap=tk.WORD, font=("Consolas", 9), height=14)
    box.pack(fill=tk.BOTH, expand=True, pady=(0, 6))
    guide = (
        "=== 1. ЗАПУСК МОСТА В DLP-БУНКЕРЕ ===\n"
        "• Включите плагин 'ext_mcp_bridge' (вкладка '🧩 Плагины' или ПКМ на '🕸️ Графе связей').\n"
        "• Откройте вкладку '🔌 MCP / Web-мост', отметьте '🛡️ Разблокировать порт' и нажмите '▶ Запустить мост (8765)' — Bearer-токен скопируется в буфер.\n\n"
        "=== 2. ВЕБ-ЧАТЫ ЧЕРЕЗ TAMPERMONKEY (ЕСЛИ УЖЕ СТОИТ CODEGEN STUDIO BRIDGE) ===\n"
        "• Не ставьте второй конкурирующий скрипт — используйте единый Bridge с переключением порта:\n"
        "  - Порт 8765: старая Codegen Studio (/api/outbound, /api/preview_patch, заголовок X-MCP-Key).\n"
        "  - Порт 8766 (или 8765 по очереди): DLP-Бункер (ext_mcp_bridge).\n"
        "• Если оба приложения запущены одновременно, измените порт моста на 8766 в '🔌 MCP / Web-мост' и добавьте выбор порта в ваш Userscript.\n\n"
        "=== 3. КЛИЕНТЫ GOOGLE (GEMINI CLI И ANTIGRAVITY IDE) ===\n"
        "• Google Gemini CLI: добавьте блок mcpServers ниже в ~/.gemini/settings.json (или .gemini/settings.json в папке проекта) и выполните /mcp в CLI.\n"
        "• Google Antigravity IDE: в панели агента нажмите '…' -> 'MCP Servers' -> 'Manage MCP Servers' -> 'View raw config' (~/.gemini/config/mcp_config.json).\n\n"
        "=== 4. JSON-КОНФИГ ДЛЯ GEMINI CLI / ANTIGRAVITY / CURSOR / CLAUDE ===\n"
        '{\n'
        '  "mcpServers": {\n'
        '    "dlp-bunker": {\n'
        '      "url": "http://127.0.0.1:8765",\n'
        '      "httpUrl": "http://127.0.0.1:8765",\n'
        '      "headers": {"Authorization": "Bearer ВСТАВЬТЕ_ТОКЕН_ИЗ_БУФЕРА"}\n'
        '    }\n'
        '  }\n'
        '}'
    )
    box.insert("1.0", guide)
    bar = ttk.Frame(tab)
    bar.pack(fill=tk.X)
    status_lbl = ttk.Label(bar, text="Готов к подключению IDE и браузера", foreground="#1565c0")
    status_lbl.pack(side=tk.LEFT)
    def _copy_cfg():
        tok = getattr(app, "_mcp_token", "ВСТАВЬТЕ_ТОКЕН_ИЗ_БУФЕРА")
        cfg = json.dumps({"mcpServers": {"dlp-bunker": {"url": "http://127.0.0.1:8765", "httpUrl": "http://127.0.0.1:8765", "headers": {"Authorization": f"Bearer {tok}"}}}}, indent=2)
        app.root.clipboard_clear(); app.root.clipboard_append(cfg)
        status_lbl.config(text="✅ JSON-конфиг MCP скопирован в буфер", foreground="#15803d")
    def _copy_tm():
        from ui_core.bridge_script_gen import build_tampermonkey_script
        js, tok = build_tampermonkey_script(getattr(app, "project_path", "."), current_token=getattr(app, "_mcp_token", ""))
        app._mcp_token = tok
        app.root.clipboard_clear(); app.root.clipboard_append(js)
        status_lbl.config(text="📜 Userscript для Tampermonkey скопирован в буфер (DPAPI)", foreground="#15803d")
    ttk.Button(bar, text="📋 Копировать JSON-конфиг", command=_copy_cfg).pack(side=tk.RIGHT)
    ttk.Button(bar, text="📜 Копировать Userscript (Tampermonkey)", command=_copy_tm).pack(side=tk.RIGHT, padx=(0, 6))
