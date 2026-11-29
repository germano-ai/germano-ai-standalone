"""germano.web.bp_addons - Estensione Google Chrome (Google Workspace + Web) e plugin Microsoft Office (Word, Excel, PowerPoint).

Fornisce:
- API /api/addons/v1/{info, anonymize, restore} usate dall'estensione Chrome (100% locale via background service worker)
  e dai taskpane Microsoft Word/Excel/PowerPoint (via listener HTTPS loopback 127.0.0.1:<porta+3>).
- Rotte di gestione locale (/api/addons/{status, apply, open-folder, trust-cert}) usate nel primo popup di
  configurazione e nelle Impostazioni interne di Germano.
- Asset statici Office (/addons/office/<file>) serviti sul listener HTTPS loopback richiesto da Microsoft Office.
"""
import ssl

from .bp_proxy import *  # noqa: F401,F403
from germano import addons_manager as gaddons  # noqa: E402

_ADDON_MAX_TEXTS = 500
_ADDON_MAX_TOTAL_CHARS = 4_000_000
_OFFICE_ALLOWED_EXT = frozenset((".html", ".js", ".css", ".png", ".xml", ".json", ".svg", ".ico"))
_OFFICE_HTTPS_LOCK = threading.RLock()

# Le 19 categorie configurabili nella rotellina (ordine chiaro e bilingue IT/EN)
_ADDON_CATEGORIES = (
    ("censor_person", "Nomi e cognomi", "Names & surnames"),
    ("censor_cf_iva", "CF e P.IVA", "Tax ID & VAT"),
    ("censor_email", "Email", "Emails"),
    ("censor_phone", "Telefoni", "Phone numbers"),
    ("censor_address", "Indirizzi e luoghi", "Addresses & places"),
    ("censor_account", "IBAN e conti", "IBAN & accounts"),
    ("censor_plates_docs", "Targhe e documenti", "Plates & IDs"),
    ("censor_date", "Date e nascita", "Dates & birthdates"),
    ("censor_org", "Aziende ed enti", "Companies & orgs"),
    ("censor_secret", "Password e segreti", "Passwords & secrets"),
    ("censor_medical", "Dati sanitari", "Health data"),
    ("censor_medicine", "Farmaci", "Medications"),
    ("censor_legal", "Dati giudiziari", "Legal data"),
    ("censor_financial", "Importi economici", "Financial figures"),
    ("censor_cadastre", "Dati catastali", "Cadastral data"),
    ("censor_url", "URL e indirizzi IP", "URLs & IP addresses"),
    ("censor_profession", "Professioni", "Professions"),
    ("censor_civil_status", "Stato civile", "Civil status"),
    ("censor_custom", "Categorie personalizzate", "Custom categories"),
)


def _addons_categories_payload(cfg):
    return [
        {
            "key": key,
            "label_it": it_lbl,
            "label_en": en_lbl,
            "label": en_lbl if _lang() == "en" else it_lbl,
            "enabled": bool(cfg.get(key, True)),
        }
        for key, it_lbl, en_lbl in _ADDON_CATEGORIES
    ]


def _stop_office_https_server():
    with _OFFICE_HTTPS_LOCK:
        srv = LIVE.OFFICE_HTTPS_SERVER
        LIVE.OFFICE_HTTPS_SERVER = None
        LIVE.OFFICE_HTTPS_PORT = 0
        if srv is not None:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass


