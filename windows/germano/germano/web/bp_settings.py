"""germano.web.bp_settings - modalita' operativa, impostazioni, registri, Vault, aggiornamenti.

Generato da server.py (2.00) senza modificarne la logica: le sezioni del file unico sono diventate moduli,
nello stesso ordine. Ogni modulo riceve tutti i nomi del precedente; i riferimenti a nomi definiti piu' avanti
vengono collegati da germano/web/__init__.py dopo il caricamento. Stato riassegnabile: oggetto LIVE (state.py)."""
from .bp_engine import *  # noqa: F401,F403

# ------------------------------------------------------------------------------------------------
# Modalita' operativa (solo da questo computer)
# ------------------------------------------------------------------------------------------------
def _mode_state():
    from germano import discovery as gdiscovery
    cfg = common.load_config()
    eff = common.effective_operating_mode(cfg)
    srv, cli = common.mode_flags(eff)
    running = is_daemon_running()
    return {
        "saved": cfg.get("operating_mode") or "standalone",
        "effective": eff,
        "label": MODE_LABELS.get(eff, eff),
        "forced_by": common.mode_forced_by(),
        "first_run_done": bool(cfg.get("first_run_done")),
        "locked": bool(cfg.get("lock_settings")),
        "enable_tooltips": cfg.get("enable_tooltips", True),
        "enable_assistant": cfg.get("enable_assistant", True),
        "server": {
            "enabled": srv, "listening": LIVE.LAN_MODE, "host": LAN_HOST, "port": PORT,
            "ips": gdiscovery.local_ipv4_addresses() if srv else [],
            "discovery": LIVE.DISCOVERY is not None, "discovery_port": DISCOVERY_PORT,
            "share_ai_tools": bool(cfg.get("share_ai_tools")),
            "auth_enabled": _auth_enabled(cfg), "users": len(common.load_users()),
            "network_warnings": _network_warnings(),
        },
        "client": {
            "enabled": cli, "remote_server": cfg.get("remote_server") or "",
            "token_set": bool(cfg.get("remote_token")), "remote_user": cfg.get("remote_user") or "",
            "fallback_local": bool(cfg.get("client_fallback_local", True)),
        },
        "engine_running": running,
        "engine_ready": daemon_ready(),
        "engine": daemon_state().get("engine") if running else None,
    }


