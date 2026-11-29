/* Germano AI 2.00 — Motore Office Add-in unificato per Microsoft Word, Excel e PowerPoint.
   Comunica 100% in locale con lo stesso server Germano AI (Suite o Client) che serve questo taskpane. */
'use strict';

(function () {
  const PREFS_KEY = 'germano_office_addon_prefs_v2';
  const CHUNK_SIZE = 150;
  const ESSENTIAL_KEYS = new Set([
    'censor_person', 'censor_cf_iva', 'censor_email', 'censor_phone',
    'censor_address', 'censor_account', 'censor_plates_docs', 'censor_secret',
  ]);
  const DEFAULT_CATEGORIES = [
    { key: 'censor_person', label: 'Nomi e cognomi' },
    { key: 'censor_cf_iva', label: 'CF e P.IVA' },
    { key: 'censor_email', label: 'Email' },
    { key: 'censor_phone', label: 'Telefoni' },
    { key: 'censor_address', label: 'Indirizzi e luoghi' },
    { key: 'censor_account', label: 'IBAN e conti' },
    { key: 'censor_plates_docs', label: 'Targhe e documenti' },
    { key: 'censor_date', label: 'Date e nascita' },
    { key: 'censor_org', label: 'Aziende ed enti' },
    { key: 'censor_secret', label: 'Password e segreti' },
    { key: 'censor_medical', label: 'Dati sanitari' },
    { key: 'censor_medicine', label: 'Farmaci' },
    { key: 'censor_legal', label: 'Dati giudiziari' },
    { key: 'censor_financial', label: 'Importi economici' },
    { key: 'censor_cadastre', label: 'Dati catastali' },
    { key: 'censor_url', label: 'URL e indirizzi IP' },
    { key: 'censor_profession', label: 'Professioni' },
    { key: 'censor_civil_status', label: 'Stato civile' },
    { key: 'censor_custom', label: 'Categorie personalizzate' },
  ];

  const $ = (id) => document.getElementById(id);
  const urlHost = (new URLSearchParams(window.location.search).get('host') || '').toLowerCase();
  let hostApp = ['word', 'excel', 'powerpoint'].includes(urlHost) ? urlHost : 'word';
  let serverInfo = null;
  let lastMapping = {};

  function loadPrefs() {
    try {
      return JSON.parse(localStorage.getItem(PREFS_KEY) || '{}') || {};
    } catch (e) {
      return {};
    }
  }

  function savePrefs(p) {
    try {
      localStorage.setItem(PREFS_KEY, JSON.stringify(p || {}));
    } catch (e) { /* ignorato */ }
  }

  function apiBase() {
    return window.location.origin;
  }

  async function apiCall(path, { method = 'GET', body = null } = {}) {
    const headers = {
      'X-Germano-Addon': hostApp,
      'X-Germano-Lang': 'it',
    };
    if (body !== null) headers['Content-Type'] = 'application/json';
    const resp = await fetch(apiBase() + path, {
      method,
      headers,
      body: body !== null ? JSON.stringify(body) : undefined,
      cache: 'no-store',
    });
    const data = await resp.json().catch(() => ({}));
    return { ok: resp.ok, status: resp.status, data };
  }

  async function anonymizeBatch(texts, options) {
    const results = [];
    const mapping = {};
    let totalMasked = 0;
    let enforcedPa = false;
    for (let i = 0; i < texts.length; i += CHUNK_SIZE) {
      const slice = texts.slice(i, i + CHUNK_SIZE);
      const r = await apiCall('/api/addons/v1/anonymize', {
        method: 'POST',
        body: { texts: slice, options: options || {}, source: hostApp, auto_start: true },
      });
      if (!r.ok) {
        throw new Error((r.data && (r.data.message || r.data.error)) || `Errore Germano AI (HTTP ${r.status}).`);
      }
      const d = r.data || {};
      (d.results || []).forEach((x) => results.push(x));
      Object.assign(mapping, d.mapping || {});
      totalMasked += Number(d.total_masked || 0);
      if (d.enforced_pa) enforcedPa = true;
    }
    Object.assign(lastMapping, mapping);
    return { results, mapping, totalMasked, enforcedPa };
  }

  // ------------------------------------------------------------------ WORD
  async function runWord(selectionOnly, options) {
    if (typeof Word === 'undefined' || !Word.run) {
      throw new Error('API di Microsoft Word non disponibile in questo contesto.');
    }
    return Word.run(async (context) => {
      const targets = [];
      if (selectionOnly) {
        const sel = context.document.getSelection();
        sel.load('text');
        await context.sync();
        if (!sel.text || !sel.text.trim()) throw new Error('Seleziona prima un testo nel documento Word.');
        const res = await anonymizeBatch([sel.text], options);
        const anon = (res.results[0] && res.results[0].anonymized) || sel.text;
        if (anon !== sel.text) {
          sel.insertText(anon, Word.InsertLocation.replace);
          await context.sync();
        }
        return { masked: res.totalMasked, enforcedPa: res.enforcedPa, detail: 'Selezione Word anonimizzata.' };
      }

      // Paragrafi del corpo + tabelle + intestazioni + pie' di pagina
      const bodyPars = context.document.body.paragraphs;
      bodyPars.load('items/text');
      const sections = context.document.sections;
      sections.load('items');
      await context.sync();

      bodyPars.items.forEach((p) => {
        if (p.text && p.text.trim()) targets.push(p);
      });

      const hfLists = [];
      sections.items.forEach((sec) => {
        try {
          const h = sec.getHeader('Primary').paragraphs;
          const f = sec.getFooter('Primary').paragraphs;
          h.load('items/text');
          f.load('items/text');
          hfLists.push(h, f);
        } catch (e) { /* sezione senza header/footer */ }
      });
      if (hfLists.length) {
        await context.sync();
        hfLists.forEach((lst) => {
          (lst.items || []).forEach((p) => {
            if (p.text && p.text.trim()) targets.push(p);
          });
        });
      }

      if (!targets.length) return { masked: 0, detail: 'Documento Word vuoto.' };
      const res = await anonymizeBatch(targets.map((p) => p.text), options);
      let replaced = 0;

      // Sostituzione mirata per singola entita' (preserva stili/grassetti nel paragrafo); fallback sostituzione paragrafo
      for (let i = 0; i < targets.length; i += 1) {
        const item = res.results[i];
        const par = targets[i];
        if (!item || item.anonymized === par.text) continue;
        const ents = (item.entities || []).filter((e) => e.word && e.label && e.word !== e.label);
        if (ents.length && par.search) {
          const seen = new Set();
          for (const ent of ents) {
            const k = ent.word + '\0' + ent.label;
            if (seen.has(k)) continue;
            seen.add(k);
            const found = par.search(ent.word, { matchCase: true, matchWholeWord: false });
            found.load('items');
            await context.sync();
            (found.items || []).forEach((rng) => rng.insertText(ent.label, Word.InsertLocation.replace));
          }
          replaced += 1;
        } else {
          par.insertText(item.anonymized, Word.InsertLocation.replace);
          replaced += 1;
        }
      }
      await context.sync();
      return {
        masked: res.totalMasked,
        enforcedPa: res.enforcedPa,
        detail: `Elaborati ${targets.length} paragrafi (${replaced} modificati).`,
      };
    });
  }

  async function restoreWord() {
    if (typeof Word === 'undefined' || !Word.run) return 0;
    const entries = Object.entries(lastMapping);
    if (!entries.length) return 0;
    return Word.run(async (context) => {
      let count = 0;
      for (const [tag, orig] of entries) {
        const found = context.document.body.search(tag, { matchCase: false });
        found.load('items');
        await context.sync();
        (found.items || []).forEach((rng) => {
          rng.insertText(orig, Word.InsertLocation.replace);
          count += 1;
        });
      }
      await context.sync();
      return count;
    });
  }

  // ------------------------------------------------------------------ EXCEL
  async function runExcel(selectionOnly, options, allSheets) {
    if (typeof Excel === 'undefined' || !Excel.run) {
      throw new Error('API di Microsoft Excel non disponibile in questo contesto.');
    }
    return Excel.run(async (context) => {
      const ranges = [];
      if (selectionOnly) {
        ranges.push(context.workbook.getSelectedRange());
      } else if (allSheets) {
        const sheets = context.workbook.worksheets;
        sheets.load('items/name');
        await context.sync();
        sheets.items.forEach((ws) => {
          const ur = ws.getUsedRangeOrNullObject(true);
          ranges.push(ur);
        });
      } else {
        ranges.push(context.workbook.worksheets.getActiveWorksheet().getUsedRangeOrNullObject(true));
      }

      ranges.forEach((r) => {
        r.load(['isNullObject', 'values', 'formulas']);
      });
      await context.sync();

      const slots = []; // { rangeIdx, r, c }
      const texts = [];
      const activeRanges = [];
      ranges.forEach((rng) => {
        if (rng.isNullObject || !Array.isArray(rng.values)) return;
        const idx = activeRanges.length;
        activeRanges.push({ rng, values: rng.values.map((row) => row.slice()), formulas: rng.formulas || [] });
        for (let r = 0; r < rng.values.length; r += 1) {
          const row = rng.values[r];
          const fRow = (rng.formulas && rng.formulas[r]) || [];
          for (let c = 0; c < row.length; c += 1) {
            const val = row[c];
            const form = fRow[c];
            // Preserva intatte tutte le formule Excel (=...) e celle vuote/booleane
            if (typeof form === 'string' && form.trim().startsWith('=')) continue;
            if (typeof val !== 'string' || !val.trim()) continue;
            slots.push({ idx, r, c });
            texts.push(val);
          }
        }
      });

      if (!texts.length) {
        return { masked: 0, detail: 'Nessuna cella testuale da anonimizzare (le formule sono state preservate).' };
      }

      const res = await anonymizeBatch(texts, options);
      let changed = 0;
      slots.forEach((s, i) => {
        const anon = res.results[i] && res.results[i].anonymized;
        if (typeof anon === 'string' && anon !== texts[i]) {
          activeRanges[s.idx].values[s.r][s.c] = anon;
          changed += 1;
        }
      });

      if (changed > 0) {
        activeRanges.forEach((ar) => {
          // Riscrive i valori senza sovrascrivere le formule originali
          const out = ar.values.map((row, r) => row.map((v, c) => {
            const f = ar.formulas[r] && ar.formulas[r][c];
            return (typeof f === 'string' && f.trim().startsWith('=')) ? f : v;
          }));
          ar.rng.values = out;
        });
        await context.sync();
      }
      return {
        masked: res.totalMasked,
        enforcedPa: res.enforcedPa,
        detail: `Analizzate ${texts.length} celle (${changed} modificate; formule =... preservate).`,
      };
    });
  }

  async function restoreExcel() {
    if (typeof Excel === 'undefined' || !Excel.run) return 0;
    if (!Object.keys(lastMapping).length) return 0;
    return Excel.run(async (context) => {
      const ws = context.workbook.worksheets.getActiveWorksheet();
      const ur = ws.getUsedRangeOrNullObject(true);
      ur.load(['isNullObject', 'values', 'formulas']);
      await context.sync();
      if (ur.isNullObject || !Array.isArray(ur.values)) return 0;
      const slots = [];
      const texts = [];
      for (let r = 0; r < ur.values.length; r += 1) {
        for (let c = 0; c < ur.values[r].length; c += 1) {
          const v = ur.values[r][c];
          const f = ur.formulas && ur.formulas[r] && ur.formulas[r][c];
          if (typeof f === 'string' && f.trim().startsWith('=')) continue;
          if (typeof v === 'string' && v.includes('[')) {
            slots.push([r, c]);
            texts.push(v);
          }
        }
      }
      if (!texts.length) return 0;
      const rr = await apiCall('/api/addons/v1/restore', { method: 'POST', body: { texts, mapping: lastMapping } });
      if (!rr.ok) return 0;
      const restoredTexts = (rr.data && rr.data.results) || [];
      const out = ur.values.map((row, r) => row.map((v, c) => {
        const f = ur.formulas && ur.formulas[r] && ur.formulas[r][c];
        return (typeof f === 'string' && f.trim().startsWith('=')) ? f : v;
      }));
      let count = 0;
      slots.forEach(([r, c], i) => {
        if (typeof restoredTexts[i] === 'string' && restoredTexts[i] !== texts[i]) {
          out[r][c] = restoredTexts[i];
          count += 1;
        }
      });
      if (count > 0) {
        ur.values = out;
        await context.sync();
      }
      return count;
    });
  }

  // ------------------------------------------------------------------ POWERPOINT
  function pptSelectedText(setVal) {
    return new Promise((resolve, reject) => {
      if (typeof Office === 'undefined' || !Office.context || !Office.context.document) {
        return reject(new Error('API di Microsoft PowerPoint non disponibile.'));
      }
      if (setVal === undefined) {
        Office.context.document.getSelectedDataAsync(Office.CoercionType.Text, (r) => {
          if (r.status === Office.AsyncResultStatus.Succeeded) resolve(String(r.value || ''));
          else reject(new Error((r.error && r.error.message) || 'Nessun testo selezionato.'));
        });
      } else {
        Office.context.document.setSelectedDataAsync(setVal, { coercionType: Office.CoercionType.Text }, (r) => {
          if (r.status === Office.AsyncResultStatus.Succeeded) resolve(true);
          else reject(new Error((r.error && r.error.message) || 'Impossibile aggiornare la selezione.'));
        });
      }
    });
  }

  async function runPowerPoint(selectionOnly, options) {
    if (selectionOnly || typeof PowerPoint === 'undefined' || !PowerPoint.run) {
      const sel = await pptSelectedText();
      if (!sel.trim()) throw new Error('Seleziona una casella di testo o un testo in PowerPoint.');
      const res = await anonymizeBatch([sel], options);
      const anon = (res.results[0] && res.results[0].anonymized) || sel;
      if (anon !== sel) await pptSelectedText(anon);
      return { masked: res.totalMasked, enforcedPa: res.enforcedPa, detail: 'Testo PowerPoint anonimizzato.' };
    }
    return PowerPoint.run(async (context) => {
      const slides = context.presentation.slides;
      slides.load('items');
      await context.sync();
      const shapeLists = [];
      slides.items.forEach((sl) => {
        sl.shapes.load('items');
        shapeLists.push(sl.shapes);
      });
      await context.sync();

      const ranges = [];
      shapeLists.forEach((shList) => {
        (shList.items || []).forEach((sh) => {
          try {
            if (sh.textFrame && sh.textFrame.textRange) {
              sh.textFrame.textRange.load('text');
              ranges.push(sh.textFrame.textRange);
            }
          } catch (e) { /* shape senza testo */ }
        });
      });
      await context.sync();

      const active = ranges.filter((r) => typeof r.text === 'string' && r.text.trim().length > 0);
      if (!active.length) return { masked: 0, detail: 'Nessun testo trovato nelle diapositive.' };
      const res = await anonymizeBatch(active.map((r) => r.text), options);
      let changed = 0;
      active.forEach((rng, i) => {
        const anon = res.results[i] && res.results[i].anonymized;
        if (typeof anon === 'string' && anon !== rng.text) {
          rng.text = anon;
          changed += 1;
        }
      });
      await context.sync();
      return {
        masked: res.totalMasked,
        enforcedPa: res.enforcedPa,
        detail: `Elaborate ${slides.items.length} diapositive (${changed} caselle modificate).`,
      };
    });
  }

  async function restorePowerPoint() {
    if (typeof PowerPoint === 'undefined' || !PowerPoint.run || !Object.keys(lastMapping).length) return 0;
    return PowerPoint.run(async (context) => {
      const slides = context.presentation.slides;
      slides.load('items');
      await context.sync();
      const shapeLists = [];
      slides.items.forEach((sl) => { sl.shapes.load('items'); shapeLists.push(sl.shapes); });
      await context.sync();
      const ranges = [];
      shapeLists.forEach((shList) => {
        (shList.items || []).forEach((sh) => {
          try {
            if (sh.textFrame && sh.textFrame.textRange) {
              sh.textFrame.textRange.load('text');
              ranges.push(sh.textFrame.textRange);
            }
          } catch (e) { /* shape senza testo */ }
        });
      });
      await context.sync();
      const active = ranges.filter((r) => typeof r.text === 'string' && r.text.includes('['));
      if (!active.length) return 0;
      const rr = await apiCall('/api/addons/v1/restore', {
        method: 'POST',
        body: { texts: active.map((r) => r.text), mapping: lastMapping },
      });
      if (!rr.ok) return 0;
      const restored = (rr.data && rr.data.results) || [];
      let count = 0;
      active.forEach((rng, i) => {
        if (typeof restored[i] === 'string' && restored[i] !== rng.text) {
          rng.text = restored[i];
          count += 1;
        }
      });
      await context.sync();
      return count;
    });
  }

  // ------------------------------------------------------------------ UI TASKPANE
  function showError(msg) {
    if (!$('errBox')) return;
    $('errBox').hidden = !msg;
    $('errBox').textContent = msg || '';
  }

  function showResult(title, meta) {
    if (!$('resultBox')) return;
    $('resultBox').hidden = !title;
    $('resultTitle').textContent = title || '';
    $('resultMeta').textContent = meta || '';
  }

  function renderCategories() {
    const list = $('catList');
    if (!list) return;
    const prefs = loadPrefs();
    const locked = Boolean(serverInfo && serverInfo.locked);
    $('lockBanner').hidden = !locked;
    $('presetRow').hidden = locked;
    list.innerHTML = '';
    const cats = (serverInfo && Array.isArray(serverInfo.categories) && serverInfo.categories.length)
      ? serverInfo.categories.map((c) => ({ key: c.key, label: c.label_it || c.label || c.key, enabled: c.enabled }))
      : DEFAULT_CATEGORIES.map((c) => ({ ...c, enabled: true }));
    cats.forEach((cat) => {
      const lbl = document.createElement('label');
      lbl.className = 'cat-item' + (locked ? ' disabled' : '');
      const inp = document.createElement('input');
      inp.type = 'checkbox';
      inp.dataset.catKey = cat.key;
      const saved = prefs.options && Object.prototype.hasOwnProperty.call(prefs.options, cat.key)
        ? Boolean(prefs.options[cat.key])
        : Boolean(cat.enabled !== false);
      inp.checked = locked ? true : saved;
      inp.disabled = locked;
      const sp = document.createElement('span');
      sp.textContent = cat.label;
      lbl.append(inp, sp);
      list.append(lbl);
    });
    $('customLabels').value = (prefs.options && prefs.options.custom_pii_labels) || (serverInfo && serverInfo.custom_pii_labels) || '';
    $('customLabels').disabled = locked;
    if ($('excelAllSheetsRow')) {
      $('excelAllSheetsRow').hidden = hostApp !== 'excel';
      $('chkAllSheets').checked = Boolean(prefs.allSheets);
    }
  }

  function gatherOptions() {
    if (serverInfo && serverInfo.locked) return {};
    const list = $('catList');
    if (!list) return (loadPrefs().options) || {};
    const opts = {};
    list.querySelectorAll('input[data-cat-key]').forEach((inp) => {
      opts[inp.dataset.catKey] = Boolean(inp.checked);
    });
    if ($('customLabels')) opts.custom_pii_labels = ($('customLabels').value || '').trim();
    return opts;
  }

  async function refreshStatus() {
    const meta = {
      word: { icon: '📘', name: 'Microsoft Word', hint: 'Anonimizza paragrafi, tabelle, intestazioni e piè di pagina del documento Word 100% offline.' },
      excel: { icon: '📗', name: 'Microsoft Excel', hint: 'Anonimizza le celle testuali preservando tutte le formule (=...) 100% offline.' },
      powerpoint: { icon: '📙', name: 'Microsoft PowerPoint', hint: 'Anonimizza il testo di tutte le diapositive della presentazione 100% offline.' },
    }[hostApp] || { icon: '📄', name: 'Microsoft Office', hint: '' };
    if ($('hostIcon')) $('hostIcon').textContent = meta.icon;
    if ($('hostName')) $('hostName').textContent = meta.name;
    if ($('subHint') && meta.hint) $('subHint').textContent = meta.hint;

    try {
      const r = await apiCall('/api/addons/v1/info');
      if (r.ok && r.data) {
        serverInfo = r.data;
        const eng = serverInfo.engine || {};
        if ($('statusDot')) $('statusDot').className = 'dot ' + (eng.ready ? 'ok' : 'warn');
        if ($('statusText')) {
          $('statusText').textContent = eng.ready
            ? `Connesso · v${serverInfo.version || '2.00'}`
            : 'Connesso · avvio automatico motore';
        }
        if ($('profilePill')) {
          $('profilePill').hidden = !serverInfo.profile;
          $('profilePill').textContent = serverInfo.profile === 'PA' ? '🔒 PA' : (serverInfo.profile || '');
        }
        showError('');
      } else {
        throw new Error((r.data && (r.data.message || r.data.error)) || 'Germano AI non raggiungibile.');
      }
    } catch (e) {
      serverInfo = null;
      if ($('statusDot')) $('statusDot').className = 'dot err';
      if ($('statusText')) $('statusText').textContent = 'Germano AI non attivo';
      showError(e.message || 'Apri Germano AI su questo computer.');
    }
    renderCategories();
  }

  async function execute(selectionOnly) {
    showError('');
    showResult('', '');
    const opts = gatherOptions();
    const allSheets = Boolean(($('chkAllSheets') && $('chkAllSheets').checked) || loadPrefs().allSheets);
    if ($('btnAnonAll')) $('btnAnonAll').disabled = true;
    if ($('btnAnonSel')) $('btnAnonSel').disabled = true;
    if ($('btnAnonAllLabel') && !selectionOnly) $('btnAnonAllLabel').textContent = 'Analisi in corso…';
    try {
      let out;
      if (hostApp === 'word') out = await runWord(selectionOnly, opts);
      else if (hostApp === 'excel') out = await runExcel(selectionOnly, opts, allSheets);
      else out = await runPowerPoint(selectionOnly, opts);
      const n = Number(out.masked || 0);
      showResult(n === 1 ? '✅ 1 dato personale oscurato' : `✅ ${n} dati personali oscurati`, out.detail || '');
      if ($('btnRestore')) $('btnRestore').disabled = Object.keys(lastMapping).length === 0;
      return out;
    } catch (e) {
      showError(e.message || String(e));
      throw e;
    } finally {
      if ($('btnAnonAll')) $('btnAnonAll').disabled = false;
      if ($('btnAnonSel')) $('btnAnonSel').disabled = false;
      if ($('btnAnonAllLabel')) $('btnAnonAllLabel').textContent = 'Anonimizza tutto';
    }
  }

  function wireUi() {
    if (!$('btnAnonAll')) return;
    $('btnGear').addEventListener('click', () => {
      const open = $('settingsView').hidden;
      $('settingsView').hidden = !open;
      $('mainView').hidden = open;
      $('btnGear').classList.toggle('active', open);
      $('saveMsg').textContent = '';
    });
    $('btnBack').addEventListener('click', () => {
      $('settingsView').hidden = true;
      $('mainView').hidden = false;
      $('btnGear').classList.remove('active');
    });
    $('btnCatAll').addEventListener('click', () => {
      document.querySelectorAll('#catList input[data-cat-key]').forEach((i) => { if (!i.disabled) i.checked = true; });
    });
    $('btnCatEssential').addEventListener('click', () => {
      document.querySelectorAll('#catList input[data-cat-key]').forEach((i) => {
        if (!i.disabled) i.checked = ESSENTIAL_KEYS.has(i.dataset.catKey);
      });
    });
    $('btnCatNone').addEventListener('click', () => {
      document.querySelectorAll('#catList input[data-cat-key]').forEach((i) => { if (!i.disabled) i.checked = false; });
    });
    $('btnSavePrefs').addEventListener('click', () => {
      savePrefs({ options: gatherOptions(), allSheets: Boolean($('chkAllSheets') && $('chkAllSheets').checked) });
      $('saveMsg').textContent = '✅ Salvate';
    });
    $('btnAnonAll').addEventListener('click', () => execute(false).catch(() => {}));
    $('btnAnonSel').addEventListener('click', () => execute(true).catch(() => {}));
    $('btnRestore').addEventListener('click', async () => {
      showError('');
      try {
        let count = 0;
        if (hostApp === 'word') count = await restoreWord();
        else if (hostApp === 'excel') count = await restoreExcel();
        else count = await restorePowerPoint();
        showResult('↩️ Ripristino completato', `Ripristinati ${count} elementi nel documento.`);
        lastMapping = {};
        $('btnRestore').disabled = true;
      } catch (e) {
        showError(e.message || String(e));
      }
    });
  }

  function boot(info) {
    if (info && info.host) {
      const h = String(info.host).toLowerCase();
      if (h.includes('word')) hostApp = 'word';
      else if (h.includes('excel')) hostApp = 'excel';
      else if (h.includes('powerpoint')) hostApp = 'powerpoint';
    }
    wireUi();
    refreshStatus();
  }

  window.GermanoOfficeAddon = {
    runQuickAll: () => execute(false),
    execute,
  };

  if (typeof Office !== 'undefined' && Office.onReady) {
    Office.onReady(boot);
  } else {
    document.addEventListener('DOMContentLoaded', () => boot({}));
  }
})();