def _sync_office_https_server():
    """Avvia o arresta a caldo il listener HTTPS loopback (127.0.0.1:<PORT+3>) richiesto da Microsoft Office."""
    with _OFFICE_HTTPS_LOCK:
        st = gaddons.get_status(edition="suite", program_dir=BASE_DIR, http_port=PORT)
        if not st.get("any_office_installed"):
            _stop_office_https_server()
            return False
        https_port = int(st["office_https_port"])
        if LIVE.OFFICE_HTTPS_SERVER is not None and LIVE.OFFICE_HTTPS_PORT == https_port:
            return True
        _stop_office_https_server()
        cert_path, key_path = gaddons.office_tls_paths(edition="suite")
        if not (os.path.isfile(cert_path) and os.path.isfile(key_path)):
            ok, cert_path, key_path, _note = gaddons._ensure_office_tls(st["addons_root"], trust=False)
            if not ok:
                common.log("Plugin Office: certificato TLS locale non disponibile, listener HTTPS non avviato.")
                return False
        try:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(certfile=cert_path, keyfile=key_path)
            srv = gsecurity.BoundedThreadedWSGIServer("127.0.0.1", https_port, app, slots=_CONN_SLOTS, ssl_context=ctx)
        except Exception as e:
            common.log(f"Plugin Office: impossibile avviare il listener HTTPS su 127.0.0.1:{https_port} ({e}).")
            return False
        threading.Thread(target=srv.serve_forever, name="germano-office-https", daemon=True).start()
        LIVE.OFFICE_HTTPS_SERVER = srv
        LIVE.OFFICE_HTTPS_PORT = https_port
        common.log(f"Plugin Office: listener HTTPS locale attivo su https://127.0.0.1:{https_port}/addons/office/")
        return True


def _addons_local_only():
    if not _remote_is_local():
        return jsonify({"status": "error", "message": _L("Operazione disponibile solo su questo computer.",
                                                         "Operation available only on this computer.")}), 403
    return None


@app.route("/api/addons/v1/<path:_sub>", methods=["OPTIONS"])
def api_addons_v1_preflight(_sub):
    return Response(status=204)


@app.route("/api/addons/v1/info", methods=["GET", "OPTIONS"])
def api_addons_v1_info():
    if request.method == "OPTIONS":
        return Response(status=204)
    cfg = common.load_config()
    running = is_daemon_running()
    ready = daemon_ready()
    state = "running" if ready else ("loading_models" if running else "stopped")
    return jsonify({
        "status": "success",
        "version": APP_VERSION,
        "edition": "suite",
        "profile": str(cfg.get("compliance_mode") or "PA"),
        "locked": bool(common.options_locked(cfg)),
        "engine": {"ready": ready, "running": running, "state": state},
        "categories": _addons_categories_payload(cfg),
        "custom_pii_labels": str(cfg.get("custom_pii_labels") or ""),
    })


