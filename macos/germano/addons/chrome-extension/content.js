/* Germano AI 2.00 — Content Script universale per Chrome.
   Anonimizza con 1 clic tutto cio' che l'utente sta vedendo:
   - Google Docs, Sheets, Slides (via google_suite.js)
   - Gmail (compose + messaggi aperti), Google Forms, Keep, Calendar, Drive
   - Qualsiasi sito web, gestionale PA, CRM, chat AI (ChatGPT, Claude, Gemini) e moduli HTML
   Mantiene la cronologia locale in memoria della scheda per il Ripristino istantaneo 1-clic. */
'use strict';

(function () {
  if (window.__GERMANO_EXT_LOADED__) return;
  window.__GERMANO_EXT_LOADED__ = true;

  const CHUNK_SIZE = 120;
  const SKIP_TAGS = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'IFRAME', 'OBJECT', 'EMBED', 'SVG', 'CANVAS', 'HEAD', 'META', 'LINK', 'TITLE']);
  const state = {
    changes: [],      // [{ kind: 'text'|'value'|'prop', node, prop, original }]
    mapping: {},      // { "[PERSONA_1]": "Mario Rossi" }
    totalMasked: 0,
    lastPreview: '',
    floatingEl: null,
    bannerEl: null,
  };

  function getApp() {
    if (window.GermanoGoogleSuite) return window.GermanoGoogleSuite.detectWorkspaceApp(window.location);
    return { id: 'web', name: window.location.hostname || 'Web', icon: '🌐', workspace: false };
  }

  function isGermanoUi(node) {
    if (!node) return false;
    const el = node.nodeType === 1 ? node : node.parentElement;
    return Boolean(el && el.closest && el.closest('[data-germano-ui="1"]'));
  }

  function isVisible(el) {
    if (!el || el.nodeType !== 1) return false;
    if (el.hidden || el.getAttribute('aria-hidden') === 'true') return false;
    const style = window.getComputedStyle(el);
    if (!style || style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') return false;
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  }

  function recordChange(node, kind, original, prop = '') {
    state.changes.push({ kind, node, prop, original });
  }

  async function callBackground(msg) {
    return new Promise((resolve) => {
      try {
        chrome.runtime.sendMessage(msg, (resp) => {
          if (chrome.runtime.lastError) {
            resolve({ ok: false, status: 0, data: { error: chrome.runtime.lastError.message } });
          } else {
            resolve(resp || { ok: false, status: 0, data: { error: 'Nessuna risposta dal servizio Germano AI.' } });
          }
        });
      } catch (e) {
        resolve({ ok: false, status: 0, data: { error: String(e) } });
      }
    });
  }

  async function anonymizeBatch(texts, source, options, lang) {
    const allResults = [];
    const mapping = {};
    const entities = [];
    let totalMasked = 0;
    let enforcedPa = false;

    for (let i = 0; i < texts.length; i += CHUNK_SIZE) {
      const slice = texts.slice(i, i + CHUNK_SIZE);
      const r = await callBackground({
        type: 'GERMANO_ANONYMIZE',
        texts: slice,
        options: options || {},
        source: source || getApp().id,
        lang: lang || 'it',
      });
      if (!r || !r.ok) {
        const msg = (r && r.data && (r.data.message || r.data.error)) || 'Errore nella comunicazione con Germano AI.';
        return { ok: false, status: (r && r.status) || 0, error: msg };
      }
      const d = r.data || {};
      (d.results || []).forEach((item) => {
        allResults.push(item);
        (item.entities || []).forEach((ent) => entities.push(ent));
      });
      Object.assign(mapping, d.mapping || {});
      totalMasked += Number(d.total_masked || 0);
      if (d.enforced_pa) enforcedPa = true;
    }
    Object.assign(state.mapping, mapping);
    state.totalMasked += totalMasked;
    return { ok: true, results: allResults, mapping, entities, totalMasked, enforcedPa };
  }

  function triggerInputEvents(el) {
    try {
      el.dispatchEvent(new InputEvent('input', { bubbles: true, cancelable: true }));
    } catch (e) {
      el.dispatchEvent(new Event('input', { bubbles: true }));
    }
    el.dispatchEvent(new Event('change', { bubbles: true }));
  }

  async function anonymizeSelectionWeb(options, lang) {
    const active = document.activeElement;
    if (active && (active.tagName === 'TEXTAREA' || (active.tagName === 'INPUT' && /^(text|search|email|tel|url|)$/i.test(active.type || '')))) {
      const start = active.selectionStart || 0;
      const end = active.selectionEnd || 0;
      const full = active.value || '';
      const targetText = end > start ? full.slice(start, end) : full;
      if (!targetText.trim()) return { ok: false, error: 'Nessun testo selezionato nel campo attivo.' };
      const resp = await anonymizeBatch([targetText], getApp().id, options, lang);
      if (!resp.ok) return resp;
      const anon = (resp.results[0] && resp.results[0].anonymized) || targetText;
      recordChange(active, 'value', full);
      active.value = end > start ? full.slice(0, start) + anon + full.slice(end) : anon;
      triggerInputEvents(active);
      return { ok: true, app: getApp().id, masked: resp.totalMasked, mapping: resp.mapping,
               entities: resp.entities, enforcedPa: resp.enforcedPa, previewText: anon };
    }
    const sel = window.getSelection();
    if (!sel || sel.rangeCount === 0 || !sel.toString().trim()) {
      return { ok: false, error: 'Seleziona prima un testo nella pagina.' };
    }
    const raw = sel.toString();
    const resp = await anonymizeBatch([raw], getApp().id, options, lang);
    if (!resp.ok) return resp;
    const anon = (resp.results[0] && resp.results[0].anonymized) || raw;
    const range = sel.getRangeAt(0);
    const editable = range.commonAncestorContainer &&
      (range.commonAncestorContainer.nodeType === 1 ? range.commonAncestorContainer : range.commonAncestorContainer.parentElement);
    if (editable && editable.isContentEditable) {
      recordChange(editable, 'prop', editable.innerHTML, 'innerHTML');
      range.deleteContents();
      range.insertNode(document.createTextNode(anon));
      triggerInputEvents(editable);
      return { ok: true, app: getApp().id, masked: resp.totalMasked, mapping: resp.mapping,
               entities: resp.entities, enforcedPa: resp.enforcedPa, previewText: anon };
    }
    if (range.startContainer === range.endContainer && range.startContainer.nodeType === 3) {
      const tn = range.startContainer;
      const orig = tn.nodeValue || '';
      recordChange(tn, 'text', orig);
      tn.nodeValue = orig.slice(0, range.startOffset) + anon + orig.slice(range.endOffset);
      return { ok: true, app: getApp().id, masked: resp.totalMasked, mapping: resp.mapping,
               entities: resp.entities, enforcedPa: resp.enforcedPa, previewText: anon };
    }
    // Selezione multi-nodo in sola lettura: anonimizza i text node toccati dalla selezione
    const walker = document.createTreeWalker(range.commonAncestorContainer, NodeFilter.SHOW_TEXT, null);
    const touched = [];
    let nd;
    while ((nd = walker.nextNode())) {
      if (sel.containsNode(nd, true) && nd.nodeValue && nd.nodeValue.trim() && !isGermanoUi(nd)) {
        touched.push(nd);
      }
    }
    if (touched.length) {
      const r2 = await anonymizeBatch(touched.map((x) => x.nodeValue), getApp().id, options, lang);
      if (!r2.ok) return r2;
      touched.forEach((tn, i) => {
        const a = r2.results[i] && r2.results[i].anonymized;
        if (typeof a === 'string' && a !== tn.nodeValue) {
          recordChange(tn, 'text', tn.nodeValue);
          tn.nodeValue = a;
        }
      });
      return { ok: true, app: getApp().id, masked: r2.totalMasked, mapping: r2.mapping,
               entities: r2.entities, enforcedPa: r2.enforcedPa, previewText: anon };
    }
    return { ok: true, app: getApp().id, masked: resp.totalMasked, mapping: resp.mapping,
             entities: resp.entities, enforcedPa: resp.enforcedPa, previewText: anon };
  }

  async function anonymizeWholeWebPage(options, lang) {
    const items = []; // [{ kind: 'value'|'text', node, original }]
    // 1. Campi editabili visibili (textarea, input testo/email/tel/url/search)
    document.querySelectorAll('textarea, input').forEach((el) => {
      if (isGermanoUi(el) || !isVisible(el)) return;
      if (el.tagName === 'INPUT' && !/^(text|search|email|tel|url|)$/i.test(el.type || '')) return;
      if (el.value && el.value.trim().length > 0) {
        items.push({ kind: 'value', node: el, original: el.value });
      }
    });

    // 2. Tutti i nodi di testo visibili della pagina (inclusi Gmail compose/messaggi, Google Forms/Keep/Calendar, CRM, PA)
    const walker = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        if (!node.nodeValue || !node.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
        const p = node.parentElement;
        if (!p || SKIP_TAGS.has(p.tagName) || isGermanoUi(p)) return NodeFilter.FILTER_REJECT;
        if (!isVisible(p)) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    let nd;
    while ((nd = walker.nextNode())) {
      items.push({ kind: 'text', node: nd, original: nd.nodeValue });
    }

    if (!items.length) {
      return { ok: true, app: getApp().id, masked: 0, mapping: {}, entities: [], note: 'Nessun testo visibile da anonimizzare.' };
    }

    const resp = await anonymizeBatch(items.map((x) => x.original), getApp().id, options, lang);
    if (!resp.ok) return resp;

    const touchedEditable = new Set();
    items.forEach((it, idx) => {
      const anon = resp.results[idx] && resp.results[idx].anonymized;
      if (typeof anon !== 'string' || anon === it.original) return;
      if (it.kind === 'value') {
        recordChange(it.node, 'value', it.original);
        it.node.value = anon;
        touchedEditable.add(it.node);
      } else {
        recordChange(it.node, 'text', it.original);
        it.node.nodeValue = anon;
        const ce = it.node.parentElement && it.node.parentElement.closest && it.node.parentElement.closest('[contenteditable="true"]');
        if (ce) touchedEditable.add(ce);
      }
    });
    touchedEditable.forEach(triggerInputEvents);

    return {
      ok: true,
      app: getApp().id,
      masked: resp.totalMasked,
      mapping: resp.mapping,
      entities: resp.entities,
      enforcedPa: resp.enforcedPa,
      note: resp.totalMasked > 0
        ? `Anonimizzati ${resp.totalMasked} dati personali nella pagina visibile.`
        : 'Nessun dato personale rilevato nella pagina visibile.',
    };
  }

  function restorePageChanges() {
    let restored = 0;
    for (let i = state.changes.length - 1; i >= 0; i -= 1) {
      const ch = state.changes[i];
      try {
        if (ch.kind === 'text') {
          ch.node.nodeValue = ch.original;
          restored += 1;
        } else if (ch.kind === 'value') {
          ch.node.value = ch.original;
          triggerInputEvents(ch.node);
          restored += 1;
        } else if (ch.kind === 'prop' && ch.prop) {
          ch.node[ch.prop] = ch.original;
          restored += 1;
        }
      } catch (e) { /* nodo rimosso */ }
    }
    state.changes = [];
    state.mapping = {};
    state.totalMasked = 0;
    removeBanner();
    return { ok: true, restored };
  }

  function removeBanner() {
    if (state.bannerEl) {
      state.bannerEl.remove();
      state.bannerEl = null;
    }
  }

  function showResultBanner(title, note, previewText) {
    removeBanner();
    const box = document.createElement('div');
    box.setAttribute('data-germano-ui', '1');
    box.style.cssText = [
      'position:fixed', 'right:16px', 'bottom:68px', 'z-index:2147483646',
      'max-width:380px', 'background:#0f172a', 'color:#f8fafc', 'border:1px solid #334155',
      'border-radius:12px', 'padding:12px 14px', 'box-shadow:0 12px 32px rgba(0,0,0,0.45)',
      'font:13px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif',
    ].join(';');
    const head = document.createElement('div');
    head.style.cssText = 'display:flex;align-items:center;justify-content:space-between;gap:8px;font-weight:700;margin-bottom:4px;';
    const t = document.createElement('span');
    t.textContent = title;
    const closeBtn = document.createElement('button');
    closeBtn.type = 'button';
    closeBtn.textContent = '✕';
    closeBtn.style.cssText = 'background:none;border:none;color:#94a3b8;cursor:pointer;font-size:14px;padding:0 4px;';
    closeBtn.onclick = removeBanner;
    head.append(t, closeBtn);
    box.append(head);

    if (note) {
      const p = document.createElement('div');
      p.style.cssText = 'color:#cbd5e1;font-size:12px;margin-bottom:8px;';
      p.textContent = note;
      box.append(p);
    }
    const row = document.createElement('div');
    row.style.cssText = 'display:flex;gap:6px;flex-wrap:wrap;';
    if (previewText) {
      const copyBtn = document.createElement('button');
      copyBtn.type = 'button';
      copyBtn.textContent = '📋 Copia testo anonimizzato';
      copyBtn.style.cssText = 'background:#2563eb;color:#fff;border:none;border-radius:7px;padding:5px 10px;cursor:pointer;font-size:12px;font-weight:600;';
      copyBtn.onclick = async () => {
        if (window.GermanoGoogleSuite) await window.GermanoGoogleSuite.writeClipboardBoth(previewText, '');
        else if (navigator.clipboard) await navigator.clipboard.writeText(previewText).catch(() => {});
        copyBtn.textContent = '✅ Copiato';
      };
      row.append(copyBtn);
    }
    if (state.changes.length > 0) {
      const undoBtn = document.createElement('button');
      undoBtn.type = 'button';
      undoBtn.textContent = '↩️ Ripristina';
      undoBtn.style.cssText = 'background:#1e293b;color:#e2e8f0;border:1px solid #475569;border-radius:7px;padding:5px 10px;cursor:pointer;font-size:12px;font-weight:600;';
      undoBtn.onclick = () => restorePageChanges();
      row.append(undoBtn);
    }
    if (row.children.length) box.append(row);
    document.body.append(box);
    state.bannerEl = box;
  }

  async function runAnonymize({ selectionOnly = false, options = {}, lang = 'it' } = {}) {
    const app = getApp();
    const boundBatch = (texts, src) => anonymizeBatch(texts, src || app.id, options, lang);
    let res;
    if (app.id === 'gdocs' && window.GermanoGoogleSuite) {
      res = await window.GermanoGoogleSuite.anonymizeGoogleDocs({ selectionOnly, anonymizeBatch: boundBatch });
    } else if (app.id === 'gsheets' && window.GermanoGoogleSuite) {
      res = await window.GermanoGoogleSuite.anonymizeGoogleSheets({ selectionOnly, anonymizeBatch: boundBatch });
    } else if (app.id === 'gslides' && window.GermanoGoogleSuite) {
      res = await window.GermanoGoogleSuite.anonymizeGoogleSlides({
        selectionOnly,
        anonymizeBatch: boundBatch,
        recordDomChange: (node, prop, orig) => recordChange(node, 'prop', orig, prop),
      });
    } else if (selectionOnly) {
      res = await anonymizeSelectionWeb(options, lang);
    } else {
      res = await anonymizeWholeWebPage(options, lang);
    }

    if (res && res.ok) {
      state.lastPreview = res.previewText || '';
      if (res.app === 'gdocs' || res.app === 'gsheets' || res.app === 'gslides') {
        showResultBanner(`🛡️ Germano AI · ${app.name} (${res.masked || 0} dati oscurati)`, res.note || '', res.previewText || '');
      }
    }
    return res;
  }

  // Pulsante floating discreto (opzionale, mostrato di default su Google Workspace e attivabile/disattivabile nella rotellina)
  async function maybeMountFloatingButton() {
    if (!document.body || window.top !== window.self) return;
    const app = getApp();
    const r = await callBackground({ type: 'GERMANO_GET_PREFS' });
    const prefs = (r && r.prefs) || {};
    const show = prefs.showFloating === undefined ? app.workspace : Boolean(prefs.showFloating);
    if (!show) {
      if (state.floatingEl) { state.floatingEl.remove(); state.floatingEl = null; }
      return;
    }
    if (state.floatingEl) return;
    const pill = document.createElement('div');
    pill.setAttribute('data-germano-ui', '1');
    pill.style.cssText = [
      'position:fixed', 'right:16px', 'bottom:16px', 'z-index:2147483645',
      'display:flex', 'align-items:center', 'gap:4px', 'background:#0f172a',
      'border:1px solid #334155', 'border-radius:999px', 'padding:4px 6px',
      'box-shadow:0 8px 24px rgba(0,0,0,0.35)', 'font:600 12px/1 system-ui,-apple-system,Segoe UI,sans-serif',
    ].join(';');
    const mainBtn = document.createElement('button');
    mainBtn.type = 'button';
    mainBtn.textContent = '🛡️ Anonimizza tutto';
    mainBtn.title = 'Germano AI — Anonimizza ciò che stai vedendo';
    mainBtn.style.cssText = 'background:#2563eb;color:#fff;border:none;border-radius:999px;padding:7px 12px;cursor:pointer;font:inherit;';
    mainBtn.onclick = async () => {
      mainBtn.disabled = true;
      const old = mainBtn.textContent;
      mainBtn.textContent = '⏳ Analisi…';
      const pr = await callBackground({ type: 'GERMANO_GET_PREFS' });
      const opts = (pr && pr.prefs && pr.prefs.options) || {};
      const res = await runAnonymize({ selectionOnly: false, options: opts, lang: (pr && pr.prefs && pr.prefs.lang) || 'it' });
      mainBtn.disabled = false;
      if (res && res.ok) {
        mainBtn.textContent = `✅ ${res.masked || 0} oscurati`;
        setTimeout(() => { mainBtn.textContent = old; }, 3000);
      } else {
        mainBtn.textContent = old;
        showResultBanner('⚠️ Germano AI', (res && res.error) || 'Operazione non riuscita.', '');
      }
    };
    const close = document.createElement('button');
    close.type = 'button';
    close.textContent = '✕';
    close.title = 'Nascondi in questa scheda';
    close.style.cssText = 'background:none;border:none;color:#94a3b8;cursor:pointer;padding:4px 6px;font-size:12px;';
    close.onclick = () => { pill.remove(); state.floatingEl = null; };
    pill.append(mainBtn, close);
    document.body.append(pill);
    state.floatingEl = pill;
  }

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (!msg || typeof msg !== 'object') return false;
    if (msg.type === 'GERMANO_PAGE_CONTEXT') {
      sendResponse({
        ok: true,
        app: getApp(),
        canRestore: state.changes.length > 0,
        totalMasked: state.totalMasked,
        hasSelection: Boolean(window.getSelection && window.getSelection().toString().trim()),
      });
      return true;
    }
    if (msg.type === 'GERMANO_RUN_PAGE') {
      runAnonymize({ selectionOnly: Boolean(msg.selectionOnly), options: msg.options || {}, lang: msg.lang || 'it' })
        .then(sendResponse);
      return true;
    }
    if (msg.type === 'GERMANO_RESTORE_PAGE') {
      sendResponse(restorePageChanges());
      return true;
    }
    if (msg.type === 'GERMANO_REFRESH_FLOATING') {
      maybeMountFloatingButton().then(() => sendResponse({ ok: true }));
      return true;
    }
    return false;
  });

  maybeMountFloatingButton();
})();
