"""germano.web.bp_system - stato, controllo del motore, assistente di configurazione delle AI.

Generato da server.py (2.00) senza modificarne la logica: le sezioni del file unico sono diventate moduli,
nello stesso ordine. Ogni modulo riceve tutti i nomi del precedente; i riferimenti a nomi definiti piu' avanti
vengono collegati da germano/web/__init__.py dopo il caricamento. Stato riassegnabile: oggetto LIVE (state.py)."""
from .bp_pages import *  # noqa: F401,F403

# ------------------------------------------------------------------------------------------------
# Stato, impostazioni, controllo motore
# ------------------------------------------------------------------------------------------------
def _is_document(root, name):
    """File di lavoro da contare e mostrare: esclusi i temporanei di Germano e i file di sistema che il motore
    ignora (Thumbs.db, desktop.ini, file nascosti), altrimenti risulterebbero «in attesa» per sempre."""
    return not name.startswith(common.TMP_PREFIX) and not common.is_ignored_file(os.path.join(root, name))


def _count(folder):
    n = dirs = size = 0
    for root, ds, files in os.walk(folder):
        dirs += len(ds)
        for f in files:
            if not _is_document(root, f):
                continue
            n += 1
            try:
                size += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return n, dirs, size


@app.route("/api/status")
def api_status():
    running = is_daemon_running()
    if running and os.path.exists(common.STOP_FLAG):
        state = "shutting_down"
    elif running:
        state = "running" if daemon_ready() else "loading_models"
    else:
        common.remove_quietly(common.STOP_FLAG)
        state = "stopped"
    err = None
    if not running:
        le = common.read_json(common.LAST_ERROR_FILE, None)
        if isinstance(le, dict) and le.get("message"):
            state = "error"
            err = le["message"]

    def stats():
        p, pf, pb = _count(common.INPUT_DIR)
        return {
            "pending": p, "pending_folders": pf, "pending_bytes": pb,
            "processed": _count(common.PROCESSED_DIR)[0], "outputs": _count(common.OUTPUT_DIR)[0],
            "failed": _count(common.FAILED_DIR)[0], "extracted": _count(common.EXTRACTED_DIR)[0],
            "vault_count": vault_reader.count(),
        }
    st = cached("stats", 1.5, stats)
    try:
        mem = psutil.virtual_memory()
        system = {"cpu_percent": round(psutil.cpu_percent(interval=None), 1), "ram_percent": round(mem.percent, 1),
                  "ram_used_gb": round(mem.used / 1024 ** 3, 1), "ram_total_gb": round(mem.total / 1024 ** 3, 1)}
    except Exception:
        system = {"cpu_percent": 0, "ram_percent": 0, "ram_used_gb": 0, "ram_total_gb": 0}
    progress = common.read_json(common.STATUS_FILE, {}) if running else {}
    cfg = common.load_config()
    eff = common.effective_operating_mode(cfg)
    mode_info = {"effective": eff, "label": MODE_LABELS.get(eff, eff), "server": LIVE.LAN_MODE,
                 "client": common.mode_flags(eff)[1], "forced_by": common.mode_forced_by()}
    if not _remote_is_local():
        # Dalla LAN (endpoint aperto anche senza login) mai esporre progress.current (nomi file locali), errori con
        # percorsi DATA_DIR, contatori Vault o risorse di sistema del server.
        return jsonify({
            "version": APP_VERSION, "running": running, "status": state, "mode": mode_info,
        })
    return jsonify({
        "version": APP_VERSION, "running": running, "status": state, "error": err,
        "stats": st, "system": system, "progress": progress or {},
        "engine": daemon_state().get("engine") if running else None,
        "profile": cfg.get("compliance_mode"), "locked": bool(cfg.get("lock_settings")),
        "update": UPDATER.snapshot(),
        "mode": mode_info,
    })


@app.route("/api/ai/detect")
def api_ai_detect():
    """Elenco delle AI/CLI installate su questo computer. Solo file system e porte locali (nessun processo
    avviato, nessuna rete; per i modelli locali in ascolto anche l'elenco dei modelli installati): il risultato e' in
    cache per AI_DETECT_TTL secondi (rilevamento automatico dalle pagine), con ?refresh=1 si forza una nuova scansione."""
    from germano import ai_detect
    if request.args.get("refresh") in ("1", "true", "yes"):
        _cache.pop("ai_detect", None)
    data = cached("ai_detect", AI_DETECT_TTL, ai_detect.detect)
    if not _remote_is_local():
        # dalla rete solo nomi e versioni: i percorsi rivelerebbero il nome utente di Windows del server
        data = {**data, "tools": [{k: v for k, v in t.items() if k != "path"} for t in data["tools"]]}
    return jsonify(data)


