/* Germano AI 2.00 — Supporto dedicato Google Workspace (Google Docs, Sheets, Slides, Gmail, Forms, Keep, Calendar, Drive).
   Espone window.GermanoGoogleSuite usato da content.js. */
'use strict';

(function () {
  function detectWorkspaceApp(loc) {
    const host = (loc.hostname || '').toLowerCase();
    const path = (loc.pathname || '').toLowerCase();
    if (host === 'docs.google.com') {
      if (path.startsWith('/document')) return { id: 'gdocs', name: 'Google Docs', icon: '📄', workspace: true };
      if (path.startsWith('/spreadsheets')) return { id: 'gsheets', name: 'Google Sheets', icon: '📊', workspace: true };
      if (path.startsWith('/presentation')) return { id: 'gslides', name: 'Google Slides', icon: '📽️', workspace: true };
      if (path.startsWith('/forms')) return { id: 'gforms', name: 'Google Forms', icon: '📝', workspace: true };
      return { id: 'gworkspace', name: 'Google Workspace', icon: '📄', workspace: true };
    }
    if (host === 'mail.google.com') return { id: 'gmail', name: 'Gmail', icon: '✉️', workspace: true };
    if (host === 'keep.google.com') return { id: 'gkeep', name: 'Google Keep', icon: '🗒️', workspace: true };
    if (host === 'calendar.google.com') return { id: 'gcalendar', name: 'Google Calendar', icon: '📅', workspace: true };
    if (host === 'drive.google.com') return { id: 'gdrive', name: 'Google Drive', icon: '📁', workspace: true };
    if (host === 'chat.google.com') return { id: 'gchat', name: 'Google Chat', icon: '💬', workspace: true };
    return { id: 'web', name: host || 'Pagina web', icon: '🌐', workspace: false };
  }

  function getDocsEventTarget() {
    const iframe = document.querySelector('iframe.docs-texteventtarget-iframe');
    if (iframe && iframe.contentDocument && iframe.contentDocument.body) {
      return { iframe, doc: iframe.contentDocument, el: iframe.contentDocument.querySelector('[contenteditable="true"]') || iframe.contentDocument.body };
    }
    return null;
  }

  function sleep(ms) {
    return new Promise((r) => setTimeout(r, ms));
  }

  async function readClipboardBoth() {
    let html = '';
    let plain = '';
    try {
      if (navigator.clipboard && navigator.clipboard.read) {
        const items = await navigator.clipboard.read();
        for (const it of items) {
          if (!html && it.types.includes('text/html')) {
            html = await (await it.getType('text/html')).text();
          }
          if (!plain && it.types.includes('text/plain')) {
            plain = await (await it.getType('text/plain')).text();
          }
        }
      }
    } catch (e) { /* fallback readText */ }
    if (!plain) {
      try {
        if (navigator.clipboard && navigator.clipboard.readText) {
          plain = await navigator.clipboard.readText();
        }
      } catch (e) { /* nessuna lettura clipboard */ }
    }
    return { html, plain };
  }

  async function writeClipboardBoth(plain, html) {
    try {
      if (html && navigator.clipboard && navigator.clipboard.write && typeof ClipboardItem !== 'undefined') {
        await navigator.clipboard.write([new ClipboardItem({
          'text/plain': new Blob([plain], { type: 'text/plain' }),
          'text/html': new Blob([html], { type: 'text/html' }),
        })]);
        return true;
      }
    } catch (e) { /* fallback text */ }
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(plain);
        return true;
      }
    } catch (e) { /* fallback */ }
    return false;
  }

  function dispatchSyntheticPaste(targetEl, plain, html) {
    if (!targetEl) return false;
    try {
      const dt = new DataTransfer();
      dt.setData('text/plain', plain);
      if (html) dt.setData('text/html', html);
      const ev = new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt });
      targetEl.focus();
      const dispatched = targetEl.dispatchEvent(ev);
      if (ev.defaultPrevented) return true;
      try {
        if (targetEl.ownerDocument && targetEl.ownerDocument.execCommand('paste')) return true;
      } catch (e) { /* ignorato */ }
      return dispatched;
    } catch (e) {
      return false;
    }
  }

  function triggerDocsCommand(target, cmd, key) {
    if (!target) return;
    try {
      target.iframe.focus();
      target.el.focus();
      if (cmd) {
        try { target.doc.execCommand(cmd); } catch (e) { /* fallback key */ }
      }
      if (key) {
        const isMac = /mac/i.test(navigator.platform || '');
        const opts = { key, code: 'Key' + key.toUpperCase(), keyCode: key.toUpperCase().charCodeAt(0),
                       ctrlKey: !isMac, metaKey: isMac, bubbles: true, cancelable: true };
        target.el.dispatchEvent(new KeyboardEvent('keydown', opts));
        target.el.dispatchEvent(new KeyboardEvent('keyup', opts));
      }
    } catch (e) { /* ignorato */ }
  }

  async function anonymizeHtmlPreservingFormat(html, anonymizeBatch) {
    const parser = new DOMParser();
    const doc = parser.parseFromString(html, 'text/html');
    const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT, null);
    const nodes = [];
    let n;
    while ((n = walker.nextNode())) {
      if (n.nodeValue && n.nodeValue.trim().length > 0) nodes.push(n);
    }
    if (!nodes.length) return { html, plain: doc.body.innerText || '', masked: 0, mapping: {}, entities: [] };
    const resp = await anonymizeBatch(nodes.map((nd) => nd.nodeValue), 'gdocs');
    if (!resp.ok) return { error: resp.error, status: resp.status };
    nodes.forEach((nd, idx) => {
      if (resp.results[idx] && typeof resp.results[idx].anonymized === 'string') {
        nd.nodeValue = resp.results[idx].anonymized;
      }
    });
    return {
      html: doc.body.innerHTML,
      plain: doc.body.textContent || '',
      masked: resp.totalMasked,
      mapping: resp.mapping,
      entities: resp.entities,
      enforcedPa: resp.enforcedPa,
    };
  }

  async function anonymizeGoogleDocs({ selectionOnly, anonymizeBatch }) {
    const target = getDocsEventTarget();
    const prevClip = await readClipboardBoth();
    let captured = { html: '', plain: '' };

    // 1. In Google Docs (Canvas) il testo dell'editor passa dal docs-texteventtarget-iframe
    if (target) {
      const editorSurface = document.querySelector('.kix-appview-editor');
      if (editorSurface && !selectionOnly) {
        try { editorSurface.click(); } catch (e) { /* ok */ }
        await sleep(60);
      }
      if (!selectionOnly) {
        triggerDocsCommand(target, 'selectAll', 'a');
        await sleep(140);
      }
      triggerDocsCommand(target, 'copy', 'c');
      await sleep(180);
      captured = await readClipboardBoth();
    }

    // 2. Fallback: se la pagina espone nodi kix legacy o testo selezionato (es. anteprima/stampa/sola lettura)
    if (!captured.plain && !captured.html) {
      const sel = (window.getSelection && window.getSelection().toString()) || '';
      if (sel.trim()) {
        captured.plain = sel;
      } else {
        const legacyNodes = Array.from(document.querySelectorAll('.kix-lineview-content, .kix-wordhtmlgenerator-word-node'));
        if (legacyNodes.length) {
          captured.plain = legacyNodes.map((x) => x.textContent || '').join('\n').trim();
        }
      }
    }

    if (!captured.plain && !captured.html) {
      return {
        ok: false,
        needsManualCopy: true,
        error: 'Seleziona il testo in Google Docs (o premi Ctrl+A e Ctrl+C) e clicca di nuovo «Anonimizza tutto»: Google Docs su Canvas richiede l’accesso agli appunti per leggere il testo.',
      };
    }

    let out;
    if (captured.html && captured.html.trim()) {
      out = await anonymizeHtmlPreservingFormat(captured.html, anonymizeBatch);
    } else {
      const resp = await anonymizeBatch([captured.plain], 'gdocs');
      if (!resp.ok) return { ok: false, error: resp.error };
      out = {
        html: '',
        plain: (resp.results[0] && resp.results[0].anonymized) || captured.plain,
        masked: resp.totalMasked,
        mapping: resp.mapping,
        entities: resp.entities,
        enforcedPa: resp.enforcedPa,
      };
    }
    if (out.error) return { ok: false, error: out.error };

    // Scrive negli appunti e prova incolla diretto nell'editor Google Docs
    await writeClipboardBoth(out.plain, out.html);
    let pasted = false;
    if (target) {
      pasted = dispatchSyntheticPaste(target.el, out.plain, out.html);
      await sleep(100);
    }
    return {
      ok: true,
      app: 'gdocs',
      pasted,
      masked: out.masked,
      mapping: out.mapping,
      entities: out.entities,
      enforcedPa: out.enforcedPa,
      previewText: out.plain,
      originalText: captured.plain,
      originalHtml: captured.html,
      prevClip,
      note: pasted
        ? 'Google Docs anonimizzato preservando la formattazione (Ctrl+Z per annullare).'
        : 'Testo anonimizzato pronto negli appunti: premi Ctrl+V nel documento Google Docs per applicarlo.',
    };
  }

  async function anonymizeGoogleSheets({ selectionOnly, anonymizeBatch }) {
    const formulaInput = document.querySelector('#t-formula-bar-input .cell-input, .cell-input[contenteditable="true"]');
    const target = getDocsEventTarget();

    // Se l'utente sta modificando una singola cella nella barra della formula e chiede solo selezione
    if (selectionOnly && formulaInput && formulaInput.textContent && formulaInput.textContent.trim()) {
      const raw = formulaInput.textContent;
      if (raw.trim().startsWith('=')) {
        return { ok: true, app: 'gsheets', masked: 0, mapping: {}, entities: [], note: 'Formula Excel/Sheets preservata intatta.' };
      }
      const resp = await anonymizeBatch([raw], 'gsheets');
      if (!resp.ok) return { ok: false, error: resp.error };
      const anon = (resp.results[0] && resp.results[0].anonymized) || raw;
      formulaInput.textContent = anon;
      formulaInput.dispatchEvent(new InputEvent('input', { bubbles: true }));
      return { ok: true, app: 'gsheets', pasted: true, masked: resp.totalMasked, mapping: resp.mapping,
               entities: resp.entities, enforcedPa: resp.enforcedPa, previewText: anon };
    }

    if (target) {
      if (!selectionOnly) {
        triggerDocsCommand(target, 'selectAll', 'a');
        await sleep(140);
      }
      triggerDocsCommand(target, 'copy', 'c');
      await sleep(180);
    }
    const captured = await readClipboardBoth();
    const rawTsv = captured.plain || '';
    if (!rawTsv.trim()) {
      return {
        ok: false,
        needsManualCopy: true,
        error: 'Seleziona le celle in Google Sheets (o premi Ctrl+A e Ctrl+C) e clicca di nuovo «Anonimizza tutto».',
      };
    }

    // Parsa TSV riga x colonna preservando formule (=...) e celle vuote/numeriche corte
    const rows = rawTsv.split(/\r?\n/).map((line) => line.split('\t'));
    const slots = [];
    const texts = [];
    rows.forEach((cols, rIdx) => {
      cols.forEach((cell, cIdx) => {
        const trimmed = cell.trim();
        if (!trimmed || trimmed.startsWith('=')) return;
        slots.push([rIdx, cIdx]);
        texts.push(cell);
      });
    });

    if (!texts.length) {
      return { ok: true, app: 'gsheets', pasted: false, masked: 0, mapping: {}, entities: [],
               note: 'Nessun dato testuale da anonimizzare (le formule =... sono state preservate).' };
    }

    const resp = await anonymizeBatch(texts, 'gsheets');
    if (!resp.ok) return { ok: false, error: resp.error };
    slots.forEach(([rIdx, cIdx], idx) => {
      if (resp.results[idx] && typeof resp.results[idx].anonymized === 'string') {
        rows[rIdx][cIdx] = resp.results[idx].anonymized;
      }
    });
    const anonTsv = rows.map((cols) => cols.join('\t')).join('\n');
    await writeClipboardBoth(anonTsv, '');
    let pasted = false;
    if (target) {
      pasted = dispatchSyntheticPaste(target.el, anonTsv, '');
      await sleep(100);
    }
    return {
      ok: true,
      app: 'gsheets',
      pasted,
      masked: resp.totalMasked,
      mapping: resp.mapping,
      entities: resp.entities,
      enforcedPa: resp.enforcedPa,
      previewText: anonTsv,
      note: pasted
        ? 'Foglio Google Sheets anonimizzato (formule =... preservate; Ctrl+Z per annullare).'
        : 'Tabella anonimizzata pronta negli appunti (formule preservate): premi Ctrl+V in Google Sheets per applicarla.',
    };
  }

  async function anonymizeGoogleSlides({ selectionOnly, anonymizeBatch, recordDomChange }) {
    // 1. Se una casella di testo e' attiva in modifica, usa il canale editor Docs/Slides
    const target = getDocsEventTarget();
    if (selectionOnly && target) {
      triggerDocsCommand(target, 'copy', 'c');
      await sleep(150);
      const cap = await readClipboardBoth();
      if (cap.plain && cap.plain.trim()) {
        const resp = await anonymizeBatch([cap.plain], 'gslides');
        if (!resp.ok) return { ok: false, error: resp.error };
        const anon = (resp.results[0] && resp.results[0].anonymized) || cap.plain;
        await writeClipboardBoth(anon, '');
        const pasted = dispatchSyntheticPaste(target.el, anon, '');
        return { ok: true, app: 'gslides', pasted, masked: resp.totalMasked, mapping: resp.mapping,
                 entities: resp.entities, enforcedPa: resp.enforcedPa, previewText: anon };
      }
    }

    // 2. Raccoglie testi SVG della slide visibile + note del relatore
    const svgNodes = Array.from(document.querySelectorAll(
      '.punch-viewer-svgpage-svgcontainer text, .sketchy-text-content-text, .punch-viewer-speakernotes-text-body-scrollable [contenteditable], .punch-viewer-speakernotes-text-body-scrollable span'
    )).filter((node) => node.textContent && node.textContent.trim().length > 0 && !node.children.length);

    if (svgNodes.length) {
      const originals = svgNodes.map((n) => n.textContent);
      const resp = await anonymizeBatch(originals, 'gslides');
      if (!resp.ok) return { ok: false, error: resp.error };
      svgNodes.forEach((node, idx) => {
        const anon = resp.results[idx] && resp.results[idx].anonymized;
        if (typeof anon === 'string' && anon !== originals[idx]) {
          recordDomChange(node, 'textContent', originals[idx]);
          node.textContent = anon;
        }
      });
      return {
        ok: true,
        app: 'gslides',
        pasted: true,
        masked: resp.totalMasked,
        mapping: resp.mapping,
        entities: resp.entities,
        enforcedPa: resp.enforcedPa,
        note: 'Slide visibile e note del relatore anonimizzate (usa «Ripristina» per tornare all’originale).',
      };
    }

    // 3. Fallback clipboard della casella selezionata
    if (target) {
      triggerDocsCommand(target, 'selectAll', 'a');
      await sleep(120);
      triggerDocsCommand(target, 'copy', 'c');
      await sleep(160);
      const cap = await readClipboardBoth();
      if (cap.plain && cap.plain.trim()) {
        const resp = await anonymizeBatch([cap.plain], 'gslides');
        if (!resp.ok) return { ok: false, error: resp.error };
        const anon = (resp.results[0] && resp.results[0].anonymized) || cap.plain;
        await writeClipboardBoth(anon, '');
        const pasted = dispatchSyntheticPaste(target.el, anon, '');
        return { ok: true, app: 'gslides', pasted, masked: resp.totalMasked, mapping: resp.mapping,
                 entities: resp.entities, enforcedPa: resp.enforcedPa, previewText: anon };
      }
    }

    return {
      ok: false,
      needsManualCopy: true,
      error: 'Clicca dentro una casella di testo della slide (o visualizza la slide) e riprova.',
    };
  }

  window.GermanoGoogleSuite = {
    detectWorkspaceApp,
    anonymizeGoogleDocs,
    anonymizeGoogleSheets,
    anonymizeGoogleSlides,
    writeClipboardBoth,
  };
})();