@app.route("/api/addons/v1/anonymize", methods=["POST", "OPTIONS"])
def api_addons_v1_anonymize():
    if request.method == "OPTIONS":
        return Response(status=204)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"status": "error", "message": _L("Corpo JSON non valido.", "Invalid JSON body.")}), 400
    texts = data.get("texts")
    if not isinstance(texts, list):
        return jsonify({"status": "error", "message": _L("Campo 'texts' mancante o non valido.",
                                                         "Missing or invalid 'texts' field.")}), 400
    if not texts:
        cfg = common.load_config()
        return jsonify({"status": "success", "results": [], "total_masked": 0, "mapping": {},
                        "enforced_pa": bool(common.options_locked(cfg)),
                        "profile": str(cfg.get("compliance_mode") or "PA")})
    if len(texts) > _ADDON_MAX_TEXTS:
        return jsonify({"status": "error", "message": _L(f"Troppi blocchi in una richiesta (massimo {_ADDON_MAX_TEXTS}).",
                                                         f"Too many blocks in one request (max {_ADDON_MAX_TEXTS}).")}), 400
    clean = [t if isinstance(t, str) else str(t or "") for t in texts]
    if sum(len(t) for t in clean) > _ADDON_MAX_TOTAL_CHARS:
        return jsonify({"status": "error", "message": _L("Contenuto troppo grande per una singola richiesta.",
                                                         "Content too large for a single request.")}), 413

    cfg = common.load_config()
    locked = bool(common.options_locked(cfg))
    raw_opts = data.get("options") if isinstance(data.get("options"), dict) else {}
    enforced_pa = False
    eff_opts = None
    if locked:
        # Profilo PA o lock_settings: impone sempre la policy del server senza bloccare il pulsante «Anonimizza tutto»
        enforced_pa = True
        eff_opts = None
    elif raw_opts:
        eff_opts = common.validate_options(raw_opts, cfg)
        if isinstance(raw_opts.get("custom_pii_labels"), str):
            eff_opts["custom_pii_labels"] = common._validate_value(
                "custom_pii_labels", raw_opts["custom_pii_labels"], cfg.get("custom_pii_labels", "")
            )

    if not daemon_ready():
        auto_start = bool(data.get("auto_start", True))
        if auto_start and not INTEGRATION_BACKEND.ensure_engine(wait_s=90):
            return jsonify({"status": "error", "code": "engine_not_ready", "message": _L(
                "Motore Germano AI non pronto: avvialo dalla Dashboard e riprova.",
                "Germano AI engine is not ready: start it from the Dashboard and try again.")}), 503
        if not auto_start and not daemon_ready():
            return jsonify({"status": "error", "code": "engine_not_ready", "message": _L(
                "Motore Germano AI spento.", "Germano AI engine is stopped.")}), 503

    try:
        r = daemon_call("/internal/anonymize_texts",
                        {"texts": clean, "options": eff_opts, "batch_context": True},
                        timeout=600)
    except Exception:
        return jsonify({"status": "error", "code": "engine_not_ready", "message": _L(
            "Motore Germano AI non raggiungibile.", "Germano AI engine unreachable.")}), 503
    if r.status_code != 200:
        return jsonify({"status": "error", "message": _daemon_error(r)}), (503 if r.status_code == 503 else 502)

    raw_results = (r.json() or {}).get("results") or []
    out_results = []
    all_extracted = []
    for item in raw_results:
        ext = item.get("extracted_data") or []
        all_extracted.extend(ext)
        entities = [
            {"word": str(e.get("word") or ""), "label": str(e.get("label") or ""), "entity": str(e.get("entity") or "")}
            for e in ext if e.get("word") and e.get("label")
        ]
        out_results.append({"anonymized": str(item.get("anonymized") or ""), "entities": entities})

    mapping = _entity_map(all_extracted)
    if all_extracted:
        try:
            src = str(data.get("source") or "addon")[:24]
            gsessionlog.write(all_extracted, f"addon:{src}")
        except Exception:
            pass

    return jsonify({
        "status": "success",
        "results": out_results,
        "total_masked": len(all_extracted),
        "mapping": mapping,
        "enforced_pa": enforced_pa,
        "profile": str(cfg.get("compliance_mode") or "PA"),
    })


@app.route("/api/addons/v1/restore", methods=["POST", "OPTIONS"])
def api_addons_v1_restore():
    """Ripristina i testi usando ESCLUSIVAMENTE la mappa della sessione inviata dal plugin (mai il Vault globale)."""
    if request.method == "OPTIONS":
        return Response(status=204)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"status": "error", "message": _L("Corpo JSON non valido.", "Invalid JSON body.")}), 400
    texts = data.get("texts")
    raw_map = data.get("mapping")
    if not isinstance(texts, list) or not isinstance(raw_map, dict):
        return jsonify({"status": "error", "message": _L("Parametri 'texts' e 'mapping' richiesti.",
                                                         "Parameters 'texts' and 'mapping' required.")}), 400
    if len(texts) > _ADDON_MAX_TEXTS:
        return jsonify({"status": "error", "message": _L("Troppi elementi da ripristinare.",
                                                         "Too many items to restore.")}), 400
    tag_map = {}
    for k, v in raw_map.items():
        nk = normalize_tag(str(k or ""))
        if nk and isinstance(v, str) and v:
            tag_map[nk] = v
    restored = []
    for t in texts:
        s = t if isinstance(t, str) else str(t or "")
        out, _warn = _restore_answer(s, tag_map)
        restored.append(out)
    return jsonify({"status": "success", "results": restored})


