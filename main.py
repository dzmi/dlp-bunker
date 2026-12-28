# -*- coding: utf-8 -*-
"""Точка входа автономного DLP-Бункера (Микроядро + Плагины)."""
import tkinter as tk
from ui_core.bunker_window import BunkerApp


def main():
    import sys, threading
    root = tk.Tk()
    BunkerApp(root)
    try:
        root.mainloop()
    finally:
        for s in list(getattr(sys, "_bunker_mcp_servers", [])):
            try:
                s.server_close()
                threading.Thread(target=s.shutdown, daemon=True).start()
            except Exception:
                pass
        sys._bunker_mcp_servers = []


if __name__ == "__main__":
    main()
