# Changelog

All notable changes to DLP-Bunker are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **i18n (EN / RU):** full localization of UI core and all plugins via `core/i18n.py` with `tr(key, default)`.
- Language switcher in **Settings -> Interface language** (stored in `.codegen_studio/bunker_settings.json`).
- Bilingual browser bridge: `const LANG` is embedded into `bunker_bridge.user.js` on generation, so browser buttons follow the app language.
- Two complete prompt sets (RU / EN): protocol prompt in `ui_core/bunker_window.py`, `STRICT_IO_RULES_RU/EN` and `TEMPLATES_RU/EN` in `ext_prompt_library`.
- `BUNKER_LANG=ru|en` environment variable overrides the saved setting.
- `locales/en.json` and `locales/ru.json` dictionaries.
- GitHub-ready files: `SECURITY.md`, `CONTRIBUTING.md`, `.github/workflows/tests.yml`, `.github/ISSUE_TEMPLATE/bug_report.md`, `.github/PULL_REQUEST_TEMPLATE.md`, `CHANGELOG.md`.
- `README.md` (EN) and `README.ru.md` (RU) with badges, "Ideal Use Case" section, and step-by-step Tampermonkey setup guide for Chrome/Chromium.
- `docs/explanation/02_ARCHITECTURE.md` (EN) and `02_ARCHITECTURE.ru.md` (RU).
- Chrome/Chromium Tampermonkey setup hint in the MCP Bridge tab (`ext_mcp_bridge`) and localization dictionaries (`locales/en.json`, `locales/ru.json`).

### Changed
- **Default interface language is now English** (`en`). Russian is available via settings or `BUNKER_LANG=ru`.
- `EventBus.emit` now logs handler exceptions via `logging` instead of silently swallowing them.
- JSON cleanup in `do_POST` now reuses `core.bunker_core.extract_clean_json` (removed inline duplicate).
- `BunkerPatcher._backup` now rotates old snapshots (keeps the latest 30 in `.codegen_studio/bunker_backups`).
- `plugins/ext_universal_connector/bunker_bridge.user.js` header fixed (`@namespace` and `@version` no longer glued).

### Fixed
- `BunkerPatcher`: unified `preview_payload` and `apply_payload` via `_stage_actions()`, fixed line-by-line stacking for multiple `py_upsert_method` edits in the same class, and fixed IPv4 word-boundary regex escape.
- `BunkerDLP`: added LRU vault capacity limit (`max_vault_entries=5000`), capped custom term regex expansion length, and reduced false positives on generic `host`/`server` keys.
- `ui_core/dlp_dialogs.py`: marked rolled-back `done_` snapshots in backup history and disabled rollback button when no active snapshots remain.

### Security
- `core/plugin_manager.py`: plugin failures are isolated; a malicious or broken plugin cannot crash the core.
- `.gitignore` extended with generated userscripts (`*.user.js.generated`, `bunker_bridge.generated.user.js`).

## [1.0.0] - 2026-11-03

### Added
- Initial public release: Microkernel + Plugins architecture.
- DLP masking engine `BunkerDLP` with Windows DPAPI vault.
- Atomic JSON patcher `BunkerPatcher` with `ast.parse` gate and rollback.
- Browser / MCP bridge (`ext_mcp_bridge`) and Userscript.
- 16 plugins: API router, API swarm, Consilium, code audit, dep graph, git-lite, local search, bundle builder, doc gen, vault sync, prompt library, scaffold, process runner, telemetry, LAN share, universal connector.
- 22 security and core tests.
