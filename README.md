# 🛡️ DLP-Bunker (Microcore + Extensions)

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-28_passing-brightgreen.svg)](https://github.com)
[![Localization](https://img.shields.io/badge/i18n-EN_%7C_RU-blue.svg)](README.ru.md)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey.svg)](#)

**DLP-Bunker** is a lightweight standalone studio for secure AI-assisted development of **small and simple Python projects, scripts and utilities** in corporate and closed environments (Python 3.10+ stdlib only, Zero Dependencies, MIT License). It lets you work with cloud and local language models (via regular browser web chats or OpenAI-compatible APIs) **without risking leaks of trade secrets, infrastructure or credentials**.

🇷🇺 [Русская версия](README.ru.md)

![DLP-Bunker Interface](docs/screenshot.png?v=2)

---

## 1. The Problem and How It Works

When using cloud LLMs, developers are forced to send source code fragments, logs, configs, internal IP addresses, DB/PLC connection strings and internal project names outside the perimeter. In a corporate environment this creates a data leak threat and is blocked by information security policies.

**DLP-Bunker** works as a local cryptographic gateway and atomic patcher:
1. **On-the-fly masking (`BunkerDLP`):** automatically replaces secrets, tokens, paths, IP addresses and user stop-words (with Russian morphology and transliteration support) with neutral markers (`<DLP_KEY_1>`, `<DLP_IP_2>`, `<DLP_TERM_3>`).
2. **Targeted context without overload:** sends the model only a compact AST symbol map and the requested code slices.
3. **Reversible restore and AST control (`BunkerPatcher`):** accepts a structured JSON patch from the AI, validates syntax via `ast.parse`, shows a Unified Diff and, when writing to disk, safely substitutes the real values from the local vault.

### How Data Flows (Zero-Leak Architecture)

    [LOCAL MACHINE — Trusted Perimeter]
      Your NDA Code ──▶ BunkerDLP ──▶ <DLP_KEY_1>, <DLP_IP_2>
           ▲                                   │
           │ (DPAPI Vault Restore)             ▼
      Unified Diff ◀── ast.parse ◀── Loopback Bridge (127.0.0.1:8766)
                                               │ Only masked slices
                                               ▼
    [BROWSER WEB CHAT — ChatGPT / Claude / DeepSeek / Qwen / Gemini]
      • AI sees only <DLP_...> placeholders and pure code logic
      • Returns an atomic JSON patch with placeholders intact

### Live Example: Before & After DLP Masking

Open `examples/demo_nda_service.py` in DLP-Bunker to see real-time highlighting and masking:

| Local Code on Your Disk (Never Leaves Raw) | What the Web LLM Actually Sees |
| :--- | :--- |
| `DB_DSN = "postgresql://svc_user:Pass@10.24.18.55:5432/prod"` | `DB_DSN = "<DLP_CONN_1>"` |
| `INTERNAL_API = "http://192.168.140"` | `INTERNAL_API = "http://<DLP_IPV4_2>:8080/api/v2/invoices"` |
| `API_TOKEN = "sk-example-placeholder-token-0000"` | `API_TOKEN = "<DLP_KEY_3>"` |
| `EXPORT_DIR = r"C:\Corporate\AcmeCorp\Finance_Dumps"` | `EXPORT_DIR = r"<DLP_PATH_4>"` |

---
## 2. Key Benefits

* **Zero external dependencies (`Python stdlib` only):** the core is written exclusively on the Python standard library (`tkinter`, `ast`, `http.server`, `ctypes`, `difflib`). No `pip`, `npm` or PyPI access required — eliminates supply-chain attacks and ships as a single `.zip` archive.
* **Cryptographic protection of the local vault (`Windows DPAPI`):** the substitution dictionary (`dlp_vault.json`), master password and bridge token are encrypted by the OS — no secrets stored in plaintext.
* **Works with any web chat without API keys (`ext_mcp_bridge`):** a local loopback bridge (`127.0.0.1:8766`) connects browser chats (Google AI Mode, DeepSeek, Qwen, ChatGPT, Claude, AIAI.BY) directly to the project with batched context chunking. **Requires configuring the [Tampermonkey](https://tampermonkey.net) browser extension** in Chrome/Chromium (install Tampermonkey, enable Developer Mode for userscripts if required by Chrome, and install the generated `bunker_bridge.user.js` via **Settings → Copy Userscript / Save .user.js**).
* **Visual leak control in the editor:** the built-in editor highlights critical data and infrastructure parameters in real time right in the code.
* **Microcore + Plugins (`EventBus`):** the multi-agent Consilium with a shared Blackboard, dependency graph, static AST audit, Git-Lite without `git.exe` and release obfuscator are isolated as plugins. If the `plugins/` folder is removed, the core keeps working normally.

---

## 3. Differences from Alternatives (Cursor, Windsurf, Continue, Cline)

| Criterion | AI-IDEs and plugins (Cursor, Windsurf, Continue, Cline) | **DLP-Bunker** |
| :--- | :--- | :--- |
| **Data protection (DLP)** | Send raw code to provider servers; at best exclude whole files via `.cursorignore`. | **Reversible masking inside the file:** the AI sees the code logic while keys, IPs, paths and names are replaced with `<DLP_...>` and restored locally on write. |
| **No API keys needed** | Require a paid API key or subscription; cannot work with a regular browser chat. | **Direct bridge to web chats:** works via Userscript with any free or corporate LLM web UI. |
| **Autonomy and niche** | Heavy Electron IDEs for large monorepos with hundreds of dependencies. | **Lightweight tool for simple projects (`stdlib` Python, ~300 KB):** ideal for utilities, service scripts, automation and closed environments without installing packages. |
| **Context economy** | Index the whole repository and send large volumes of irrelevant code. | **AST map + targeted slices:** the AI requests only the required line ranges or methods. |
| **Change control** | Can overwrite a whole file or break syntax with a fuzzy diff patch. | **Atomic JSON operations with `ast.parse`:** syntactically invalid code is never written to disk, and a snapshot is taken before edits for rollback. |

---

## 3.2. Ideal Use Case: Closed Code + Free Web Models + Manual Control

DLP-Bunker is built for a very specific scenario: the developer works with **closed-source code**, cannot purchase **API keys or subscriptions**, cannot install external packages, and has access to LLMs only through **free browser web chats**. Here is what DLP-Bunker delivers in this exact setup.

### Cost & infrastructure
- **Free web chats act as your "API".** ChatGPT free, Claude free, Gemini, DeepSeek, Qwen, Grok, Mistral, AIAI.BY — all through one local bridge. No paid key, no subscription, no vendor contract.
- **Zero install footprint.** Only stdlib Python 3.10+, no `pip install`, no `npm install`, no PyPI access. Ships as a folder or a single `.zip`.
- **No admin rights, no GPU, no Docker, no WSL.** Works on locked-down dev boxes and machines without internet for package install.
- **No vendor lock-in.** Free tier changed? Just open another chat. Provider blocked in your region? Switch to another. Nothing is reinstalled, no API keys are stored.
- **No billing, no account binding, no metadata leakage.** The model does not know who you are or which company you work for.

### Manual control over every outgoing byte
- **You see what leaves before it is sent.** Masked slices land in a preview/clipboard window — verify, edit, erase.
- **Nothing is sent without an explicit action.** No background indexing, no "smart" auto-send, no hidden requests.
- **Reply arrives in a local window**, not directly into files. Disk write only after Unified Diff and confirmation.
- **Can stop at any moment** — just don't press Send.

### Closed-code protection
- **Only targeted slices leave**, never the repository. Full code, structure, internal service names and hosts stay local.
- **AST map shows symbol names, not bodies.** Names themselves can be masked as custom terms.
- **DLP strips from outbound:** secrets, tokens, PEM keys, JWT, DB/PLC connection strings, Windows/UNC paths, URLs with credentials, IP addresses, internal project names, user stop-words (with Russian morphology and transliteration).
- **Reversible restore:** the model sees `<DLP_KEY_1>`, and the real secret is substituted back from the local vault on write. The AI never saw the original.
- **Vault is encrypted via Windows DPAPI** — even if `dlp_vault.json` is stolen, it is useless without the user's machine.

### Auditability & transparency
- **Everything is visible in the log and in the window:** what was requested, what was masked, how many matches were found.
- **Built-in editor highlights leaks in real time** — red/yellow right in the code, before anything leaves.
- **Every patch is an atomic JSON with `ast.parse` validation.** Syntactically broken code never hits the disk. A snapshot is taken before edits for rollback.
- **No telemetry, no background "phone-home" traffic.** The bridge listens only on loopback (`127.0.0.1:8766`) and is unreachable from the network.

### Context economy for free-tier limits
- **Requests only needed slices** (AST map + `need_slices`), not the whole repo.
- **Auto-chunks large replies into files** (`bunker_context.txt` / `bunker_ctx_1_of_N.txt`) per chat limit (Google AI 3800, DeepSeek 15000, Gemini 80000, etc.).
- **Does not waste tokens on walls of text** — the model receives exactly what is needed for the next step.

### Who benefits most

| Pain | How DLP-Bunker solves it |
|------|--------------------------|
| "Cannot buy an API key" | Free web chats via local bridge |
| "Cannot install packages" | stdlib only, single `.zip` |
| "Cannot share source code" | DLP masking + targeted slices + DPAPI vault |
| "I want to control what leaves" | Manual input, preview window, Diff confirmation |
| "Need to know what happened" | Logs, leak highlighting, rollback snapshots |
| "Provider changed terms" | Multi-chat support, no vendor binding |
| "Free-tier message limits" | AST map + chunking to fit chat limits |

This is not an "AI-IDE for everyone" — it is a **tool for the person working under hard constraints who wants to use LLMs without breaking the perimeter**. On this exact combination (closed code + free models + manual control), DLP-Bunker beats Cursor / Windsurf / Continue / Cline, which simply cannot be applied in such an environment.

---

## 3.1. Localization (EN / RU)

The DLP-Bunker UI supports English and Russian. English is active by default; switch it in **Settings → Interface language**. The language is stored in `.codegen_studio/bunker_settings.json` and loaded on start.

- UI strings live in `locales/en.json` and `locales/ru.json`, accessed via `core/i18n.py: tr(key, default)`.
- The browser bridge (`bunker_bridge.user.js`) is bilingual too: the language is embedded into the script as `const LANG` on generation (Settings → 'Copy Userscript' / 'Save .user.js').
- After changing the language, restart the app and regenerate the userscript.
- The environment variable `BUNKER_LANG=ru|en` overrides the setting (handy for CI/scripts).

---


## 4. Project Architecture

* **Standalone microcore (`main.py`, `core/`, `ui_core/`):**
  * `core/bunker_core.py` — masking engine `BunkerDLP` and atomic patcher `BunkerPatcher`.
  * `core/dpapi_store.py` — local storage encryption via Windows DPAPI.
  * `core/plugin_manager.py` — plugin registry `PluginRegistry` and event bus `EventBus`.
  * `ui_core/` — main window (`bunker_window.py`), JSON patch studio (`patch_studio.py`), editor enhancer (`editor_enhancer.py`), system dialogs (`dlp_dialogs.py`), bridge generator (`bridge_script_gen.py`), project manager (`project_manager_ui.py`), export (`export_dialog.py`) and tooltips (`tooltips.py`).
* **Plugins (`plugins/`):** `ext_mcp_bridge`, `ext_universal_connector`, `ext_api_router`, `ext_consilium`, `ext_code_audit`, `ext_dep_graph`, `ext_git_lite`, `ext_local_search`, `ext_bundle_builder`, `ext_doc_gen`, `ext_vault_sync`, `ext_prompt_library`, `ext_scaffold`, `ext_process_runner`, `ext_telemetry`, `ext_lan_share`.

---

## 5. Quick Start

- **Run the studio (Python 3.10+ with tkinter only):** `python main.py`
- **Configure Browser Bridge (Chrome / Chromium):**
  1. Install the [Tampermonkey](https://tampermonkey.net) extension in Chrome.
  2. Open `chrome://extensions/` and enable **Developer Mode** (required by Chrome Manifest V3 to execute userscripts) and allow access to local/file URLs if needed.
  3. In DLP-Bunker, go to **Settings → Copy Userscript** (or **Save .user.js**), create a new script in Tampermonkey Dashboard, paste the code, and save (`Ctrl+S`).
  4. Open any supported web chat (ChatGPT, Claude, DeepSeek, Qwen, Gemini, Google AI Mode, AIAI.BY) — the bridge panel will connect automatically to `127.0.0.1:8766`.
- **Run the full test suite (28 security and core tests):** `python -m unittest discover -s tests -v`
- **Build a clean portable `.zip` of the microcore (no plugins):** `python build_bunker_zip.py`
- **Obfuscate the release build:** `python obfuscate_release.py`
## 6. Trust, Security & Roadmap

### Why You Can Trust It
- **Auditable in 15 minutes:** the entire microcore (`core/` + `ui_core/`) is ~300 KB of readable Python `stdlib` with zero third-party packages.
- **Loopback-only bridge:** the local server binds strictly to `127.0.0.1:8766` and requires a DPAPI-protected session token.
- **Zero telemetry:** no analytics, no background updates, no external network calls from the core.

### Roadmap
- [ ] Linux / macOS keyring backend alongside Windows DPAPI
- [ ] Visual GIF walkthroughs in `docs/`
- [ ] Community plugin templates for custom linters and test runners

> Found DLP-Bunker useful for NDA projects? Give it a **⭐ Star** on GitHub and share your ideas in **Issues**!

## 7. License

Released under the [MIT](LICENSE) license.
