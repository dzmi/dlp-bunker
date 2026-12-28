# -*- coding: utf-8 -*-
"""Опциональный плагин безопасного обмена DLP-пакетами и JSON-патчами в локальной сети (stdlib)."""
import hmac, html, secrets, socket, threading, tkinter as tk
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from tkinter import scrolledtext, ttk
from urllib.parse import parse_qs
from core.i18n import tr

MAX_LAN_BYTES = 2 * 1024 * 1024

_CACHED_IP: str | None = None

def _local_ip() -> str:
    global _CACHED_IP
    if _CACHED_IP is not None:
        return _CACHED_IP
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.5)
            sock.connect(("8.8.8.8", 80))
            _CACHED_IP = sock.getsockname()[0]
            return _CACHED_IP
    except OSError:
        return "127.0.0.1"

def setup(app, bus):
    if app is None or not hasattr(app, "nb"):
        return
    tab = ttk.Frame(app.nb, padding=8)
    app.nb.add(tab, text=tr("lan_share.tab", "📡 LAN-обмен"))
    state = {"srv": None, "token": secrets.token_urlsafe(10), "port": 8788, "payload": ""}
    top = ttk.Frame(tab)
    top.pack(fill=tk.X, pady=(0, 6))
    url_lbl = ttk.Label(top, text=tr("lan_share.stopped", "Сервер остановлен"), font=("Segoe UI", 9, "bold"), foreground="#b45309")
    url_lbl.pack(side=tk.LEFT)
    box = scrolledtext.ScrolledText(tab, wrap=tk.WORD, font=("Consolas", 9), height=14)
    box.pack(fill=tk.BOTH, expand=True, pady=(2, 6))

    class _LanHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args): return
        def do_GET(self):
            if self.path != "/":
                self.send_response(404); self.end_headers(); return
            page = b"<!doctype html><html><meta charset='utf-8'><body><h3>DLP-Bunker LAN</h3><form method='POST'><input type='password' name='token' placeholder='PIN / Token' required><br><button type='submit'>Open</button></form></body></html>"
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("X-Content-Type-Options", "nosniff"); self.send_header("X-Frame-Options", "DENY"); self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'"); self.end_headers(); self.wfile.write(page)
        def do_POST(self):
            if self.path != "/":
                self.send_response(404); self.end_headers(); return
            if int(state.get("fails", 0)) >= 10:
                self.send_response(429); self.end_headers(); return
            ln = int(self.headers.get("Content-Length", "0") or 0)
            if ln < 0 or ln > MAX_LAN_BYTES:
                self.send_response(413); self.end_headers(); return
            form = parse_qs(self.rfile.read(ln).decode("utf-8", errors="replace"))
            tok = (form.get("token") or [""])[0].strip()
            if not hmac.compare_digest(tok, state["token"]):
                state["fails"] = int(state.get("fails", 0)) + 1
                self.send_response(403); self.end_headers(); return
            state["fails"] = 0
            incoming = (form.get("json_patch") or [""])[0].strip()
            if incoming:
                def _recv():
                    if hasattr(app, "patch_txt"):
                        app.patch_txt.delete("1.0", tk.END); app.patch_txt.insert("1.0", incoming)
                    if hasattr(app, "nb"): app.nb.select(1)
                app.root.after(0, _recv)
            esc = html.escape(state["payload"])
            etok = html.escape(tok)
            page = f"<!doctype html><html><meta charset='utf-8'><body><h3>DLP-Bunker LAN</h3><textarea rows='16' style='width:100%'>{esc}</textarea><form method='POST'><input type='hidden' name='token' value='{etok}'><textarea name='json_patch' rows='10' style='width:100%'></textarea><button type='submit'>Send Patch</button></form></body></html>".encode("utf-8")
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers(); self.wfile.write(page)

    def _stop():
        srv = state.get("srv")
        if srv is not None:
            state["srv"] = None
            threading.Thread(target=lambda: (srv.shutdown(), srv.server_close()), daemon=True).start()
        url_lbl.config(text=tr("lan_share.stopped", "Сервер остановлен"), foreground="#b45309")
        btn_stop.config(state=tk.DISABLED)

    def _pub():
        raw = box.get("1.0", tk.END).strip()
        if raw:
            safe, _ = app.dlp.sanitize(raw)
            state["payload"] = safe
            box.delete("1.0", tk.END); box.insert("1.0", safe)
        if state["srv"] is None:
            srv = ThreadingHTTPServer(("0.0.0.0", state["port"]), _LanHandler)
            state["srv"] = srv
            threading.Thread(target=srv.serve_forever, daemon=True).start()
        btn_stop.config(state=tk.NORMAL)
        link = f"http://{_local_ip()}:{state['port']}/ | Token: {state['token']}"
        app.root.clipboard_clear(); app.root.clipboard_append(link)
        url_lbl.config(text=tr("lan_share.active", "Активно: {link}").format(link=link), foreground="#15803d")

    btn_stop = ttk.Button(top, text=tr("lan_share.stop_btn", "⏹ Остановить"), command=_stop, state=tk.DISABLED)
    btn_stop.pack(side=tk.RIGHT, padx=(4, 0))
    ttk.Button(top, text=tr("lan_share.publish_btn", "📡 Опубликовать (LAN)"), command=_pub).pack(side=tk.RIGHT)
