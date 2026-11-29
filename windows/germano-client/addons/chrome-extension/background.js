/* Germano AI 2.00 — Chrome Extension background service worker.
   Instrada tutte le richieste verso Germano AI Suite (127.0.0.1:8181) o Germano Client (127.0.0.1:8360)
   100% in locale, aggirando le CSP delle pagine web (Google Workspace, Gmail, portali PA) senza inviare nulla al cloud. */
'use strict';

const DEFAULT_ENDPOINTS = ['http://127.0.0.1:8181', 'http://127.0.0.1:8360'];
let bundledEndpoint = null;

async function loadBundledEndpoint() {
  if (bundledEndpoint !== null) return bundledEndpoint;
  try {
    const url = chrome.runtime.getURL('germano_endpoint.json');
    const r = await fetch(url);
    if (r.ok) {
      bundledEndpoint = await r.json();
      return bundledEndpoint;
    }
  } catch (e) { /* opzionale */ }
  bundledEndpoint = {};
  return bundledEndpoint;
}

async function getStoredPrefs() {
  const data = await chrome.storage.local.get(['germano_prefs']);
  return (data && data.germano_prefs) || {};
}

async function candidateBases() {
  const prefs = await getStoredPrefs();
  const bundled = await loadBundledEndpoint();
  const out = [];
  const push = (u) => {
    const clean = String(u || '').trim().replace(/\/+$/, '');
    if (clean && /^https?:\/\/(?:127\.0\.0\.1|localhost)(?::\d{1,5})?$/i.test(clean) && !out.includes(clean)) {
      out.push(clean);
    }
  };
  if (prefs.customUrl) push(prefs.customUrl);
  if (bundled.primary_url) push(bundled.primary_url);
  if (bundled.fallback_url) push(bundled.fallback_url);
  DEFAULT_ENDPOINTS.forEach(push);
  return out;
}

async function germanoRequest(path, { method = 'GET', body = null, lang = 'it', timeoutMs = 120000 } = {}) {
  const bases = await candidateBases();
  let lastError = 'Germano AI non raggiungibile. Apri Germano AI (Suite o Client) su questo computer.';
  for (const base of bases) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    try {
      const headers = {
        'X-Germano-Addon': 'chrome',
        'X-Germano-Lang': lang === 'en' ? 'en' : 'it',
      };
      if (body !== null) headers['Content-Type'] = 'application/json';
      const resp = await fetch(base + path, {
        method,
        headers,
        body: body !== null ? JSON.stringify(body) : undefined,
        signal: ctrl.signal,
        cache: 'no-store',
      });
      clearTimeout(timer);
      const data = await resp.json().catch(() => ({}));
      if (resp.ok || resp.status === 503 || resp.status === 401 || resp.status === 403 || resp.status === 400) {
        return { ok: resp.ok, status: resp.status, base, data };
      }
      lastError = (data && (data.message || data.error)) || `HTTP ${resp.status}`;
    } catch (e) {
      clearTimeout(timer);
      lastError = e && e.name === 'AbortError'
        ? 'Tempo scaduto in attesa del motore Germano AI.'
        : 'Germano AI non raggiungibile su ' + base;
    }
  }
  return { ok: false, status: 0, base: '', data: { status: 'error', error: lastError, message: lastError } };
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (!msg || typeof msg !== 'object') return false;
  if (msg.type === 'GERMANO_INFO') {
    germanoRequest('/api/addons/v1/info', { method: 'GET', lang: msg.lang || 'it', timeoutMs: 8000 })
      .then(sendResponse);
    return true;
  }
  if (msg.type === 'GERMANO_ANONYMIZE') {
    germanoRequest('/api/addons/v1/anonymize', {
      method: 'POST',
      lang: msg.lang || 'it',
      timeoutMs: 180000,
      body: {
        texts: msg.texts || [],
        options: msg.options || {},
        source: msg.source || 'chrome',
        auto_start: msg.autoStart !== false,
      },
    }).then(sendResponse);
    return true;
  }
  if (msg.type === 'GERMANO_RESTORE') {
    germanoRequest('/api/addons/v1/restore', {
      method: 'POST',
      lang: msg.lang || 'it',
      timeoutMs: 30000,
      body: {
        texts: msg.texts || [],
        mapping: msg.mapping || {},
      },
    }).then(sendResponse);
    return true;
  }
  if (msg.type === 'GERMANO_GET_PREFS') {
    getStoredPrefs().then((prefs) => sendResponse({ ok: true, prefs }));
    return true;
  }
  if (msg.type === 'GERMANO_SET_PREFS') {
    chrome.storage.local.set({ germano_prefs: msg.prefs || {} }).then(() => sendResponse({ ok: true }));
    return true;
  }
  return false;
});
