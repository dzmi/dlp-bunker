# -*- coding: utf-8 -*-
"""Менеджер плагинов и шина событий (EventBus) для модульной архитектуры."""
import importlib.util
import json
import logging
from pathlib import Path
from typing import Any, Callable, Dict, List

_log = logging.getLogger("bunker.plugins")


class EventBus:
    def __init__(self):
        self._handlers: Dict[str, List[Callable[..., Any]]] = {}

    def on(self, event_name: str, handler: Callable[..., Any]) -> None:
        self._handlers.setdefault(event_name, []).append(handler)

    def emit(self, event_name: str, *args: Any, **kwargs: Any) -> List[Any]:
        if not hasattr(self, "_errors"):
            self._errors: List[Tuple[str, str, BaseException]] = []
        results = []
        for fn in self._handlers.get(event_name, []):
            try:
                results.append(fn(*args, **kwargs))
            except Exception as exc:
                _log.warning("EventBus handler %r failed for event %r: %s", getattr(fn, "__name__", fn), event_name, exc)
                self._errors.append((event_name, getattr(fn, "__name__", repr(fn)), exc))
        return results


class PluginRegistry:
    def __init__(self, plugins_dir: str = "plugins"):
        self.plugins_dir = Path(plugins_dir)
        self.bus = EventBus()
        self.loaded: Dict[str, Dict[str, Any]] = {}
        self.errors: Dict[str, str] = {}

    def discover_and_load(self, app_context: Any) -> Dict[str, Any]:
        if not self.plugins_dir.is_dir():
            return self.loaded
        for item in sorted(self.plugins_dir.iterdir()):
            if not item.is_dir():
                continue
            entry = item / "plugin.py"
            manifest_file = item / "manifest.json"
            if not entry.is_file():
                continue
            enabled = True
            if manifest_file.is_file():
                try:
                    meta = json.loads(manifest_file.read_text(encoding="utf-8"))
                    enabled = bool(meta.get("enabled", True))
                except Exception:
                    enabled = True
            if not enabled:
                continue
            tabs_before = set(app_context.nb.tabs()) if (app_context is not None and hasattr(app_context, "nb")) else set()
            spec = importlib.util.spec_from_file_location(f"bunker_plugin_{item.name}", str(entry))
            if spec and spec.loader:
                try:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                except Exception as exc:
                    self.errors[item.name] = f"import_failed: {exc}"
                    _log.exception("Plugin %r failed to import", item.name)
                    continue
                try:
                    if hasattr(mod, "setup") and callable(mod.setup):
                        mod.setup(app_context, self.bus)
                except Exception as exc:
                    self.errors[item.name] = f"setup_failed: {exc}"
                    _log.exception("Plugin %r failed during setup", item.name)
                    continue
                self.loaded[item.name] = mod
                if app_context is not None and hasattr(app_context, "nb"):
                    new_tabs = [t for t in app_context.nb.tabs() if t not in tabs_before]
                    if new_tabs:
                        try:
                            from core.plugin_guides import attach_plugin_banner
                            w = app_context.root.nametowidget(new_tabs[0])
                            attach_plugin_banner(app_context, w, item.name, item)
                        except Exception:
                            pass
        return self.loaded
