/* Germano AI 2.00 — Popup dell'estensione Chrome con pulsante «Anonimizza tutto» e rotellina categorie. */
'use strict';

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
const ESSENTIAL_KEYS = new Set([
  'censor_person', 'censor_cf_iva', 'censor_email', 'censor_phone',
  'censor_address', 'censor_account', 'censor_plates_docs', 'censor_secret',
]);

const $ = (id) => document.getElementById(id);
let serverInfo = null;
let prefs = { options: {}, customUrl: '', showFloating: undefined, lang: 'it' };
let lastPreviewText = '';

function bg(msg) {
  return new Promise((resolve) => chrome.runtime.sendMessage(msg, (r) => resolve(r || { ok: false })));
}

async function activeTab() {
  const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
  return tabs && tabs[0];
}

async function sendToTab(msg) {
  const tab = await activeTab();
  if (!tab || !tab.id) return { ok: false, error: 'Nessuna scheda attiva.' };
  return new Promise((resolve) => {
    chrome.tabs.sendMessage(tab.id, msg, (r) => {
      if (chrome.runtime.lastError) {
        resolve({ ok: false, error: 'Questa pagina interna del browser non supporta l’estensione.' });
      } else {
        resolve(r || { ok: false, error: 'Nessuna risposta dalla pagina.' });
      }
    });
  });
}

function showError(msg) {
  $('errBox').hidden = !msg;
  $('errBox').textContent = msg || '';
}

function showResult(title, meta, previewText = '') {
  lastPreviewText = previewText || '';
  $('resultBox').hidden = !title;
  $('resultTitle').textContent = title || '';
  $('resultMeta').textContent = meta || '';
  $('resultActions').hidden = !lastPreviewText;
}

function effectiveCategories() {
  if (serverInfo && Array.isArray(serverInfo.categories) && serverInfo.categories.length) {
    return serverInfo.categories.map((c) => ({ key: c.key, label: c.label_it || c.label || c.key, enabled: c.enabled }));
  }
  return DEFAULT_CATEGORIES.map((c) => ({ ...c, enabled: true }));
}

function renderCategories() {
  const locked = Boolean(serverInfo && serverInfo.locked);
  $('lockBanner').hidden = !locked;
  $('presetRow').hidden = locked;
  const list = $('catList');
  list.innerHTML = '';
  const cats = effectiveCategories();
  cats.forEach((cat) => {
    const lbl = document.createElement('label');
    lbl.className = 'cat-item' + (locked ? ' disabled' : '');
    const inp = document.createElement('input');
    inp.type = 'checkbox';
    inp.dataset.catKey = cat.key;
    const savedVal = prefs.options && Object.prototype.hasOwnProperty.call(prefs.options, cat.key)
      ? Boolean(prefs.options[cat.key])
      : Boolean(cat.enabled !== false);
    inp.checked = locked ? true : savedVal;
    inp.disabled = locked;
    const sp = document.createElement('span');
    sp.textContent = cat.label;
    lbl.append(inp, sp);
    list.append(lbl);
  });
  $('customLabels').value = (prefs.options && prefs.options.custom_pii_labels) || (serverInfo && serverInfo.custom_pii_labels) || '';
  $('customLabels').disabled = locked;
  $('chkFloating').checked = prefs.showFloating !== false;
  $('customUrl').value = prefs.customUrl || '';
}

function gatherOptions() {
  const locked = Boolean(serverInfo && serverInfo.locked);
  if (locked) return {};
  const opts = {};
  document.querySelectorAll('#catList input[data-cat-key]').forEach((inp) => {
    opts[inp.dataset.catKey] = Boolean(inp.checked);
  });
  opts.custom_pii_labels = ($('customLabels').value || '').trim();
  return opts;
}