# --- Gestione estensioni e plugin (Dashboard: primo popup + Impostazioni, solo locale) ---
@app.route("/api/addons/status", methods=["GET"])
def api_addons_status():
    refused = _addons_local_only()
    if refused:
        return refused
    st = gaddons.get_status(edition="suite", program_dir=BASE_DIR, http_port=PORT)
    st["office_https_running"] = LIVE.OFFICE_HTTPS_SERVER is not None
    st["status"] = "success"
    return jsonify(st)


@app.route("/api/addons/apply", methods=["POST"])
def api_addons_apply():
    refused = _addons_local_only()
    if refused:
        return refused
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"status": "error", "message": _L("Richiesta JSON non valida.", "Invalid JSON request.")}), 400
    sel = {k: bool(data[k]) for k in gaddons.ADDON_KEYS if k in data}
    res = gaddons.apply_selection(sel, edition="suite", program_dir=BASE_DIR, http_port=PORT)
    https_running = _sync_office_https_server()
    res["office_https_running"] = https_running
    res["status"] = "success" if res.get("ok") else "error"
    common.log("Estensioni/plugin aggiornati: " + ", ".join(
        f"{k}={'on' if res['items'][k]['installed'] else 'off'}" for k in gaddons.ADDON_KEYS
    ))
    return jsonify(res), (200 if res.get("ok") else 500)


@app.route("/api/addons/open-folder", methods=["POST"])
def api_addons_open_folder():
    refused = _addons_local_only()
    if refused:
        return refused
    data = request.get_json(silent=True) or {}
    target = "chrome" if str(data.get("target") or "chrome").lower() == "chrome" else "office"
    ok, info = gaddons.open_folder(target, edition="suite")
    return jsonify({"status": "success" if ok else "error", "path": info if ok else "",
                    "message": "" if ok else info}), (200 if ok else 404)


@app.route("/api/addons/trust-cert", methods=["POST"])
def api_addons_trust_cert():
    refused = _addons_local_only()
    if refused:
        return refused
    res = gaddons.trust_office_certificate(edition="suite")
    return jsonify({"status": "success" if res.get("ok") else "error", **res}), (200 if res.get("ok") else 500)


# --- Asset del taskpane Microsoft Office (serviti sul listener HTTPS loopback) ---
@app.route("/addons/office/<path:filename>", methods=["GET"])
def addons_office_asset(filename):
    refused = _addons_local_only()
    if refused:
        return refused
    clean = str(filename or "").replace("\\", "/").lstrip("/")
    if not clean or ".." in clean.split("/") or "/" in clean:
        return Response("Not found", status=404)
    ext = os.path.splitext(clean)[1].lower()
    if ext not in _OFFICE_ALLOWED_EXT:
        return Response("Forbidden", status=403)
    src_dir = os.path.join(BASE_DIR, "addons", "office")
    full = os.path.realpath(os.path.join(src_dir, clean))
    try:
        if os.path.commonpath([full, os.path.realpath(src_dir)]) != os.path.realpath(src_dir):
            return Response("Forbidden", status=403)
    except ValueError:
        return Response("Forbidden", status=403)
    if not os.path.isfile(full):
        return Response("Not found", status=404)
    if clean.startswith("manifest-") and ext == ".xml":
        https_port = gaddons.office_https_port(edition="suite", http_port=PORT)
        xml = gaddons._render_office_manifest(open(full, "r", encoding="utf-8").read(),
                                              f"https://127.0.0.1:{https_port}/addons/office")
        return Response(xml, mimetype="application/xml")
    return send_file(full)


__all__ = [_n for _n in dir() if not _n.startswith("__")]
