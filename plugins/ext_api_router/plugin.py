# -*- coding: utf-8 -*-
"""Шлюз к локальным (RTX 3090) и облачным/бесплатным LLM API с импортом моделей и авто-DLP."""
import json
import threading
import tkinter as tk
import urllib.request
from pathlib import Path
from tkinter import scrolledtext, ttk
from core.i18n import tr

PRESETS = {
    "🖥️ RTX 3090 (24GB) — LM Studio (Qwen2.5-Coder-32B)": ("http://localhost:1234/v1", "qwen2.5-coder-32b-instruct", "lm-studio", "RTX 3090 24GB: ставьте квантование Q4_K_M, контекст 16384–32768, Flash Attention ON."),
    "🖥️ RTX 3090 (24GB) — Ollama (Qwen2.5-Coder:32B)": ("http://localhost:11434/v1", "qwen2.5-coder:32b", "ollama", "RTX 3090 24GB: оптимально num_ctx=16384, Q4_K_M, вся модель целиком в VRAM."),
    "🆓 OpenRouter (Бесплатные модели :free)": ("https://openrouter.ai" + "/api/v1", "qwen/qwen-2.5-coder-32b-instruct:free", "", "Бесплатный тариф OpenRouter: нажмите 'Импорт моделей', выберите модели с ':free'."),
    "🆓 Groq Cloud (Бесплатный быстрый API)": ("https://groq.com" + "/openai/v1", "llama-3.3-70b-versatile", "", "Бесплатный ключ на https://groq.com — сверхбыстрый инференс."),
    "🆓 Google Gemini (OpenAI-совместимый API)": ("https://googleapis.com" + "/v1beta/openai", "gemini-2.5-flash", "", "Бесплатный ключ в Google AI Studio (https://google.com)."),
    "🌐 Свой / Корпоративный OpenAI-шлюз": ("http://localhost:8000/v1", "default", "", "Укажите адрес любого OpenAI-совместимого сервера."),
}