async function refreshStatus() {
  const pr = await bg({ type: 'GERMANO_GET_PREFS' });
  prefs = Object.assign({ options: {}, customUrl: '', showFloating: undefined, lang: 'it' }, (pr && pr.prefs) || {});
  const infoRes = await bg({ type: 'GERMANO_INFO', lang: prefs.lang || 'it' });
  if (infoRes && infoRes.ok && infoRes.data) {
    serverInfo = infoRes.data;
    const eng = serverInfo.engine || {};
    const dot = $('statusDot');
    dot.className = 'dot ' + (eng.ready ? 'ok' : eng.running ? 'warn' : 'warn');
    const where = serverInfo.edition === 'client' ? 'Client' : 'Locale';
    $('statusText').textContent = eng.ready
      ? `Connesso (${where}) · v${serverInfo.version || '2.00'}`
      : eng.running ? `Motore in avvio (${where})…` : `Connesso (${where}) · avvio automatico`;
    const pill = $('profilePill');
    pill.hidden = !serverInfo.profile;
    pill.textContent = serverInfo.profile === 'PA' ? '🔒 PA' : (serverInfo.profile || '');
    $('btnAnonAll').disabled = false;
    $('btnAnonSel').disabled = false;
    showError('');
  } else {
    serverInfo = null;
    $('statusDot').className = 'dot err';
    $('statusText').textContent = 'Germano AI non attivo';
    $('profilePill').hidden = true;
    showError((infoRes && infoRes.data && (infoRes.data.message || infoRes.data.error))
      || 'Apri Germano AI (Suite o Client) su questo computer per anonimizzare.');
  }
  renderCategories();

  const ctx = await sendToTab({ type: 'GERMANO_PAGE_CONTEXT' });
  if (ctx && ctx.ok && ctx.app) {
    $('ctxIcon').textContent = ctx.app.icon || '🌐';
    $('ctxName').textContent = ctx.app.name || 'Scheda attiva';
    $('btnRestore').disabled = !ctx.canRestore;
  }
}

async function runAction(selectionOnly) {
  showError('');
  showResult('', '');
  const btn = selectionOnly ? $('btnAnonSel') : $('btnAnonAll');
  const oldLabel = selectionOnly ? btn.textContent : $('btnAnonAllLabel').textContent;
  $('btnAnonAll').disabled = true;
  $('btnAnonSel').disabled = true;
  if (selectionOnly) btn.textContent = '⏳ Analisi…';
  else $('btnAnonAllLabel').textContent = 'Analisi in corso…';

  try {
    const opts = gatherOptions();
    const res = await sendToTab({
      type: 'GERMANO_RUN_PAGE',
      selectionOnly,
      options: opts,
      lang: prefs.lang || 'it',
    });
    if (!res || !res.ok) {
      showError((res && res.error) || 'Anonimizzazione non riuscita.');
    } else {
      const n = Number(res.masked || 0);
      const title = n === 1 ? '✅ 1 dato personale oscurato' : `✅ ${n} dati personali oscurati`;
      const meta = res.note || (res.enforcedPa ? 'Applicato il profilo PA del server.' : 'Completato 100% offline.');
      showResult(title, meta, res.previewText || '');
      const ctx = await sendToTab({ type: 'GERMANO_PAGE_CONTEXT' });
      $('btnRestore').disabled = !(ctx && ctx.canRestore);
    }
  } finally {
    $('btnAnonAll').disabled = false;
    $('btnAnonSel').disabled = false;
    if (selectionOnly) btn.textContent = oldLabel;
    else $('btnAnonAllLabel').textContent = oldLabel;
  }
}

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

$('btnSavePrefs').addEventListener('click', async () => {
  prefs.options = gatherOptions();
  prefs.showFloating = $('chkFloating').checked;
  prefs.customUrl = ($('customUrl').value || '').trim();
  await bg({ type: 'GERMANO_SET_PREFS', prefs });
  await sendToTab({ type: 'GERMANO_REFRESH_FLOATING' });
  $('saveMsg').textContent = '✅ Salvate';
  await refreshStatus();
});

$('btnAnonAll').addEventListener('click', () => runAction(false));
$('btnAnonSel').addEventListener('click', () => runAction(true));
$('btnRestore').addEventListener('click', async () => {
  const res = await sendToTab({ type: 'GERMANO_RESTORE_PAGE' });
  if (res && res.ok) {
    showResult('↩️ Contenuto ripristinato', `Ripristinati ${res.restored || 0} elementi nella scheda.`);
    $('btnRestore').disabled = true;
  }
});
$('btnCopyPreview').addEventListener('click', async () => {
  if (!lastPreviewText) return;
  await navigator.clipboard.writeText(lastPreviewText).catch(() => {});
  $('btnCopyPreview').textContent = '✅ Copiato';
  setTimeout(() => { $('btnCopyPreview').textContent = '📋 Copia testo anonimizzato'; }, 2000);
});

refreshStatus();
