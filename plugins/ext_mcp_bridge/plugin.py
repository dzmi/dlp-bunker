# -*- coding: utf-8 -*-
"""Опциональное расширение локального HTTP / MCP-моста для браузера и внешних IDE (stdlib)."""
import hmac
import json
import secrets
import threading
import tkinter as tk
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from tkinter import messagebox, ttk
from core.i18n import tr

MAX_BODY_BYTES = 2 * 1024 * 1024


def _make_bridge_handler(app, bus, log_fn, state: dict):
    class _BridgeHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def _allowed_origin(self) -> str:
            org = (self.headers.get("Origin") or "").strip()
            if not org or org == "null":
                return ""
            low = org.lower()
            hosts = ("google.com", "google.ru", "google.by", "chatgpt.com", "claude.ai", "aiai.by", "deepseek.com", "qwen.ai", "grok.com", "mistral.ai", "127.0.0.1", "localhost")
            from urllib.parse import urlparse
            try:
                h = (urlparse(low).hostname or "").strip()
            except Exception:
                h = ""
            if any(h == d or h.endswith("." + d) for d in hosts):
                return org
            return ""

        def do_OPTIONS(self):
            self.send_response(204)
            ao = self._allowed_origin()
            if ao:
                self.send_header("Access-Control-Allow-Origin", ao)
                self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-MCP-Key")
            self.end_headers()

        def _send_json(self, code: int, payload: dict):
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            ao = self._allowed_origin()
            if ao:
                self.send_header("Access-Control-Allow-Origin", ao)
                self.send_header("Vary", "Origin")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _is_authorized(self) -> bool:
            expected = state.get("token") or ""
            if not expected:
                return False
            auth = self.headers.get("Authorization", "")
            x_key = self.headers.get("X-MCP-Key", "").strip()
            provided = auth[7:].strip() if auth.startswith("Bearer ") else x_key
            return bool(provided) and hmac.compare_digest(provided, expected)

        def do_GET(self):
            req_path = self.path.split("?", 1)[0]
            if req_path in ("/health", "/api/bunker/status"):
                p_seq = int(getattr(app, "_bunker_push_seq", 0))
                t_chat = getattr(app, "_target_chat_var", None).get() if getattr(app, "_target_chat_var", None) is not None else "Авто (все)"
                info = {"ok": True, "app": "dlp_bunker", "port": state["port"], "push_seq": p_seq, "target_chat": t_chat}
                if self._is_authorized():
                    if getattr(app, "_bunker_active_tab_id", None) == "":
                        state["active_tab_id"] = ""
                    info["session_id"] = state.get("session_id", "")
                    info["active_tab_id"] = state.get("active_tab_id") or getattr(app, "_bunker_active_tab_id", "") or ""
                self._send_json(200, info)
                return
            if not self._is_authorized():
                self._send_json(401, {"ok": False, "error": "unauthorized"})
                return
            if req_path == "/api/outbound":
                txt = getattr(app, "_bunker_outbound", "") or state.get("outbound", "")
                if txt:
                    state["outbound"] = txt
                if not txt:
                    def _read_clip_safe():
                        try:
                            c = app.root.clipboard_get()
                            tok_val = state.get("token") or getattr(app, "_mcp_token", "")
                            if c and (not tok_val or c.strip() != tok_val.strip()):
                                return c
                        except Exception:
                            pass
                        return ""
                    try:
                        if threading.current_thread() is threading.main_thread():
                            txt = _read_clip_safe()
                        else:
                            res_box = [""]
                            ev = threading.Event()
                            def _cb():
                                res_box[0] = _read_clip_safe()
                                ev.set()
                            app.root.after(0, _cb)
                            if ev.wait(0.35):
                                txt = res_box[0]
                    except Exception:
                        txt = ""
                if txt and getattr(app, "dlp", None) is not None:
                    try:
                        txt, _ = app.dlp.sanitize(txt)
                    except Exception:
                        pass
                t_chat = getattr(app, "_target_chat_var", None).get() if getattr(app, "_target_chat_var", None) is not None else "Авто (все)"
                act_tab = state.get("active_tab_id") or getattr(app, "_bunker_active_tab_id", "") or ""
                chat_limits = {
                    "Google AI (Поиск)": (3800, 3800, False),
                    "DeepSeek": (15000, 120000, True),
                    "Qwen": (15000, 15000, False),
                    "Google Gemini": (15000, 80000, True),
                    "ChatGPT": (6000, 60000, True),
                    "Claude": (6000, 35000, True),
                    "Grok": (6000, 25000, True),
                    "Mistral": (6000, 25000, True),
                    "AIAI.BY": (6000, 20000, True),
                }
                lim, default_chunk, allow_files = chat_limits.get(t_chat, (6000, 35000, True))
                if t_chat == "Авто (все)":
                    req_ref = str(self.headers.get("Referer") or self.headers.get("Origin") or "").lower()
                    if "aiai.by" in req_ref:
                        lim, default_chunk, allow_files = chat_limits["AIAI.BY"]
                    elif "deepseek" in req_ref:
                        lim, default_chunk, allow_files = chat_limits["DeepSeek"]
                    elif "qwen" in req_ref:
                        lim, default_chunk, allow_files = chat_limits["Qwen"]
                    elif "gemini.google" in req_ref:
                        lim, default_chunk, allow_files = chat_limits["Google Gemini"]
                    elif "google." in req_ref and "gemini." not in req_ref:
                        lim, default_chunk, allow_files = chat_limits["Google AI (Поиск)"]
                req_chunk = int(state.get("max_chunk_chars") or 0)
                chunk_sz = max(2500, req_chunk) if req_chunk > 0 else default_chunk
                delivery = str(state.get("delivery") or "auto").lower()
                files_list = []
                if txt:
                    sections = txt.split("\n\n=== ")
                    parts = [sections[0]] + ["=== " + s for s in sections[1:]] if len(sections) > 1 else [txt]
                    cur_buf = ""
                    for part in parts:
                        if len(part) > chunk_sz:
                            if cur_buf:
                                files_list.append(cur_buf)
                                cur_buf = ""
                            for i in range(0, len(part), chunk_sz):
                                files_list.append(part[i:i + chunk_sz])
                        elif len(cur_buf) + len(part) + 2 > chunk_sz and cur_buf:
                            files_list.append(cur_buf)
                            cur_buf = part
                        else:
                            cur_buf = (cur_buf + "\n\n" + part) if cur_buf else part
                    if cur_buf:
                        files_list.append(cur_buf)
                total_f = len(files_list)
                packed_files = [
                    {"name": ("bunker_context.txt" if total_f == 1 else f"bunker_ctx_{idx}_of_{total_f}.txt"), "text": p}
                    for idx, p in enumerate(files_list, 1)
                ]
                force_text = bool(getattr(app, "_bunker_outbound_as_text", False))
                if force_text:
                    app._bunker_outbound_as_text = False
                use_as_file = (not force_text) and allow_files and delivery != "text" and (delivery in ("single_file", "multi_file") or len(txt) > lim)
                self._send_json(200, {
                    "ok": True,
                    "text": txt,
                    "as_file": use_as_file,
                    "allow_files": allow_files,
                    "file_limit": lim,
                    "max_chunk_chars": chunk_sz,
                    "files": packed_files,
                    "target_chat": t_chat,
                    "active_tab_id": act_tab,
                    "filename": "bunker_context.txt",
                })
            else:
                self._send_json(404, {"ok": False, "error": "not_found"})

        def do_POST(self):
            client_ip = str(self.client_address[0] if self.client_address else "")
            if client_ip not in ("127.0.0.1", "::1", "localhost"):
                self._send_json(403, {"ok": False, "error": "loopback_only"})
                return
            if not self._is_authorized():
                self._send_json(401, {"ok": False, "error": "unauthorized"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0") or 0)
            except ValueError:
                self._send_json(400, {"ok": False, "error": "invalid_length"})
                return
            if length < 0 or length > MAX_BODY_BYTES:
                self._send_json(413, {"ok": False, "error": "payload_too_large"})
                return
            body = self.rfile.read(length).decode("utf-8", errors="replace")
            if self.path == "/api/preview_patch":
                page_url = ""
                try:
                    data = json.loads(body)
                    patch_txt = str(data.get("patch_text") or body)
                    tab_id = str(data.get("tab_id") or "").strip()
                    page_url = str(data.get("page_url") or "").lower()
                    if tab_id:
                        state["active_tab_id"] = tab_id
                        app._bunker_active_tab_id = tab_id
                except Exception:
                    patch_txt = body
                is_slices = False
                try:
                    from core.bunker_core import extract_clean_json
                    clean_p = extract_clean_json(patch_txt)
                    parsed = json.loads(clean_p)
                    if isinstance(parsed, dict) and "actions" not in parsed:
                        if parsed.get("need_ast") is False and not parsed.get("need_slices") and not parsed.get("need_context"):
                            self._send_json(200, {"ok": True, "mode": "ack_ignored", "message": "OK"})
                            return
                        if any(k in parsed for k in ("need_slices", "need_ast", "need_context")):
                            is_slices = True
                except Exception:
                    parsed = None
                auto_slices = bool(getattr(app, "_mcp_auto_slices_var", None).get()) if getattr(app, "_mcp_auto_slices_var", None) is not None else True
                if is_slices and auto_slices and isinstance(parsed, dict):
                    from core.bunker_core import get_ast_char_limit
                    state["max_chunk_chars"] = int(parsed.get("max_chunk_chars") or 0)
                    state["delivery"] = str(parsed.get("delivery") or "auto")
                    if parsed.get("need_ast") and not parsed.get("ast_max_chars"):
                        t_chat_now = getattr(app, "_target_chat_var", None).get() if getattr(app, "_target_chat_var", None) is not None else "Авто (все)"
                        if t_chat_now == "Авто (все)":
                            ref_low = (page_url or str(self.headers.get("Referer") or self.headers.get("Origin") or "")).lower()
                            if "aiai.by" in ref_low:
                                t_chat_now = "AIAI.BY"
                            elif "google." in ref_low and "gemini." not in ref_low:
                                t_chat_now = "Google AI (Поиск)"
                        parsed["ast_max_chars"] = get_ast_char_limit(t_chat_now)
                    ok_s, joined = app.patcher.extract_slices(json.dumps(parsed, ensure_ascii=False))
                    if ok_s:
                        reminder = "\n\n[НАПОМИНАНИЕ ПРОТОКОЛА: не перезапрашивай уже полученные в чате строки и AST — используй их из истории диалога (дозапрос только при промахе по строкам); выводи патч строго в fenced json-блоке с обёрткой {\"actions\": [...], \"next_step\": \"...\"}, без тройных кавычек внутри строк, экранируй \\n и \\\", для Google AI держи ответ < 3200 симв. (при большом объёме дели на этапы + 👉 далее).]"
                        safe_out, masked = app.dlp.sanitize(joined + reminder)
                        state["outbound"] = safe_out
                        app._bunker_outbound = safe_out
                        if tab_id:
                            state["active_tab_id"] = tab_id
                            app._bunker_active_tab_id = tab_id
                        app._bunker_push_seq = int(getattr(app, "_bunker_push_seq", 0)) + 1
                        def _sync_clip():
                            try:
                                app.root.clipboard_clear()
                                app.root.clipboard_append(safe_out)
                                if hasattr(app, "status_lbl"):
                                    app.status_lbl.config(text=tr("mcp_bridge.slices_to_browser", "✂️ Срезы переданы в браузер ({chars} симв., DLP скрыто: {masked})").format(chars=len(safe_out), masked=masked))
                                toast = tk.Toplevel(app.root)
                                toast.overrideredirect(True)
                                toast.attributes("-topmost", True)
                                _chat_name = (getattr(app, "_target_chat_var", None).get() if getattr(app, "_target_chat_var", None) is not None else tr("mcp_bridge.chat_default", "чат"))
                                _chat_name = tr("mcp_bridge.chat_default", "чат") if not _chat_name or _chat_name == "Авто (все)" else _chat_name
                                msg_t = tr("mcp_bridge.toast_slice", "✂️ Получен запрос на срез!\nСрез собран ({chars} симв., DLP скрыто: {masked}),\nскопирован в буфер обмена и передан в {chat}.").format(chars=len(safe_out), masked=masked, chat=_chat_name)
                                tk.Label(toast, text=msg_t, bg="#15803d", fg="#fff", font=("Segoe UI", 9, "bold"), padx=16, pady=11, justify=tk.LEFT).pack()
                                toast.update_idletasks()
                                app.root.update_idletasks()
                                w, h = toast.winfo_width(), toast.winfo_height()
                                x = app.root.winfo_rootx() + max(0, (app.root.winfo_width() - w) // 2)
                                y = app.root.winfo_rooty() + max(0, (app.root.winfo_height() - h) // 2)
                                toast.geometry(f"+{x}+{y}")
                                toast.after(3200, lambda: toast.destroy() if toast.winfo_exists() else None)
                            except Exception:
                                pass
                        try:
                            app.root.after(0, _sync_clip)
                        except Exception:
                            pass
                        log_fn(tr("mcp_bridge.log_auto_slices", "[POST /api/preview_patch] Автопередача срезов в чат ({chars} симв., DLP: {masked}).").format(chars=len(safe_out), masked=masked))
                        self._send_json(200, {"ok": True, "mode": "slices_auto_pasted", "text": safe_out, "masked": masked})
                        return
                    else:
                        log_fn(tr("mcp_bridge.log_slices_err", "[POST /api/preview_patch] Ошибка срезов: {err}").format(err=joined))
                        self._send_json(200, {"ok": False, "mode": "slices_err", "message": f"⚠️ {joined[:45]}"})
                        return
                def _open_ui():
                    try:
                        app.root.deiconify()
                        app.root.attributes("-topmost", True)
                        app.root.lift()
                        app.root.focus_force()
                        app.root.after(200, lambda: app.root.attributes("-topmost", False))
                        if hasattr(app, "_open_patch_studio"):
                            app._open_patch_studio(initial_text=patch_txt, auto_preview=False)
                        elif hasattr(app, "open_patch_studio"):
                            app.open_patch_studio(patch_txt)
                    except Exception:
                        pass
                try:
                    app.root.after(0, _open_ui)
                except Exception:
                    pass
                log_fn(tr("mcp_bridge.log_patch_confirm", "[POST /api/preview_patch] Получен JSON-патч ({chars} симв.) -> ожидает подтверждения в окне.").format(chars=len(patch_txt)))
                self._send_json(200, {"ok": True, "mode": "confirm_required", "message": "⚡ Патч открыт -> подтвердите в Бункере!"})
                return
            if self.path == "/apply":
                def _open_apply_ui():
                    try:
                        if hasattr(app, "_open_patch_studio"):
                            app._open_patch_studio(initial_text=body, auto_preview=True)
                        elif hasattr(app, "open_patch_studio"):
                            app.open_patch_studio(body)
                    except Exception:
                        pass
                try:
                    app.root.after(0, _open_apply_ui)
                except Exception:
                    pass
                log_fn(tr("mcp_bridge.log_apply_confirm", "[POST /apply] Патч ({chars} симв.) -> открыт на подтверждение пользователю.").format(chars=len(body)))
                self._send_json(200, {"ok": True, "mode": "confirm_required", "message": "Патч открыт на подтверждение в Бункере"})
            elif self.path == "/sanitize":
                safe, cnt = app.dlp.sanitize(body)
                log_fn(tr("mcp_bridge.log_sanitized", "[POST /sanitize] Замаскировано: {cnt}").format(cnt=cnt))
                self._send_json(200, {"ok": True, "text": safe, "masked": cnt})
            else:
                self._send_json(404, {"ok": False, "error": "unknown_endpoint"})

    return _BridgeHandler


def setup(app, bus):
    if app is None or not hasattr(app, "nb"):
        return
    tab = ttk.Frame(app.nb, padding=8)
    app.nb.add(tab, text=tr("mcp_bridge.tab", "🔌 MCP / Web-мост"))

    state = {"server": None, "port": 8766, "token": "", "outbound": ""}
    hdr = ttk.Frame(tab)
    hdr.pack(fill=tk.X, pady=(0, 6))
    ttk.Label(hdr, text=tr("mcp_bridge.header", "Локальный HTTP / MCP-мост (127.0.0.1:8766)"), font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT)
    status_lbl = ttk.Label(tab, text=tr("mcp_bridge.status_stopped", "Статус моста: остановлен"), foreground="#b45309")
    status_lbl.pack(anchor="w", pady=(0, 4))
    ttk.Label(tab, text=tr("mcp_bridge.chrome_hint", "Chrome / Chromium: установите расширение Tampermonkey, включите Режим разработчика в chrome://extensions/ и импортируйте скрипт (Настройки → Копировать Userscript)."), foreground="#475569", wraplength=780).pack(anchor="w", pady=(0, 6))
    log_txt = tk.Text(tab, height=14, font=("Consolas", 9), state=tk.DISABLED)
    log_txt.pack(fill=tk.BOTH, expand=True)
    def _append_log(msg: str):
        def _ui():
            try:
                log_txt.config(state=tk.NORMAL)
                log_txt.insert(tk.END, msg + "\n")
                log_txt.see(tk.END)
                log_txt.config(state=tk.DISABLED)
            except Exception:
                pass
        try:
            app.root.after(0, _ui)
        except Exception:
            pass

    handler_cls = _make_bridge_handler(app, bus, _append_log, state)

    def _toggle_server():
        if state["server"] is not None:
            srv = state["server"]
            state["server"] = None
            state["token"] = ""
            threading.Thread(target=srv.shutdown, daemon=True).start()
            app._mcp_token = ""
            btn_srv.config(text=tr("mcp_bridge.btn_start", "▶ Запустить мост (8766)"))
            status_lbl.config(text=tr("mcp_bridge.status_stopped", "Статус моста: остановлен"), foreground="#b45309")
            if hasattr(app, "_mcp_quick_btn"):
                app._mcp_quick_btn.config(text=tr("mcp_bridge.quick_btn_off", "🔴 Мост: выкл"), bg="#dc2626")
            _append_log(tr("mcp_bridge.log_stopped", "Мост остановлен, токен сессии отозван."))
            return
        import sys
        old_srvs = getattr(sys, "_bunker_mcp_servers", [])
        for old_s in list(old_srvs):
            try:
                old_s.server_close()
                threading.Thread(target=old_s.shutdown, daemon=True).start()
            except Exception:
                pass
        old_srvs.clear()
        class _ReusableHTTPServer(ThreadingHTTPServer):
            allow_reuse_address = True
        try:
            srv = _ReusableHTTPServer(("127.0.0.1", state["port"]), handler_cls)
        except Exception as exc:
            status_lbl.config(text=tr("mcp_bridge.err_start", "Ошибка запуска порта {port}: {err}").format(port=state['port'], err=exc), foreground="#b91c1c")
            return
        old_srvs.append(srv)
        sys._bunker_mcp_servers = old_srvs
        prev_close = app.root.protocol("WM_DELETE_WINDOW")
        def _on_win_close():
            if state.get("server") is not None:
                s_old = state["server"]
                state["server"] = None
                threading.Thread(target=lambda: (s_old.shutdown(), s_old.server_close()), daemon=True).start()
            if callable(prev_close):
                prev_close()
            else:
                app.root.destroy()
        app.root.protocol("WM_DELETE_WINDOW", _on_win_close)
        from ui_core.bridge_script_gen import get_or_create_mcp_token
        tok = get_or_create_mcp_token(str(getattr(app, "project_path", "")), current_token=state.get("token", ""))
        state["token"] = tok
        state["server"] = srv
        state["session_id"] = secrets.token_hex(6)
        state["outbound"] = ""
        app._bunker_outbound = ""
        app._mcp_token = tok
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        btn_srv.config(text=tr("mcp_bridge.btn_stop", "⏹ Остановить мост"))
        status_lbl.config(text=tr("mcp_bridge.status_active", "Статус моста: активен на http://127.0.0.1:8766 (DPAPI)"), foreground="#15803d")
        if hasattr(app, "_mcp_quick_btn"):
            app._mcp_quick_btn.config(text=tr("mcp_bridge.quick_btn_on", "🟢 Мост: 8766"), bg="#16a34a")
        _append_log(tr("mcp_bridge.log_started", "Локальный HTTP/MCP-мост запущен на 127.0.0.1:8766 (токен защищён Windows DPAPI)."))

    unlock_var = tk.BooleanVar(value=False)
    def _quick_toggle_from_toolbar():
        if state["server"] is not None:
            _toggle_server()
            return
        if not unlock_var.get():
            unlock_var.set(True)
            _on_unlock_toggle()
        if unlock_var.get() and state["server"] is None:
            _toggle_server()
    app._toggle_mcp_bridge = _quick_toggle_from_toolbar

    def _on_unlock_toggle():
        if unlock_var.get():
            ok = messagebox.askyesno(
                tr("mcp_bridge.ask_title", "Разрешить связь с браузером?"),
                tr("mcp_bridge.ask_body", "DLP-Бункер откроет локальный канал связи (127.0.0.1:8766) только внутри вашего компьютера, чтобы веб-чат в браузере мог забирать контекст и передавать патчи.\n\nВнешний доступ из сети закрыт. Разрешить запуск моста?"),
                parent=app.root,
            )
            if not ok:
                unlock_var.set(False)
                btn_srv.config(state=tk.DISABLED)
                return
            btn_srv.config(state=tk.NORMAL)
            _append_log(tr("mcp_bridge.log_unlocked", "🔓 Управление мостом разблокировано пользователем."))
        else:
            if state["server"] is not None:
                _toggle_server()
            btn_srv.config(state=tk.DISABLED)
            _append_log(tr("mcp_bridge.log_locked", "🔒 Управление мостом заблокировано (безопасный режим)."))

    def _copy_google_tm():
        if state["server"] is None:
            if not unlock_var.get():
                unlock_var.set(True)
                _on_unlock_toggle()
            if unlock_var.get():
                _toggle_server()
        from ui_core.bridge_script_gen import build_tampermonkey_script
        try:
            js, tok = build_tampermonkey_script(str(getattr(app, "project_path", ".")), current_token=state.get("token", ""), port=state["port"])
        except Exception as exc:
            messagebox.showwarning(tr("mcp_bridge.err_gen_title", "Ошибка генерации"), str(exc), parent=app.root)
            return
        state["token"] = tok
        app.root.clipboard_clear()
        app.root.clipboard_append(js)
        _append_log(tr("mcp_bridge.log_userscript", "📜 Userscript с вшитым ключом (DPAPI) скопирован в буфер!"))
        status_lbl.config(text=tr("mcp_bridge.status_userscript", "📜 Userscript с ключом скопирован (вставьте в Tampermonkey)!"), foreground="#15803d")

    btn_srv = ttk.Button(hdr, text=tr("mcp_bridge.btn_start", "▶ Запустить мост (8766)"), command=_toggle_server, state=tk.DISABLED)
    btn_srv.pack(side=tk.RIGHT)
    ttk.Button(hdr, text=tr("mcp_bridge.btn_script", "📜 Скрипт для Google (Tampermonkey)"), command=_copy_google_tm).pack(side=tk.RIGHT, padx=(0, 6))
    chk_unlock = ttk.Checkbutton(hdr, text=tr("mcp_bridge.chk_unlock", "🔓 Разрешить связь с браузером (порт 8766)"), variable=unlock_var, command=_on_unlock_toggle)
    chk_unlock.pack(side=tk.RIGHT, padx=(0, 8))
    chk_unlock._bunker_tip_func = lambda: tr("mcp_bridge.chk_unlock_tip", "Разрешает открыть локальный порт 8766 только на вашем ПК для обмена с веб-чатом в браузере (из интернета порт недоступен)")
    bus.on("patch_applied", lambda ok, rep, _r: _append_log(tr("mcp_bridge.event_core", "[Событие ядра] {status}: {rep}").format(status=('OK' if ok else 'ERR'), rep=rep.splitlines()[0])))
