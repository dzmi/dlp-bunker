# Contributing

Thanks for your interest in DLP-Bunker!

## Requirements
- Python 3.10+ (standard library only, no pip).
- Windows for full DPAPI vault support (Linux/macOS fall back to a limited mode).

## Run locally
    python main.py

## Tests
    python -m pytest tests/ -q

## PR rules
1. One PR — one logical change.
2. New code — stdlib only, no external dependencies.
3. Add a test in tests/ for every behavior change.
4. Follow the style of existing modules (core/, ui_core/, plugins/).
5. Plugins are isolated: the core must not import plugins/*.
6. New UI strings must be added to locales/en.json and locales/ru.json and accessed via tr().
7. Do not commit secrets, .codegen_studio/, dumps/, dist/.

## Architecture
- core/ — business logic (DLP, patcher, plugin manager, DPAPI).
- ui_core/ — Tkinter UI.
- plugins/ — extensions via setup(app, bus).
- tests/ — unittest/pytest coverage.
