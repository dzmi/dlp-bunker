// ==UserScript==
// @name         DLP-Bunker Bridge (Автоактивация 8766)
// @namespace    http://127.0.0.1:8766/
// @version      2.1.2
// @description  Изолированный мост для DLP-Бункера: спит, пока не запущен порт 8766
// @match        *://*about:sanitized*
// @match        *://*.google.ru/*
// @match        *://*.google.by/*
// @match        *://https://chatgpt.com*
// @match        *://*about:sanitized*
// @match        *://claude.ai/*
// @match        *://aiai.by/*
// @match        *://*.aiai.by/*
// @match        *://*about:sanitized*
// @match        *://*.qwen.ai/*
// @match        *://https://grok.com*
// @match        *://*about:sanitized*
// @match        *://chat.mistral.ai/*
// @grant        GM_xmlhttpRequest
// @grant        GM_getValue
// @grant        GM_setValue
// @connect      127.0.0.1
// @connect      localhost
// ==/UserScript==

(function () {
  'use strict';
  const BASE_URL = 'http://127.0.0.1:8766';
  const INIT_TOK = '__BUNKER_TOKEN__';
  const LANG = 'en';
  const TAB_ID = 'tab_' + Math.random().toString(36).slice(2, 10);
  const T = (LANG === 'ru') ? {
    btnPull: '📥 Из DLP-Бункера', btnNext: '▶ Далее', autoQueue: '⏳ Авто ({n})',
    empty: '⚠️ Пусто', fileAttached: '📎 Файл прикреплён', filesCount: '📎 Файлов: {n}',
    paste: '✅ Вставлено', inClipboard: '📋 В буфере', part: '📨 Часть {i}/{n}', off: '❌ Выкл',
    slicesBtn: '🛡️ Срезы -> DLP-Бункер', patchBtn: '🛡️ Открыть в DLP-Бункере',
    slicesOk: '✅ Срезы (DLP: {n}) -> вставка в чат...', openedInBunker: '✅ Открыто в Бункере!',
    errorStatus: '❌ Ошибка {code}', noConn: '❌ Нет связи с 8766', timeout: '❌ Таймаут 8766',
    captionSingle: '📎 Контекст проекта уже передан во вложении ({name}, {chars} симв.). Прочитай прикреплённый файл и сразу переходи к следующему шагу протокола (НЕ перезапрашивай эти данные повторно).',
    captionMulti: '📎 Контекст проекта уже передан во вложении ({n} файлов, {chars} симв.). Прочитай прикреплённые файлы и сразу переходи к следующему шагу протокола (НЕ перезапрашивай эти данные повторно).'
  } : {
    btnPull: '📥 From DLP-Bunker', btnNext: '▶ Next', autoQueue: '⏳ Auto ({n})',
    empty: '⚠️ Empty', fileAttached: '📎 File attached', filesCount: '📎 Files: {n}',
    paste: '✅ Inserted', inClipboard: '📋 In clipboard', part: '📨 Part {i}/{n}', off: '❌ Off',
    slicesBtn: '🛡️ Slices -> DLP-Bunker', patchBtn: '🛡️ Open in DLP-Bunker',
    slicesOk: '✅ Slices (DLP: {n}) -> pasting to chat...', openedInBunker: '✅ Opened in Bunker!',
    errorStatus: '❌ Error {code}', noConn: '❌ No connection to 8766', timeout: '❌ Timeout 8766',
    captionSingle: '📎 Project context attached ({name}, {chars} chars). Read the attached file and proceed to the next protocol step (do NOT re-request this data).',
    captionMulti: '📎 Project context attached ({n} files, {chars} chars). Read the attached files and proceed to the next protocol step (do NOT re-request this data).'
  };
  const t = (s, v) => s.replace(/\{(\w+)\}/g, (_, k) => (v && v[k] !== undefined ? v[k] : ''));
  const SUPPORTED_DOMAINS = ['google.com', 'google.ru', 'google.by', 'aiai.by', 'deepseek.com', 'chatgpt.com', 'claude.ai', 'qwen.ai', 'grok.com', 'mistral.ai'];
  const isGoogleAiSearch = () => {
    const h = location.hostname.toLowerCase();
    if (!(h === 'google.com' || h.endsWith('.google.com') || h.endsWith('.google.ru') || h.endsWith('.google.by'))) return false;
    if (h.startsWith('gemini.')) return true;
    if (location.pathname === '/search') {
      const p = new URLSearchParams(location.search);
      if (p.get('udm') === '50' || p.get('aep') === '42') return true;
    }
    return Boolean(queryDeep('rich-textarea, [data-xid="aim-input"], textarea[aria-label*="ИИ"], textarea[aria-label*="AI"]').find(isVisible));
  };
  const getTok = () => {
    try { if (typeof GM_getValue === 'function') { const gv = GM_getValue('dlp_bunker_tok', ''); if (gv) return gv; } } catch (_) {}
    return localStorage.getItem('dlp_bunker_tok') || '';
  };
  const setTok = (val) => {
    const clean = String(val || '').trim();
    try { if (typeof GM_setValue === 'function') GM_setValue('dlp_bunker_tok', clean); } catch (_) {}
    try { localStorage.setItem('dlp_bunker_tok', clean); } catch (_) {}
  };
  if (INIT_TOK && !INIT_TOK.startsWith('__')) setTok(INIT_TOK);

  const hdrs = () => {
    const t = getTok();
    return { 'Content-Type': 'application/json', 'X-MCP-Key': t, 'Authorization': 'Bearer ' + t };
  };

  const askTok = () => {
    const v = prompt('Токен DLP-Бункера (порт 8766):', getTok());
    if (v !== null) { setTok(v); return true; }
    return false;
  };

  const queryDeep = (sel, root = document) => {
    const res = Array.from(root.querySelectorAll(sel));
    const w = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
    let n;
    while ((n = w.nextNode())) if (n.shadowRoot) res.push(...queryDeep(sel, n.shadowRoot));
    return res;
  };

  const isVisible = (el) => {
    if (!el || el.disabled || el.readOnly) return false;
    const st = window.getComputedStyle(el);
    if (st.display === 'none' || st.visibility === 'hidden' || st.opacity === '0') return false;
    const r = el.getBoundingClientRect();
    return r.width > 20 && r.height > 10;
  };

  const findAllChatInputs = () => {
    const sels = [
      'rich-textarea div[contenteditable="true"]',
      'div[contenteditable="true"][role="textbox"]',
      'textarea#prompt-textarea',
      'div.ProseMirror[contenteditable="true"]',
      'div[contenteditable="true"]',
      'textarea'
    ];
    const seen = new Set();
    const found = [];
    for (const sel of sels) {
      const list = queryDeep(sel).filter(e => {
        if (seen.has(e) || !isVisible(e) || e.closest?.('#dlp-bunker-dock')) return false;
        if (e.closest?.('user-query, .user-query-container, .edit-container, [data-test-id="edit-query"]')) return false;
        const box = e.closest?.('.query-content, .edit-container, [class*="edit-query"]');
        if (box && /Отмена|Cancel/i.test(box.innerText || '')) return false;
        return true;
      });
      for (const el of list) {
        seen.add(el);
        found.push(el);
      }
    }
    found.sort((a, b) => a.getBoundingClientRect().bottom - b.getBoundingClientRect().bottom);
    return found;
  };

  const findChatInput = () => {
    const all = findAllChatInputs();
    return all.length ? all[all.length - 1] : null;
  };

  const pasteChat = (txt, targetEl = null) => {
    const el = targetEl || findChatInput();
    if (!el) return false;
    el.click();
    el.focus();
    if (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') {
      const proto = el.tagName === 'TEXTAREA' ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
      const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
      if (setter) setter.call(el, txt); else el.value = txt;
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
      return true;
    }
    if (el.isContentEditable) {
      const sel = window.getSelection();
      const range = document.createRange();
      range.selectNodeContents(el);
      sel.removeAllRanges();
      sel.addRange(range);
      try { document.execCommand('delete', false, null); } catch (_) {}
      let ok = false;
      try { ok = document.execCommand('insertText', false, txt); } catch (_) {}
      if (ok && (el.innerText || '').trim().length > 0) return true;
      el.innerHTML = '';
      const p = document.createElement('p');
      p.textContent = txt;
      el.appendChild(p);
      el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: txt }));
      return (el.innerText || '').trim().length > 0;
    }
    return false;
  };

  const setUI = (on) => {
    let dock = document.getElementById('dlp-bunker-dock');
    if (!on) {
      if (dock) dock.style.display = 'none';
      queryDeep('.dlp-bunker-btn').forEach(b => b.remove());
      return;
    }
    if (!dock && document.body) {
      dock = document.createElement('div');
      dock.id = 'dlp-bunker-dock';
      dock.style.cssText = 'position:fixed;bottom:14px;right:215px;z-index:999998;display:flex;align-items:center;gap:4px;font-family:Segoe UI,sans-serif;';
      const btnCss = 'color:#fff;border:none;border-radius:6px;padding:7px 10px;font:600 12px Segoe UI,sans-serif;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.25);';
      dock.innerHTML = '<div id="dlp-cmd-menu" style="display:none;position:absolute;bottom:38px;right:0;background:#0f172a;border:1px solid #334155;border-radius:8px;padding:4px;min-width:240px;box-shadow:0 6px 20px rgba(0,0,0,.35);flex-direction:column;gap:2px;"></div><button id="dlp-clear" title="Очистить поле ввода" style="background:#475569;' + btnCss + '">🧹</button><button id="dlp-pull" style="background:#047857;' + btnCss + '">' + T.btnPull + '</button><button id="dlp-next" style="background:#2563eb;' + btnCss + '">' + T.btnNext + '</button><button id="dlp-cmds" style="background:#1e293b;' + btnCss + '">⚡ ▾</button>';
      document.body.appendChild(dock);
      const sendNow = (targetInp = null) => {
        const inp = targetInp || findChatInput();
        const tryClick = (attempt = 0) => {
          const sels = [
            'button[aria-label*="Send"]:not([disabled])',
            'button[aria-label*="Отправить"]:not([disabled])',
            'button[data-testid="send-button"]:not([disabled])',
            'button[type="submit"]:not([disabled])'
          ];
          let sb = null;
          if (inp) {
            const ir = inp.getBoundingClientRect();
            let bestScore = Infinity;
            for (const s of sels) {
              const found = queryDeep(s).filter(b => !b.closest?.('#dlp-bunker-dock') && isVisible(b));
              for (const btn of found) {
                const br = btn.getBoundingClientRect();
                const dy = Math.abs((br.top + br.height / 2) - (ir.top + ir.height / 2));
                if (dy < 120 && br.left >= ir.left - 40 && dy < bestScore) {
                  bestScore = dy;
                  sb = btn;
                }
              }
            }
          }
          if (sb) {
            sb.click();
            return;
          }
          if (attempt < 4) {
            setTimeout(() => tryClick(attempt + 1), 120);
            return;
          }
          if (inp) {
            inp.focus();
            inp.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, cancelable: true, key: 'Enter', code: 'Enter', keyCode: 13, which: 13 }));
          }
        };
        setTimeout(() => tryClick(0), 140);
      };
      const pumpQueue = (force = false) => {
        const q = window._bunkerTextQueue;
        if (!Array.isArray(q) || q.length === 0) {
          window._bunkerAutoDrain = false;
          return false;
        }
        const curInp = findChatInput();
        if (!curInp) return false;
        if (!force) {
          const curTxt = ((curInp.value !== undefined ? curInp.value : curInp.innerText) || '').trim();
          if (curTxt.length > 0) return false;
          const busy = queryDeep('button[aria-label*="Stop"], button[aria-label*="Остановить"], button[data-testid="stop-button"]').some(isVisible);
          if (busy) return false;
        }
        const nextChunk = q.shift();
        const rem = q.length;
        if (rem === 0) window._bunkerAutoDrain = false;
        const nxtBtn = document.getElementById('dlp-next');
        if (nxtBtn) nxtBtn.textContent = rem > 0 ? t(T.autoQueue, { n: rem }) : T.btnNext;
        if (pasteChat(nextChunk, curInp)) {
          window._bunkerLastAutoSendAt = Date.now();
          sendNow(curInp);
          return true;
        }
        return false;
      };
      if (!window._bunkerQueueTimer) {
        window._bunkerQueueTimer = setInterval(() => {
          if (!window._bunkerAutoDrain) return;
          if (window._bunkerLastAutoSendAt && Date.now() - window._bunkerLastAutoSendAt < 3200) return;
          pumpQueue(false);
        }, 1600);
      }
      document.getElementById('dlp-clear').onclick = (e) => {
        const b = e.target;
        window._bunkerTextQueue = [];
        window._bunkerAutoDrain = false;
        const nxtBtn = document.getElementById('dlp-next');
        if (nxtBtn) nxtBtn.textContent = T.btnNext;
        pasteChat('');
        b.textContent = '✅';
        setTimeout(() => { b.textContent = '🧹'; }, 1000);
      };
      document.getElementById('dlp-next').onclick = () => {
        if (pumpQueue(true)) return;
        const curInp = findChatInput();
        if (curInp && pasteChat('далее', curInp)) sendNow(curInp);
      };
      const menu = document.getElementById('dlp-cmd-menu');
      const presets = [
        ['🗺️ Запросить AST-карту', 'Изучи проект: сначала запроси AST-карту через JSON {"need_ast": true}.'],
        ['✂️ Дозапрос срезов (не гадать)', 'Не гадай по коду и не перезапрашивай уже загруженные в чате строки — запроси только недостающие диапазоны через JSON {"need_slices": [{"file": "...", "start_line": 1, "end_line": 100}]}.'],
        ['📦 Выдай JSON-патч', 'Контекст получен. Выдай компактный атомарный JSON-патч с ключами "actions" и "next_step".'],
        ['🧩 Разбей на части (< 3200)', 'Патч слишком большой. Разбей его на короткие части (до 3200 симв., 1 файл за ответ) и остановись после Части 1.'],
        ['🔍 Проверь слэши и JSON', 'Проверь баланс скобок и экранирование слэшей (\\, \", \n) в предыдущем JSON и перевыдай валидный патч.'],
        ['🧪 Напиши unittest', 'Напиши автотест на стандартном Python unittest (с tempfile.TemporaryDirectory) для проверки этих изменений.']
      ];
      presets.forEach(([label, promptTxt]) => {
        const item = document.createElement('button');
        item.type = 'button';
        item.textContent = label;
        item.style.cssText = 'text-align:left;background:transparent;color:#f8fafc;border:none;border-radius:5px;padding:6px 9px;font:12px Segoe UI,sans-serif;cursor:pointer;';
        item.onmouseenter = () => { item.style.background = '#1e293b'; };
        item.onmouseleave = () => { item.style.background = 'transparent'; };
        item.onclick = () => { menu.style.display = 'none'; pasteChat(promptTxt); };
        menu.appendChild(item);
      });
      document.getElementById('dlp-cmds').onclick = (e) => {
        e.stopPropagation();
        menu.style.display = (menu.style.display === 'flex') ? 'none' : 'flex';
      };
      document.addEventListener('click', (e) => { if (!dock.contains(e.target)) menu.style.display = 'none'; });
      document.getElementById('dlp-pull').onclick = (e) => {
        window._bunkerLastPullAt = Date.now();
        window._bunkerTextQueue = [];
        const nxtReset = document.getElementById('dlp-next');
        if (nxtReset) nxtReset.textContent = '▶ Далее';
        const b = e.target;
        b.textContent = '⏳...';
        GM_xmlhttpRequest({
          method: 'GET', url: BASE_URL + '/api/outbound?tab_id=' + encodeURIComponent(TAB_ID), headers: hdrs(),
          onload: r => {
            if (r.status === 401 && askTok()) return b.click();
            const d = JSON.parse(r.responseText || '{}');
            const lim = Number(d.file_limit || 4500);
            const filesArr = Array.isArray(d.files) ? d.files : [];
            const useFile = Boolean(d.as_file || (d.text && d.text.length > lim));
            if (!d.text) b.textContent = T.empty;
            else if (useFile && attachFilesBatch(filesArr.length ? filesArr : [{ name: d.filename || 'bunker_context.txt', text: d.text }], d.text.length)) {
              b.textContent = filesArr.length > 1 ? t(T.filesCount, { n: filesArr.length }) : T.fileAttached;
            } else if (filesArr.length > 1) {
              const totalP = filesArr.length;
              const tagged = filesArr.map((f, idx) => `[Часть ${idx + 1}/${totalP}${idx + 1 < totalP ? ' — ответь только словом Жду' : ' — все части переданы, выполняй задачу'}]\n${f.text}`);
              window._bunkerTextQueue = tagged.slice(1);
              window._bunkerAutoDrain = true;
              window._bunkerLastAutoSendAt = Date.now();
              const nxtBtn = document.getElementById('dlp-next');
              if (nxtBtn) nxtBtn.textContent = t(T.autoQueue, { n: window._bunkerTextQueue.length });
              if (pasteChat(tagged[0])) b.textContent = t(T.part, { i: 1, n: totalP }); else b.textContent = T.inClipboard;
            } else if (pasteChat(d.text)) b.textContent = T.paste;
            else { navigator.clipboard?.writeText(d.text); b.textContent = T.inClipboard; }
            setTimeout(() => { b.textContent = T.btnPull; }, 1800);
          },
          onerror: () => { b.textContent = T.off; setTimeout(() => { b.textContent = T.btnPull; }, 1800); }
        });
      };
    }
    if (dock) dock.style.display = 'flex';
    queryDeep('pre, code-block, .ds-markdown-paragraph, p').forEach(pre => {
      const isPara = (pre.tagName === 'P' || pre.classList?.contains('ds-markdown-paragraph'));
      if (isPara && (pre.closest?.('pre, code-block, user-query, [data-message-id="user"]') || pre.querySelector?.('code'))) return;
      if (pre.tagName === 'PRE' && pre.closest?.('code-block')) return;
      const hostBox = pre.closest?.('code-block') || pre;
      if (hostBox.dataset.bunkerBound || hostBox.previousElementSibling?.classList?.contains('dlp-bunker-btn')) return;
      const t = (pre.textContent || pre.innerText || '').trim();
      if (isPara && (!t.startsWith('{') || !t.endsWith('}'))) return;
      if (pre.closest?.('user-query, [data-message-id="user"], [class*="user-message"]')) return;
      const isFalseAck = /"need_ast"\s*:\s*false/i.test(t) && !t.includes('"need_slices"') && !t.includes('"need_context"');
      const isNeed = !isFalseAck && (t.includes('"need_slices"') || t.includes('"need_context"') || /"need_ast"\s*:\s*true/i.test(t));
      const hasNonEmptyActions = /"actions"\s*:\s*\[\s*\{/.test(t);
      const isPatch = hasNonEmptyActions || /^#+\s*FILE:/m.test(t);
      if (!isNeed && !isPatch) return;
      hostBox.dataset.bunkerBound = '1';
      const btn = document.createElement('button');
      btn.className = 'dlp-bunker-btn';
      btn.type = 'button';
      btn.textContent = isNeed ? T.slicesBtn : T.patchBtn;
      btn.style.cssText = 'display:inline-block;margin:6px 6px 4px 0;padding:5px 11px;background:#047857;color:#fff;border:none;border-radius:6px;font:600 12px Segoe UI,sans-serif;cursor:pointer;z-index:9999;position:relative;';
      btn.onclick = () => {
        const codeEl = pre.querySelector?.('code');
        let raw = ((codeEl ? codeEl.textContent : pre.textContent) || (codeEl ? codeEl.innerText : pre.innerText) || '').replace(/[\u00a0\u200b\u200c\u200d\ufeff]/g, ' ').trim();
        raw = raw.replace(/^(?:json|python|javascript|js|text)\s*(?:\r?\n|\s)*(?:\d+\s*(?:\r?\n|\s)*)+/i, '').trim();
        const fb = raw.indexOf('{');
        const lb = raw.lastIndexOf('}');
        if (fb !== -1 && lb > fb) raw = raw.slice(fb, lb + 1);
        const origTxt = isNeed ? T.slicesBtn : T.patchBtn;
        btn.textContent = '⏳...';
        const resetBtn = (ms = 2400) => setTimeout(() => { btn.textContent = origTxt; }, ms);
        GM_xmlhttpRequest({
          method: 'POST', url: BASE_URL + '/api/preview_patch', headers: hdrs(),
          timeout: 5000,
          data: JSON.stringify({ patch_text: raw, tab_id: TAB_ID, page_url: location.href }),
          onload: r => {
            if (r.status === 401 && askTok()) return btn.click();
            if (r.status === 200) {
              let res = {};
              try { res = JSON.parse(r.responseText || '{}'); } catch (_) {}
              if (res.mode === 'slices_auto_pasted' && res.text) {
                navigator.clipboard?.writeText(res.text);
                btn.textContent = t(T.slicesOk, { n: res.masked || 0 });
                const pullBtn = document.getElementById('dlp-pull');
                if (pullBtn) pullBtn.click();
                else pasteChat(res.text);
                const sendBtn = queryDeep('button[aria-label*="Send"], button[aria-label*="Отправить"], button[data-testid="send-button"]').find(b => isVisible(b));
                if (sendBtn) {
                  sendBtn.style.outline = '3px solid #16a34a';
                  setTimeout(() => { sendBtn.style.outline = ''; }, 4000);
                }
              } else {
                btn.textContent = res.message || T.openedInBunker;
              }
            } else {
              btn.textContent = t(T.errorStatus, { code: r.status });
            }
            resetBtn(2600);
          },
          onerror: () => { btn.textContent = T.noConn; resetBtn(2500); },
          ontimeout: () => { btn.textContent = T.timeout; resetBtn(2500); }
        });
      };
      if (hostBox.parentNode) hostBox.parentNode.insertBefore(btn, hostBox);
    });
  };

  const attachFilesBatch = (fileItems, totalChars = 0) => {
    const el = findChatInput();
    if (!el || !Array.isArray(fileItems) || !fileItems.length) return false;
    const h = location.hostname.toLowerCase();
    const isGoogleSearchAi = (h === 'google.com' || h.endsWith('.google.com') || h.endsWith('.google.ru') || h.endsWith('.google.by')) && !h.startsWith('gemini.');
    const isQwenChat = h === 'qwen.ai' || h.endsWith('.qwen.ai');
    if (isGoogleSearchAi || isQwenChat) return false;
    try {
      const stamp = new Date().toTimeString().slice(0, 8).replace(/:/g, '');
      const dt = new DataTransfer();
      const usedNames = [];
      for (const item of fileItems) {
        const rawName = String(item.name || 'bunker_context.txt');
        const dot = rawName.lastIndexOf('.');
        const uniqName = dot > 0 ? `${rawName.slice(0, dot)}_${stamp}${rawName.slice(dot)}` : `${rawName}_${stamp}`;
        usedNames.push(uniqName);
        const f = new File([String(item.text || '')], uniqName, { type: 'text/plain' });
        dt.items.add(f);
      }
      el.focus();
      const fileInp = queryDeep('input[type="file"]').find(i => !i.disabled);
      if (fileInp) {
        fileInp.files = dt.files;
        fileInp.dispatchEvent(new Event('change', { bubbles: true }));
      } else {
        const pasteEv = new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt });
        el.dispatchEvent(pasteEv);
      }
      const caption = fileItems.length > 1
        ? t(T.captionMulti, { n: fileItems.length, chars: totalChars })
        : t(T.captionSingle, { name: usedNames[0], chars: totalChars });
      const curInp = findChatInput();
      const curVal = curInp ? ((curInp.value !== undefined ? curInp.value : curInp.innerText) || '').trim() : '';
      if (!curVal) pasteChat(caption);
      return true;
    } catch (_) { return false; }
  };

  document.addEventListener('click', (ev) => {
    const a = ev.target?.closest?.('a');
    if (!a) return;
    const href = (a.getAttribute('href') || '').trim();
    const txt = (a.innerText || '').trim().toLowerCase();
    const targetHost = 'bunker' + '.local';
    if (href.includes(targetHost) || href.startsWith('#bunker-next') || (href.startsWith('#') && txt === 'далее')) {
      ev.preventDefault();
      ev.stopPropagation();
      if (pasteChat('далее')) {
        setTimeout(() => {
          const sendBtn = queryDeep('button[aria-label*="Send"], button[aria-label*="Отправить"], button[data-testid="send-button"]').find(b => isVisible(b));
          if (sendBtn) sendBtn.click();
        }, 120);
      }
    }
  }, true);

  let lastInitSid = '';
  let lastPushSeq = null;
  const isSupportedWebApp = () => {
    const h = location.hostname.toLowerCase();
    if (h === 'google.com' || h.endsWith('.google.com') || h.endsWith('.google.ru') || h.endsWith('.google.by')) return isGoogleAiSearch();
    return SUPPORTED_DOMAINS.some(d => h === d || h.endsWith('.' + d));
  };
  const isTargetChatAllowed = (targetChat) => {
    const t = String(targetChat || 'Авто (все)').toLowerCase();
    const h = location.hostname.toLowerCase();
    if (!t || t.includes('авто')) return isSupportedWebApp();
    if (t.includes('gemini') || t.includes('google')) return isGoogleAiSearch();
    if (t.includes('aiai')) return h === 'aiai.by' || h.endsWith('.aiai.by');
    if (t.includes('deepseek')) return h === 'deepseek.com' || h.endsWith('.deepseek.com');
    if (t.includes('chatgpt')) return h === 'chatgpt.com' || h.endsWith('.chatgpt.com');
    if (t.includes('claude')) return h === 'claude.ai' || h.endsWith('.claude.ai');
    if (t.includes('qwen')) return h === 'qwen.ai' || h.endsWith('.qwen.ai');
    if (t.includes('grok')) return h === 'grok.com' || h.endsWith('.grok.com');
    if (t.includes('mistral')) return h === 'mistral.ai' || h.endsWith('.mistral.ai');
    return false;
  };
  setInterval(() => {
    GM_xmlhttpRequest({
      method: 'GET', url: BASE_URL + '/api/bunker/status', timeout: 600,
      onload: r => {
        if (r.status !== 200) {
          lastInitSid = '';
          lastPushSeq = null;
          setUI(false);
          return;
        }
        let st = {};
        try { st = JSON.parse(r.responseText || '{}'); } catch (_) {}
        const allowed = isTargetChatAllowed(st.target_chat);
        setUI(allowed);
        const sid = String(st.session_id || '1');
        const pSeq = Number(st.push_seq || 0);
        if (lastPushSeq === null) {
          lastPushSeq = pSeq;
          lastInitSid = sid;
          return;
        }
        if (!allowed) {
          lastPushSeq = pSeq;
          return;
        }
        const actTab = String(st.active_tab_id || '');
        const isMyTab = (!actTab || actTab === TAB_ID);
        if (pSeq > lastPushSeq) {
          lastPushSeq = pSeq;
          if (isMyTab && (!window._bunkerLastPullAt || Date.now() - window._bunkerLastPullAt > 2500)) {
            const pullBtn = document.getElementById('dlp-pull');
            if (pullBtn) pullBtn.click();
            const sendBtn = queryDeep('button[aria-label*="Send"], button[aria-label*="Отправить"], button[data-testid="send-button"]').find(b => isVisible(b));
            if (sendBtn) {
              sendBtn.style.outline = '3px solid #16a34a';
              setTimeout(() => { sendBtn.style.outline = ''; }, 5000);
            }
          }
        }
        if (sid && sid !== lastInitSid) {
          lastInitSid = sid;
        }
      },
      onerror: () => { lastInitSid = ''; setUI(false); },
      ontimeout: () => { lastInitSid = ''; setUI(false); }
    });
  }, 1800);
})();