def _fetch_models_async(app, url_str: str, key_str: str, model_cb: ttk.Combobox, status_lbl: ttk.Label):
    if app is not None and not getattr(app, "_ai_unlocked", False):
        status_lbl.config(text=tr("api_router.api_locked", "🔒 Вызов API заблокирован: введите пароль для активации"), foreground="#b91c1c")
        return
    ep = url_str.strip().rstrip("/") + "/models"
    status_lbl.config(text=tr("api_router.importing", "⏳ Импорт моделей из {ep}...").format(ep=ep), foreground="#1565c0")
    def _worker():
        req = urllib.request.Request(ep, headers={"Authorization": f"Bearer {key_str.strip() or 'none'}"}, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            items = data.get("data") if isinstance(data, dict) else (data if isinstance(data, list) else [])
            ids = sorted([str(m.get("id") or m) for m in items if m], key=lambda x: (0 if ":free" in x else 1, x))
            def _ok():
                if ids:
                    model_cb["values"] = ids
                    model_cb.set(ids[0])
                status_lbl.config(text=tr("api_router.models_imported", "✅ Импортировано моделей: {n}").format(n=len(ids)), foreground="#15803d")
            app.root.after(0, _ok)
        except Exception as exc:
            err = str(exc)
            app.root.after(0, lambda: status_lbl.config(text=tr("api_router.import_error", "❌ Ошибка импорта: {err}").format(err=err), foreground="#b91c1c"))
    threading.Thread(target=_worker, daemon=True).start()


def _send_chat_async(app, url_str: str, model_str: str, key_str: str, io_box: scrolledtext.ScrolledText, status_lbl: ttk.Label):
    if app is not None and not getattr(app, "_ai_unlocked", False):
        status_lbl.config(text=tr("api_router.api_locked", "🔒 Вызов API заблокирован: введите пароль для активации"), foreground="#b91c1c")
        return
    raw = io_box.get("1.0", tk.END).strip()
    if not raw:
        return
    safe_prompt, masked = app.dlp.sanitize(raw)
    status_lbl.config(text=tr("api_router.requesting", "⏳ Запрос в API (DLP скрыто: {masked})...").format(masked=masked), foreground="#1565c0")
    def _worker():
        ep = url_str.strip().rstrip("/") + "/chat/completions"
        body = json.dumps({"model": model_str.strip(), "messages": [{"role": "user", "content": safe_prompt}], "temperature": 0.15}).encode("utf-8")
        req = urllib.request.Request(ep, data=body, headers={"Content-Type": "application/json", "Authorization": f"Bearer {key_str.strip() or 'none'}"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            reply = app.dlp.restore(data["choices"][0]["message"]["content"])
            def _done():
                io_box.delete("1.0", tk.END)
                io_box.insert("1.0", reply)
                status_lbl.config(text=tr("api_router.reply_ok", "✅ Ответ получен и демаскирован через DLP"), foreground="#15803d")
            app.root.after(0, _done)
        except Exception as exc:
            err = str(exc)
            app.root.after(0, lambda: status_lbl.config(text=tr("api_router.api_error", "❌ Ошибка API: {err}").format(err=err), foreground="#b91c1c"))
    threading.Thread(target=_worker, daemon=True).start()


def setup(app, bus):
    if app is None or not hasattr(app, "nb"):
        return
    tab = ttk.Frame(app.nb, padding=8)
    app.nb.add(tab, text=tr("api_router.tab", "⚡ LLM API"))
    cfg_file = Path(getattr(app, "project_path", Path.cwd())) / ".codegen_studio" / "api_router.json"
    from core.dpapi_store import read_protected_json, write_protected_json
    saved = read_protected_json(cfg_file, {})

    r1 = ttk.Frame(tab)
    r1.pack(fill=tk.X, pady=(0, 4))
    ttk.Label(r1, text=tr("api_router.preset_label", "Пресет ИИ:"), font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, padx=(0, 4))
    p_var = tk.StringVar(value=saved.get("preset", list(PRESETS.keys())[0]))
    p_cb = ttk.Combobox(r1, textvariable=p_var, values=list(PRESETS.keys()), state="readonly", width=44)
    p_cb.pack(side=tk.LEFT, padx=(0, 8))
    hint_lbl = ttk.Label(tab, text=PRESETS[p_var.get()][3], foreground="#0f766e", font=("Segoe UI", 8, "bold"))
    hint_lbl.pack(anchor="w", pady=(0, 4))

    r2 = ttk.Frame(tab)
    r2.pack(fill=tk.X, pady=(0, 6))
    ttk.Label(r2, text=tr("api_router.url_label", "URL:")).pack(side=tk.LEFT)
    url_var = tk.StringVar(value=saved.get("url", PRESETS[p_var.get()][0]))
    ttk.Entry(r2, textvariable=url_var, width=28).pack(side=tk.LEFT, padx=(4, 8))
    ttk.Label(r2, text=tr("api_router.model_label", "Модель:")).pack(side=tk.LEFT)
    model_var = tk.StringVar(value=saved.get("model", PRESETS[p_var.get()][1]))
    m_cb = ttk.Combobox(r2, textvariable=model_var, values=[model_var.get()], width=28)
    m_cb.pack(side=tk.LEFT, padx=(4, 4))
    btn_imp = ttk.Button(r2, text=tr("api_router.import_btn", "📥 Импорт моделей"), command=lambda: _fetch_models_async(app, url_var.get(), key_var.get(), m_cb, status_lbl), state=tk.DISABLED)
    btn_imp.pack(side=tk.LEFT, padx=(0, 8))
    ttk.Label(r2, text=tr("api_router.key_label", "Key:")).pack(side=tk.LEFT)
    key_var = tk.StringVar(value=saved.get("key", PRESETS[p_var.get()][2]))
    ttk.Entry(r2, textvariable=key_var, width=14, show="*").pack(side=tk.LEFT, padx=(4, 0))

    def _on_preset(_e=None):
        u, m, k, h = PRESETS.get(p_var.get(), ("", "", "", ""))
        url_var.set(u)
        model_var.set(m)
        key_var.set(k)
        hint_lbl.config(text=h)
    p_cb.bind("<<ComboboxSelected>>", _on_preset)

    io_box = scrolledtext.ScrolledText(tab, height=13, font=("Consolas", 10), wrap=tk.WORD)
    io_box.pack(fill=tk.BOTH, expand=True, pady=(0, 6))
    bar = ttk.Frame(tab)
    bar.pack(fill=tk.X)
    status_lbl = ttk.Label(bar, text=tr("api_router.disabled_status", "🔒 Вызов API отключён по умолчанию (разблокируйте паролем)"), foreground="#64748b")
    status_lbl.pack(side=tk.LEFT)
    def _run():
        cfg_file.parent.mkdir(parents=True, exist_ok=True)
        write_protected_json(cfg_file, {"preset": p_var.get(), "url": url_var.get(), "model": model_var.get(), "key": key_var.get()})
        _send_chat_async(app, url_var.get(), model_var.get(), key_var.get(), io_box, status_lbl)
    btn_send = tk.Button(bar, text=tr("api_router.send_btn", "⚡ Отправить с DLP"), command=_run, bg="#94a3b8", fg="#f1f5f9", font=("Segoe UI", 9, "bold"), padx=12, pady=3, state=tk.DISABLED)
    btn_send.pack(side=tk.RIGHT)
    if hasattr(app, "_toggle_ai_access_lock"):
        ttk.Button(bar, text=tr("api_router.password_btn", "🔑 Пароль ИИ/API"), command=app._toggle_ai_access_lock).pack(side=tk.RIGHT, padx=(0, 6))
    if hasattr(app, "register_ai_button"):
        app.register_ai_button(btn_imp)
        app.register_ai_button(btn_send, active_bg="#7c3aed")
