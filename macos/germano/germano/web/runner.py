"""germano.web.runner - avvio del server HTTP.

Generato da server.py (2.00) senza modificarne la logica: le sezioni del file unico sono diventate moduli,
nello stesso ordine. Ogni modulo riceve tutti i nomi del precedente; i riferimenti a nomi definiti piu' avanti
vengono collegati da germano/web/__init__.py dopo il caricamento. Stato riassegnabile: oggetto LIVE (state.py)."""
from .bp_addons import *  # noqa: F401,F403

# ------------------------------------------------------------------------------------------------
# Avvio
# ------------------------------------------------------------------------------------------------
def _port_free(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind((MAIN_HOST, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _existing_germano(port):
    try:
        r = _daemon_http.get(f"http://127.0.0.1:{port}/api/status", timeout=3)
        return r.status_code == 200 and "version" in r.json()
    except Exception:
        return False


@app.route("/api/local/ticket", methods=["POST"])
def api_local_ticket():
    """Biglietto monouso (60 secondi) con cui il launcher apre la finestra quando il segreto di sessione locale e'
    attivo. Lo ottiene solo chi presenta gia' il segreto (lo stesso utente, dal file della cartella dati)."""
    if not _remote_is_local():
        return jsonify({"status": "error"}), 403
    if LIVE.LOCAL_SESSION is None:
        return jsonify({"status": "success", "enabled": False, "ticket": ""})
    return jsonify({"status": "success", "enabled": True, "ticket": LIVE.LOCAL_SESSION.issue_ticket()})


def _local_entry_url(url):
    """Indirizzo per aprire la Dashboard di un Germano gia' in esecuzione: con il segreto di sessione locale attivo
    serve un biglietto monouso (lo ottiene chi legge il segreto: stesso utente, stessa cartella dati)."""
    secret = gsecurity.read_local_secret()
    if not secret:
        return url
    try:
        r = requests.post(url + "/api/local/ticket", headers={gsecurity.HEADER: secret}, timeout=5)
        ticket = r.json().get("ticket") if r.status_code == 200 else ""
    except Exception:
        ticket = ""
    return f"{url}/?k={ticket}" if ticket else url


def _open_browser_when_ready(url):
    def _run():
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", PORT), timeout=0.5):
                    break
            except OSError:
                time.sleep(0.2)
        import webbrowser
        webbrowser.open(url)
    threading.Thread(target=_run, daemon=True).start()


def _shutdown():
    try:
        _stop_office_https_server()
    except Exception:
        pass
    try:
        if is_daemon_running():
            stop_daemon(wait=4.0)
    except Exception:
        pass


_SERVER_INFO_FILE = os.path.join(common.STATE_DIR, "server.json")


def _write_server_info():
    """state/server.json: porta, processo e instance_id di questo server (il server MCP stdio della stessa cartella dati
    lo usa per fare da ponte). Nessun dato personale, nessun token."""
    try:
        inst = common.load_config().get("instance_id") or ""
        common.atomic_write_json(_SERVER_INFO_FILE, {"port": PORT, "pid": os.getpid(), "instance_id": inst,
                                                     "version": APP_VERSION, "started": time.time()})
    except Exception:
        pass


def _install_pending_update():
    """Chiamata all'avvio dal launcher (germano_desktop.py: server.py --install-update) se c'è un aggiornamento già
    scaricato. Come Chrome si applica da solo, in silenzio, solo quello gia' preparato in background (la nuova versione
    copiata accanto a quella in uso): l'installer sostituisce il programma in pochi secondi e riapre Germano.
    Restituisce 10 se l'installer è partito (il launcher si chiude); 0 se Germano deve avviarsi normalmente (nessun
    aggiornamento pronto, preparazione non ancora finita: riprende in background; tentativo precedente non riuscito:
    si riprova dalle Impostazioni)."""
    if not gupdater.should_auto_install():
        return 0
    if not _port_free(PORT):
        print("Germano AI e' gia' in esecuzione: l'aggiornamento verra' installato al prossimo avvio.")
        return 0
    try:
        UPDATER.launch_install()
    except Exception as e:
        print(f"Impossibile installare l'aggiornamento: {e}")
        return 0
    print("Installazione dell'aggiornamento avviata: Germano si riaprira' da solo.")
    return 10


def main():
    url = f"http://127.0.0.1:{PORT}"
    if "--install-update" in sys.argv:
        return _install_pending_update()
    cli_addons = gaddons.parse_cli_flags(sys.argv[1:])
    if cli_addons or "--addons-status" in sys.argv:
        if cli_addons:
            res = gaddons.apply_selection(cli_addons, edition="suite", program_dir=BASE_DIR, http_port=PORT)
            for k in gaddons.ADDON_KEYS:
                it = res["items"][k]
                print(f"  {k:10s}: {'installato' if it['installed'] else 'non installato'}"
                      + (f" ({it['path']})" if it["path"] else ""))
            if not res.get("ok"):
                for err in res.get("errors") or []:
                    print(f"  ERRORE: {err}")
                return 1
        else:
            st = gaddons.get_status(edition="suite", program_dir=BASE_DIR, http_port=PORT)
            for k in gaddons.ADDON_KEYS:
                it = st["items"][k]
                print(f"  {k:10s}: {'installato' if it['installed'] else 'non installato'}"
                      + (f" ({it['path']})" if it["path"] else ""))
        return 0
    gupdater.cleanup_after_install()
    if not _port_free(PORT):
        if _existing_germano(PORT):
            print(f"Germano AI e' gia' in esecuzione: apro la Dashboard ({url}).")
            if os.environ.get("GERMANO_NO_BROWSER") != "1":
                import webbrowser
                webbrowser.open(_local_entry_url(url))
            return 0
        print(f"ERRORE: la porta {PORT} e' occupata da un altro programma.")
        print("Chiudi il programma che la usa oppure imposta un'altra porta in config.json (\"port\": 8010).")
        return 2
    try:
        import truststore
        truststore.inject_into_ssl()  # certificati di Windows (proxy aziendali con ispezione TLS)
    except Exception:
        pass
    LIVE.HTTP_SERVING = True
    if str(common.load_config().get("local_session") or "off") == "on":
        LIVE.LOCAL_SESSION = gsecurity.LocalSession(common.STATE_DIR, PORT)
        LIVE.LOCAL_SESSION.write()
        atexit.register(LIVE.LOCAL_SESSION.remove)
    atexit.register(_shutdown)
    _ensure_identity()
    _write_server_info()                           # porta per il server MCP stdio (ponte verso questo Germano)
    atexit.register(lambda: common.remove_quietly(_SERVER_INFO_FILE))
    gint.ensure_token()                            # token delle integrazioni per l'accesso dalla rete
    mode, notes = _apply_operating_mode()          # parte Server: rete + rilevamento UDP
    _sync_office_https_server()                    # listener HTTPS loopback se almeno un plugin Office e' installato
    server_on, client_on = common.mode_flags(mode)
    forced = common.mode_forced_by()
    print(f"Avvio Germano AI v{APP_VERSION} - modalita' {MODE_LABELS.get(mode, mode)}"
          + (f" (impostata da {forced})" if forced else ""))
    print(f"Dashboard:   {url}")
    print(f"Proxy API:   {url}/v1")
    print(f"Server MCP:  {url}/mcp  (SSE: {url}/mcp/sse; stdio: server.py --mcp-stdio)")
    print(f"UTCP:        {url}/utcp  (OpenAPI: {url}/openapi.json)")
    if LIVE.LOCAL_SESSION is not None:
        print(" Accesso locale PROTETTO (local_session): la finestra di Germano riceve il permesso da sola; gli strumenti")
        print(" di questo utente usano l'intestazione X-Germano-Local con il segreto in state/local_session.json.")
    if server_on:
        from germano import discovery as gdiscovery
        print("=" * 64)
        if LIVE.LAN_MODE:
            print(" SERVER: in ascolto sulla RETE LOCALE. I computer e i dispositivi della rete possono raggiungerlo:")
            for ip in gdiscovery.local_ipv4_addresses() or ["<IP di questo computer>"]:
                print(f"   Remote Control (browser):  http://{ip}:{PORT}/remote")
                print(f"   Proxy CLI:                 http://{ip}:{PORT}/v1")
            print("")
            if _auth_enabled():
                print(" Gestione utenti ATTIVA: dalla rete servono utente e password (Remote Control, «client login»).")
            else:
                print(" Accesso dalla rete LIBERO (nessuna credenziale): la gestione utenti si attiva nelle Impostazioni.")
            if LIVE.DISCOVERY is not None:
                print(f" Rilevamento automatico attivo (UDP {DISCOVERY_PORT}).")
        for n in notes:
            print(f" ATTENZIONE: {n}")
        print("=" * 64)
        if LIVE.LAN_MODE and os.name == "nt":
            def _log_network_warnings():   # reti «Pubbliche», regola del firewall, criteri di gruppo (circa 2 s)
                for w in _network_warnings(wait=True) or []:
                    common.log("ATTENZIONE rete: " + w["it"] + (f" {w['command']}" if w.get("command") else ""))
            threading.Thread(target=_log_network_warnings, name="germano-netcheck-log", daemon=True).start()
    if client_on:
        print(" CLIENT: all'avvio del motore Germano cerca in rete un Germano Server a cui delegare il calcolo")
        print("         (Vault, file ed etichette restano su questo computer).")
    if mode != "standalone":
        start_daemon()   # Server: offre subito il motore alla rete. Client: si collega subito al server.
    print("La modalita' si cambia in qualsiasi momento dalle Impostazioni della Dashboard.")
    print("Chiudere questa finestra per arrestare Germano AI.")
    if os.environ.get("GERMANO_NO_BROWSER") != "1":
        _open_browser_when_ready(url + (f"/?k={LIVE.LOCAL_SESSION.issue_ticket()}" if LIVE.LOCAL_SESSION is not None else ""))
    UPDATER.start_background()  # controlla solo se Windows segnala una connessione a Internet

    def _confirm_started():
        # 2.00 (INT-12): quando il server risponde davvero, lo dichiara all'installer (che altrimenti rimette al suo
        # posto la versione precedente) ed elimina la versione precedente conservata dall'aggiornamento
        import socket
        for _ in range(120):
            time.sleep(1)
            try:
                with socket.create_connection(("127.0.0.1", PORT), timeout=2):
                    pass
            except OSError:
                continue
            try:
                gupdater.confirm_started()
                gsessionlog.purge()             # registro delle sessioni: via i file oltre la scadenza (SIS-07)
            except Exception as e:
                common.log(f"Avviso: conferma dell'avvio non riuscita ({e}).")
            return
    threading.Thread(target=_confirm_started, name="avvio-riuscito", daemon=True).start()
    try:
        # 2.00 (SIS-09): stesso server a thread di prima, con un tetto alle connessioni servite insieme
        gsecurity.BoundedThreadedWSGIServer(MAIN_HOST, PORT, app, slots=_CONN_SLOTS).serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


__all__ = [_n for _n in dir() if not _n.startswith("__")]