# ------------------------------------------------------------------------------------------------
# Assistente di configurazione delle AI (0.91, turno 28): installa e configura le AI di QUESTO computer (Antigravity
# CLI, chiavi gia' configurate per altri strumenti, Ollama, LM Studio, Jan). Solo da questo computer: le rotte non
# sono tra quelle aperte alla rete (_guard risponde 403) e ognuna lo ricontrolla; azioni a ricette fisse.
# ------------------------------------------------------------------------------------------------
def _assist_local_only():
    if not _remote_is_local():
        return jsonify({"status": "error", "message": _L(
            "L'assistente di configurazione si usa solo sul computer dove gira Germano.",
            "The configuration assistant can only be used on the computer running Germano.")}), 403
    return None


@app.route("/api/ai/assist")
def api_ai_assist():
    refused = _assist_local_only()
    if refused:
        return refused
    aid = (request.args.get("id") or "").strip()[:60]
    try:
        if aid:
            return jsonify({"status": "success", "item": gassist.describe(aid, _lang())})
        return jsonify({"status": "success", "items": gassist.overview(_lang()),
                        "jobs": [j.view() for j in gassist.running_jobs()]})
    except gassist.AssistError as e:
        return jsonify({"status": "error", "message": str(e)}), 404


@app.route("/api/ai/assist/run", methods=["POST"])
def api_ai_assist_run():
    refused = _assist_local_only() or _admin_locked()
    if refused:
        return refused
    data = request.get_json(silent=True) or {}
    try:
        job = gassist.start(data.get("action"), data.get("param"), _lang())
    except gassist.AssistError as e:
        return jsonify({"status": "error", "message": str(e)}), e.status
    return jsonify({"status": "success", "job": job.view()}), 202


@app.route("/api/ai/assist/jobs/<jid>")
def api_ai_assist_job(jid):
    refused = _assist_local_only()
    if refused:
        return refused
    job = gassist.job(jid)
    if not job:
        return jsonify({"status": "error", "message": _L("Operazione non trovata.", "Operation not found.")}), 404
    try:
        since = max(0, int(request.args.get("since") or 0))
    except ValueError:
        since = 0
    return jsonify({"status": "success", "job": job.view(since)})


@app.route("/api/ai/assist/jobs/<jid>/cancel", methods=["POST"])
def api_ai_assist_cancel(jid):
    refused = _assist_local_only()
    if refused:
        return refused
    job = gassist.cancel_job(jid)
    if not job:
        return jsonify({"status": "error", "message": _L("Operazione non trovata.", "Operation not found.")}), 404
    return jsonify({"status": "success", "job": job.view()})


def _server_info():
    """Metadati del server per il rilevamento (UDP e /api/discovery). Mai token o credenziali, mai dati personali."""
    cfg = common.load_config()
    eng = (daemon_state().get("engine") or {}) if is_daemon_running() else {}
    engine_mode = eng.get("mode") or "local"
    auth_on = _auth_enabled(cfg)
    return {
        "service": "germano-server",
        "version": APP_VERSION,
        "port": PORT,
        "name": (cfg.get("server_name") or MACHINE_NAME),
        "instance_id": cfg.get("instance_id") or "",
        "operating_mode": common.effective_operating_mode(cfg),
        "lan": LIVE.LAN_MODE,
        "auth_required": auth_on,     # gestione utenti attiva: dalla rete servono utente e password
        "token_required": auth_on,    # compatibilita' con i client 0.52 (il token ora e' la sessione dell'utente)
        "remote": "/remote",          # Remote Control nel browser
        "profile": cfg.get("compliance_mode"),
        "options_locked": common.options_locked(cfg),
        "engine_ready": daemon_ready(),
        "engine_mode": engine_mode,
        # un server che delega a sua volta il calcolo non offre il proprio motore (niente catene)
        "engine_shared": bool(LIVE.LAN_MODE and engine_mode != "remote"),
        "device": eng.get("device") if engine_mode != "remote" else None,
    }


@app.route("/api/discovery")
def api_discovery():
    return jsonify(_server_info())


__all__ = [_n for _n in dir() if not _n.startswith("__")]
