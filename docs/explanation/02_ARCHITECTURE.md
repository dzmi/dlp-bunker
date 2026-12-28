# Architecture: DLP-Bunker (Microcore) + Extensions

🇷🇺 [Русская версия](02_ARCHITECTURE.ru.md)

## 1. Separation principle
The system follows the **Microkernel + Plugins** pattern:
1. **Microcore (`core/`, `ui_core/`)** — fully standalone, uses only the Python standard library (`stdlib`), portable by copying the folder, works without internet or GPU.
   - Local DLP perimeter (masking of secrets, paths, IPs, encrypted vault).
   - JSON patch application with syntax validation, AST gate and rollback.
   - Manual exchange via clipboard, files and a local Web/MCP bridge (Google Gemini, Claude, DeepSeek, etc.).
2. **Extensions (`plugins/<ext_name>/`)** — optional modules (`ext_api_router`, `ext_consilium`, `ext_local_rag`, `ext_vibe_scaffold`).
   - The core **never imports** code from `plugins/` directly.
   - Communication goes only through `PluginRegistry` and the `EventBus` event bus.