@app.route("/api/mode", methods=["GET", "POST"])
def api_mode():
    if request.method == "GET":
        return jsonify(_mode_state())
    data = request.get_json(silent=True) or {}
    cfg = common.load_config()
    mode = str(data.get("operating_mode") or "").strip().lower()
    if mode not in common.OPERATING_MODES:
        return jsonify({"status": "error", "message": _L("Modalita' operativa non valida.",
                                                         "Invalid operating mode.")}), 400
    updates = {"first_run_done": True}
    for pref in ("enable_tooltips", "enable_assistant"):   # preferenze dell'interfaccia (unlocked)
        if pref in data:
            updates[pref] = data[pref]
    if cfg.get("lock_settings") and (
            mode != (cfg.get("operating_mode") or "standalone")
            or any(k in data for k in ("remote_server", "remote_token", "remote_user", "remote_password",
                                       "remote_logout", "client_fallback_local", "share_ai_tools"))):
        common.save_config(updates)   # le preferenze dell'interfaccia restano modificabili
        return jsonify({"status": "locked", "message": _L("Modalita' operativa e rete bloccate dall'amministratore "
                                                          "(lock_settings in config.json).",
                                                          "Operating mode and network locked by the administrator "
                                                          "(lock_settings in config.json)."), **_mode_state()}), 403
    updates["operating_mode"] = mode
    if "client_fallback_local" in data:
        updates["client_fallback_local"] = data["client_fallback_local"]
    if "share_ai_tools" in data:
        updates["share_ai_tools"] = data["share_ai_tools"]
    # Indirizzo e token del server remoto con le stesse regole di Germano Client: '192.168.1.10' diventa
    # http://192.168.1.10:8181 e il Base URL copiato dalla Dashboard del server (.../g/<token>/v1) porta con se'
    # il token. Un valore non valido viene segnalato, non scartato in silenzio.
    token = str(data.get("remote_token") or "").strip()
    if token and not common.TOKEN_RE.match(token):
        return jsonify({"status": "error", "message": _L(
            "Il token contiene caratteri non validi: copia esattamente quello mostrato dal server (lettere, cifre, - e _).",
            "The token contains invalid characters: copy exactly the one shown by the server (letters, digits, - and _).")}), 400
    if "remote_server" in data:
        raw = str(data.get("remote_server") or "").strip()
        if raw:
            try:
                base, url_token = common.parse_server_url(raw)
            except ValueError:
                shown = raw[:80]
                return jsonify({"status": "error", "message": _L(
                    f"Indirizzo del server non valido: «{shown}». Esempi: 192.168.1.10, 192.168.1.10:8181 oppure "
                    "http://192.168.1.10:8181 (vuoto = ricerca automatica in rete).",
                    f"Invalid server address: «{shown}». Examples: 192.168.1.10, 192.168.1.10:8181 or "
                    "http://192.168.1.10:8181 (empty = automatic search on the network).")}), 400
            updates["remote_server"] = base
            if url_token and not token:
                token = url_token
        else:
            updates["remote_server"] = ""
        if updates["remote_server"] != (cfg.get("remote_server") or "") or data.get("confirm_server"):
            # 2.00 (SIS-02): una nuova scelta dell'utente e' la conferma del server; quello fissato prima decade e
            # viene fissato quello che risponde al prossimo collegamento
            updates["remote_pin_id"] = ""
            updates["remote_pin_addr"] = ""
    if token:
        updates["remote_token"] = token
    # Server remoto con la gestione utenti attiva: si accede con utente e password, si conserva solo la sessione.
    r_user = str(data.get("remote_user") or "").strip()
    r_pass = str(data.get("remote_password") or "")
    if r_user and r_pass:
        base = updates.get("remote_server") or cfg.get("remote_server") or ""
        if not base:
            return jsonify({"status": "error", "message": _L(
                "Per accedere con utente e password indica l'indirizzo del server (non solo la ricerca automatica).",
                "To sign in with user name and password enter the server address (not just automatic discovery).")}), 400
        session, err = _remote_login(base, r_user, r_pass)
        if err:
            return jsonify({"status": "error", "message": err}), 400
        updates["remote_token"] = session or ""
        updates["remote_user"] = r_user if session else ""
    elif data.get("remote_logout"):
        updates["remote_token"] = ""
        updates["remote_user"] = ""
    prev_mode = common.effective_operating_mode(cfg)
    prev_remote = (cfg.get("remote_server"), cfg.get("remote_token"), cfg.get("client_fallback_local"))
    new_cfg, _err = save_settings(updates)   # modalita' e server remoto cambiano l'impronta: cache svuotate
    eff, notes = _apply_operating_mode()
    engine_action = _sync_engine(prev_mode, eff, prev_remote, new_cfg)
    if data.get("firewall") and LIVE.LAN_MODE and _remote_is_local():
        # 2.00 (INT-13): chi accende la parte Server dalla Dashboard chiede anche le due regole del firewall. In
        # background: la finestra dei permessi di Windows non trattiene la risposta.
        threading.Thread(target=_ensure_firewall_rules, name="germano-firewall", daemon=True).start()
    state = _mode_state()
    state.update(status="success", notes=notes, engine_action=engine_action)
    return jsonify(state)


def _remote_login(base, user, password):
    """Accesso a un Germano Server con la gestione utenti attiva (modalita' Client di questo computer).
    Restituisce (token_di_sessione | '' se il server non richiede l'accesso, messaggio_di_errore | None)."""
    try:
        r = _daemon_http.post(base.rstrip("/") + "/api/auth/login", timeout=20,
                              json={"username": user, "password": password, "client": True})
    except Exception as e:
        return None, _L(f"Germano Server {base} non raggiungibile: {e.__class__.__name__}.",
                        f"Germano Server {base} unreachable: {e.__class__.__name__}.")
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code == 200 and data.get("token"):
        return data["token"], None
    if r.status_code == 400 and data.get("code") == "auth_disabled":
        return "", None
    return None, str(data.get("error") or _L(f"Accesso non riuscito (HTTP {r.status_code}).",
                                             f"Sign-in failed (HTTP {r.status_code})."))[:300]


@app.route("/api/remote/servers")
def api_remote_servers():
    """Germano Server presenti sulla rete (ricerca UDP fatta da questo computer, esclusa questa installazione)."""
    from germano import discovery as gdiscovery
    cfg = common.load_config()
    try:
        found = gdiscovery.discover(timeout=1.5, port=DISCOVERY_PORT, broadcasts=gdiscovery.broadcast_addresses(),
                                    exclude_instance=cfg.get("instance_id") or None)
    except OSError as e:
        return jsonify({"servers": [], "error": str(e)})
    servers = [{
        "name": s.get("name"), "url": f"http://{s.get('ip')}:{s.get('port')}", "version": s.get("version"),
        "engine_ready": bool(s.get("engine_ready")), "engine_shared": bool(s.get("engine_shared")),
        "device": s.get("device"), "operating_mode": s.get("operating_mode"),
    } for s in found]
    return jsonify({"servers": servers})


# Rete e identita' si cambiano solo da /api/mode, che le applica dal vivo e in modo coerente. I token non tornano
# mai alla pagina con le impostazioni: quello per i client compare solo in /api/mode, con la parte Server attiva.
_MODE_ONLY_KEYS = ("operating_mode", "remote_server", "remote_token", "remote_user", "client_fallback_local",
                   "instance_id", "instance_host", "share_ai_tools", "auth_enabled", "users",
                   "integration_token", "remote_pin_id", "remote_pin_addr")
_SECRET_KEYS = ("remote_token", "users", "integration_token")


def _without_mode_keys(settings):
    if not isinstance(settings, dict):
        return settings
    return {k: v for k, v in settings.items() if k not in _MODE_ONLY_KEYS}


def _public_settings(cfg):
    return {k: v for k, v in cfg.items() if k not in _SECRET_KEYS}


def _policy_locked():
    """Profilo PA o impostazioni bloccate: le opzioni permissive dell'Harness non vengono nemmeno proposte."""
    return common.options_locked(common.load_config())


def _settings_rev(cfg):
    """Versione della configurazione (impronta breve di tutte le impostazioni non segrete): la pagina la rimanda al
    salvataggio e il server risponde 409 se nel frattempo un'altra finestra l'ha cambiata (SIS-04)."""
    blob = json.dumps(_public_settings(cfg), sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8", "replace")).hexdigest()[:16]


def save_settings(updates, admin=False):
    """Unico punto in cui il server salva le impostazioni: se il salvataggio cambia l'impronta delle impostazioni
    che influiscono sul risultato del motore, le cache dei testi e degli allegati gia' protetti (Proxy, Harness)
    vengono svuotate, cosi' nessun risultato calcolato con le impostazioni vecchie viene piu' servito (SIS-01)."""
    before = common.settings_signature(common.load_config())
    cfg, err = common.save_config(updates, admin=admin)
    if common.settings_signature(cfg) != before:
        gglass.clear_caches()
    return cfg, err


@app.route("/api/settings", methods=["GET", "POST"])
def api_settings():
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        updates = _without_mode_keys(data.get("settings", data))
        rev = data.get("rev") if isinstance(data.get("settings"), dict) else None
        if isinstance(rev, str) and rev:
            current = common.load_config()
            if rev != _settings_rev(current):
                return jsonify({"status": "conflict", "settings": _public_settings(current),
                                "rev": _settings_rev(current),
                                "message": _L("Le impostazioni sono state cambiate da un'altra finestra: ricaricale "
                                              "prima di salvare.",
                                              "The settings were changed from another window: reload them before "
                                              "saving.")}), 409
        cfg, err = save_settings(updates)
        resp = {"status": "success" if not err else "locked", "settings": _public_settings(cfg),
                "rev": _settings_rev(cfg)}
        if isinstance(updates, dict) and "custom_pii_labels" in updates:
            # MOT-10/MOT-11: nessuna etichetta scartata o tagliata in silenzio
            from germano import custom_labels
            _ok, rejected = custom_labels.validate(updates.get("custom_pii_labels"))
            resp["custom_labels_rejected"] = [{"label": lab, "reason": why} for lab, why in rejected]
            resp["custom_labels_max"] = custom_labels.MAX_LABELS
        if err:
            resp["message"] = _L(err, "Settings locked by the administrator (lock_settings): changes ignored.")
        return jsonify(resp)
    cfg = common.load_config()
    out = _public_settings(cfg)
    out["_rev"] = _settings_rev(cfg)
    return jsonify(out)


@app.route("/api/settings/schema", methods=["GET"])
def api_settings_schema():
    """Registro delle impostazioni (tipo, predefinito, limiti, effetti): le interfacce lo leggono da qui."""
    from germano import custom_labels
    return jsonify({"settings": [s for s in common.settings_schema() if s["key"] not in _SECRET_KEYS],
                    "custom_labels": {"max": custom_labels.MAX_LABELS, "max_chars": custom_labels.MAX_LABEL_CHARS,
                                      "field_max_chars": custom_labels.MAX_FIELD_CHARS}})


@app.route("/api/start", methods=["POST"])
def api_start():
    # 2.00 (SIS-04): l'avvio del motore non salva piu' le impostazioni eventualmente allegate alla richiesta (una
    # pagina rimasta indietro, o caricata a meta', sovrascriveva config.json al primo «Avvia motore»).
    common.remove_quietly(common.STOP_FLAG)
    started = start_daemon()
    return jsonify({"status": "success", "message": _L("Motore avviato", "Engine started") if started
                    else _L("Motore gia' in esecuzione", "Engine already running")})


@app.route("/api/stop", methods=["POST"])
@app.route("/api/stop_daemon", methods=["POST"])
def api_stop():
    stop_daemon()
    return jsonify({"status": "success", "message": _L("Motore fermato", "Engine stopped")})


@app.route("/api/check_update", methods=["GET"])
def api_check_update():
    """Compatibilità: nessuna richiesta di rete qui, solo lo stato del controllo in background."""
    snap = UPDATER.snapshot()
    online = bool(common.load_config().get("check_updates", True)) and gupdater.windows_reports_online()
    return jsonify({"current_version": APP_VERSION, "latest_version": snap.get("latest") or APP_VERSION,
                    "update_available": bool(snap.get("available")), "offline": not online})


@app.route("/api/update/status", methods=["GET"])
def api_update_status():
    cfg = common.load_config()
    snap = UPDATER.snapshot()
    snap.update(check_updates=bool(cfg.get("check_updates", True)), auto_update=bool(cfg.get("auto_update", True)))
    return jsonify(snap)


@app.route("/api/update/check", methods=["POST"])
def api_update_check():
    UPDATER.request_check()  # controllo richiesto dall'utente: avviene anche se Windows non segnala la rete
    return jsonify({"status": "success"})


@app.route("/api/update/download", methods=["POST"])
def api_update_download():
    if UPDATER.busy():
        return jsonify({"status": "busy"})

    def run():
        gupdater.background_priority()
        try:
            UPDATER.check(manual=True, auto_download=True)
        except gupdater.UpdateError as e:
            UPDATER._set(state="error", error=str(e), progress=None)
        except Exception as e:
            UPDATER._set(state="error", error=f"Errore imprevisto: {e}", progress=None)
    threading.Thread(target=run, daemon=True).start()
    return jsonify({"status": "success"})


@app.route("/api/update/install", methods=["POST"])
def api_update_install():
    """«Riavvia per aggiornare». Windows: con la versione gia' preparata in background la sostituzione e' silenziosa
    (pochi secondi, poi Germano si riapre); altrimenti l'installer completo con la sua finestra di avanzamento.
    macOS e Linux: si apre il pacchetto scaricato con il programma di installazione del sistema."""
    if not gupdater.read_ready():
        return jsonify({"status": "error", "message": _L("Nessun aggiornamento pronto da installare.",
                                                         "No update ready to install.")}), 400
    try:
        how = UPDATER.launch_install(user_initiated=True)
    except Exception as e:
        return jsonify({"status": "error", "message": _L(f"Impossibile avviare l'installazione: {e}",
                                                         f"Cannot start the installation: {e}")}), 500
    if how == "opened":
        return jsonify({"status": "success", "how": how})

    def shutdown():
        time.sleep(1.0)
        try:
            gglass.RUNS.abort_all()
            stop_daemon(wait=4.0)
        finally:
            os._exit(10)  # codice 10 = aggiornamento in corso: il launcher chiude la finestra senza errori
    threading.Thread(target=shutdown, daemon=True).start()
    return jsonify({"status": "success", "how": how})


@app.route("/api/update/ack", methods=["POST"])
def api_update_ack():
    gupdater.acknowledge_install()
    return jsonify({"status": "success"})


def _open_in_os(path, reveal=False):
    """Apre una cartella o un file con il file manager / il programma predefinito del sistema (Esplora file su
    Windows, Finder su macOS, il file manager del desktop su Linux); reveal=True mostra il file nella sua cartella."""
    if os.name == "nt":
        if reveal:
            subprocess.Popen(f'explorer.exe /select,"{path}"')
        else:
            os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", path] if reveal else ["open", path], close_fds=True)
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(path) if reveal else path], close_fds=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


@app.route("/api/open_folder", methods=["POST"])
def api_open_folder():
    data = request.get_json(silent=True) or {}
    folder = data.get("folder", "output")
    if folder not in common.WORK_FOLDERS:
        return jsonify({"status": "error", "message": _L("Cartella non valida.", "Invalid folder.")}), 400
    path = common.WORK_FOLDERS[folder]
    os.makedirs(path, exist_ok=True)
    try:
        _open_in_os(path)
        return jsonify({"status": "success", "path": path})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


__all__ = [_n for _n in dir() if not _n.startswith("__")]
