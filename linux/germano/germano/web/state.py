"""germano.web.state - applicazione Flask, configurazione, lingua, percorsi aperti alla rete, sessioni, ascolto sulla rete, firewall, modalita' operativa: lo stato condiviso da tutti i gruppi di rotte.

Generato da server.py (2.00) senza modificarne la logica: le sezioni del file unico sono diventate moduli,
nello stesso ordine. Ogni modulo riceve tutti i nomi del precedente; i riferimenti a nomi definiti piu' avanti
vengono collegati da germano/web/__init__.py dopo il caricamento. Stato riassegnabile: oggetto LIVE (state.py)."""
import hashlib
import io
import os
import queue
import re
import socket
import subprocess
import sys
import threading
import time
import uuid
import atexit
from germano import common  # noqa: E402
import types  # noqa: E402

# cartella del programma (quella di server.py), non quella di questo modulo
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
common.setup_offline_env()

# Stato che il server riassegna mentre lavora (un solo oggetto, visto da tutti i moduli)
LIVE = types.SimpleNamespace(LAN_SERVER=None, LAN_MODE=False, DISCOVERY=None, HTTP_SERVING=False, LOCAL_SESSION=None,
                             OFFICE_HTTPS_SERVER=None, OFFICE_HTTPS_PORT=0)


from concurrent.futures import ThreadPoolExecutor  # noqa: E402
from http.cookiejar import DefaultCookiePolicy  # noqa: E402
import json  # noqa: E402
import logging  # noqa: E402

import psutil  # noqa: E402
import requests  # noqa: E402
from flask import (Flask, Response, g, jsonify, redirect, render_template, request, send_file,  # noqa: E402
                   stream_with_context)
from werkzeug.exceptions import RequestEntityTooLarge  # noqa: E402

from germano.vault import (TAG_RE, VaultReader, contains_strict_tags,  # noqa: E402
                           normalize_tag, restore_text)
from germano import auth as gauth  # noqa: E402
from germano import glass as gglass  # noqa: E402
from germano import session_log as gsessionlog  # noqa: E402
from germano import providers as gproviders  # noqa: E402
from germano import updater as gupdater  # noqa: E402
from germano import ai_assist as gassist  # noqa: E402
from germano import integrations as gint  # noqa: E402
from germano import mcp_server as gmcp  # noqa: E402
from germano import utcp as gutcp  # noqa: E402
from germano.web import security as gsecurity  # noqa: E402

# Chiavi «collegate» con l'assistente di configurazione: lette dalla loro fonte al momento dell'uso (mai copiate)
gproviders.set_key_resolver(gassist.linked_key)


def _on_auth_revoke(username):
    if username is None:
        gint.SCOPES.clear()
        gmcp.HTTP_SESSIONS.drop_all(keep_local=True)
        gmcp.SSE_HUB.drop_all(keep_local=True)
    else:
        principal = "user:" + str(username)
        gint.SCOPES.drop_principal(principal)
        gmcp.HTTP_SESSIONS.drop_principal(principal)
        gmcp.SSE_HUB.drop_principal(principal)


gauth.set_revoke_hook(_on_auth_revoke)
gint.set_token_rotate_hook(lambda: (gmcp.HTTP_SESSIONS.drop_principal("token"),
                                    gmcp.SSE_HUB.drop_principal("token")))

APP_VERSION = common.get_version()
app = Flask("server", root_path=BASE_DIR)
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 ** 3
logging.getLogger("werkzeug").setLevel(logging.ERROR)

CFG = common.load_config()
PORT = int(os.environ.get("GERMANO_PORT") or CFG.get("port") or 8181)
# Il server principale ascolta SEMPRE solo su 127.0.0.1 (Dashboard e CLI di questo computer). La parte "Server"
# della modalita' operativa aggiunge un secondo listener sulla rete (0.0.0.0, oppure l'IP indicato in bind_host)
# che si accende e si spegne dalle Impostazioni senza riavviare: in Standalone e in Client nessuna porta di
# Germano e' aperta verso la rete.
MAIN_HOST = "127.0.0.1"
_cfg_host = (os.environ.get("GERMANO_HOST") or CFG.get("bind_host") or "").strip()
LAN_HOST = _cfg_host if _cfg_host and _cfg_host not in ("127.0.0.1", "localhost", "::1") else "0.0.0.0"
DISCOVERY_PORT = common.discovery_port(CFG)
LIVE.LAN_MODE = False                                     # True mentre il listener di rete e' attivo
MACHINE_NAME = socket.gethostname().lower()
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MODE_LABELS = {"standalone": "Standalone", "server": "Server", "client": "Client", "server+client": "Server + Client"}
# 2.00 (SIS-09): tetto alle connessioni servite insieme, condiviso fra il listener locale e quello della rete
MAX_CONNECTIONS = gsecurity.connection_limit(CFG.get("max_connections"))
_CONN_SLOTS = threading.BoundedSemaphore(MAX_CONNECTIONS)
# 2.00 (SIS-03): segreto di sessione locale, creato all'avvio del server HTTP se «local_session» e' «on»
LIVE.LOCAL_SESSION = None
# senza segreto restano raggiungibili solo file statici, guida, asset Office e lo stato senza dati (lo usa il launcher)
_LOCAL_OPEN = ("/static/", "/favicon.ico", "/guide", "/guide.html", "/api/status", "/api/discovery", "/addons/office/")


_THREAD_LANG = threading.local()    # lingua di una richiesta per il lavoro che prosegue fuori dal suo contesto


def _lang():
    """Lingua dei messaggi: intestazione X-Germano-Lang (API, script) oppure il cookie germano_lang che la Dashboard
    imposta con le bandierine IT/EN. Senza indicazioni si risponde in italiano, come nelle versioni precedenti.
    Il flusso dell'Harness e i suoi thread lavorano dopo la fine della richiesta: la lingua scelta resta in
    _THREAD_LANG (prima i loro messaggi, es. «Motore IA non raggiungibile», uscivano sempre in italiano)."""
    forced = getattr(_THREAD_LANG, "value", None)
    if forced:
        return forced
    try:
        value = request.headers.get("X-Germano-Lang") or request.cookies.get("germano_lang") or ""
    except RuntimeError:   # fuori da una richiesta HTTP (es. all'avvio)
        return "it"
    return "en" if value.strip().lower().startswith("en") else "it"


def _L(it, en):
    return en if _lang() == "en" else it

_LOOPBACK = {"127.0.0.1", "::1", "localhost"}
# Dalla LAN sempre aperti: pagine, stato senza dati personali, accesso (login) e informazioni del Remote Control.
_LAN_OPEN = ("/remote", "/guide", "/guide.html", "/static/", "/favicon.ico",
             "/api/status", "/api/discovery", "/api/auth/status", "/api/auth/login", "/api/auth/logout",
             "/api/remote/v1/info",
             # 0.95: descrizioni pubbliche degli strumenti (nessun dato): manuale UTCP e OpenAPI
             "/utcp", "/.well-known/utcp.json", "/openapi.json")
# 0.95: Server MCP e API v1 per i flussi di lavoro. Dalla rete SEMPRE con il token delle integrazioni
# (Authorization: Bearer) o con una sessione utente valida, anche con la gestione utenti spenta.
_LAN_INTEGRATION = ("/mcp", "/api/v1/anonymize-text", "/api/v1/anonymize-file", "/api/v1/inspect-entities",
                    "/api/v1/leak-check", "/api/v1/deanonymize-text", "/api/v1/deanonymize-file",
                    "/api/v1/workflow-roundtrip", "/api/v1/status", "/api/v1/utcp")
# Dalla LAN per i dispositivi e i client: aperti di base, con utente e password se la gestione utenti e' attiva.
# Proxy verso le AI, Studio, Remote Control, AI condivise, motore condiviso ed elenco delle AI del server.
_LAN_PROTECTED = ("/v1/messages", "/messages", "/v1/chat/completions", "/chat/completions",
                  "/v1/responses", "/responses", "/v1/models", "/models", "/api/studio/send",
                  "/api/engine/v1/", "/api/harness/v1/", "/api/harness/v2/", "/api/ai/detect", "/api/remote/v1/",
                  "/api/addons/v1/")
# Tutto il resto (Dashboard, controllo motore, impostazioni, utenti, Vault, de-anonimizzazione, file) resta SOLO locale.


def _path_matches(path, prefixes):
    for p in prefixes:
        if p == "/":
            if path == "/":        # la radice e' solo esatta, non un prefisso di tutto
                return True
        elif p.endswith("/"):
            if path.startswith(p):
                return True
        elif path == p or path.startswith(p + "/"):
            return True
    return False


def _remote_is_local():
    ra = request.remote_addr or ""
    return ra in _LOOPBACK or ra.startswith("127.") or ra == "::1"


def _local_session_gate():
    """2.00 (SIS-03): con il segreto di sessione locale attivo chi arriva da 127.0.0.1 deve presentarlo (cookie della
    finestra di Germano, intestazione X-Germano-Local, Base URL /g/<segreto>/...) oppure, per MCP e API v1, il token
    delle integrazioni. None = richiesta ammessa."""
    ls = LIVE.LOCAL_SESSION
    path = request.path
    if _path_matches(path, _LOCAL_OPEN):
        return None
    ticket = request.args.get("k")
    if ticket and request.method == "GET" and ls.redeem(ticket):
        resp = redirect(path)                      # stessa pagina, senza il biglietto nell'indirizzo
        resp.set_cookie(gsecurity.COOKIE, ls.secret, httponly=True, samesite="Strict", path="/")
        resp.headers["Cache-Control"] = "no-store"
        return resp
    if (ls.valid(request.cookies.get(gsecurity.COOKIE)) or ls.valid(request.headers.get(gsecurity.HEADER))
            or ls.valid(request.environ.get("germano.token"))):
        return None
    if _path_matches(path, _LAN_INTEGRATION) and _integration_principal():
        return None                                # MCP e API v1 con il token delle integrazioni, come dalla rete
    msg = _L("Accesso locale protetto: apri Germano dal suo collegamento (la finestra riceve da sola il permesso). "
             "Gli strumenti di questo utente usano l'intestazione X-Germano-Local con il segreto in "
             "state/local_session.json.",
             "Local access is protected: open Germano from its shortcut (the window gets the permission by itself). "
             "This user's tools send the X-Germano-Local header with the secret in state/local_session.json.")
    if request.method != "GET" or path.startswith(("/api/", "/v1/", "/mcp", "/messages", "/chat", "/responses", "/models")):
        return jsonify({"status": "error", "code": "local_session_required", "error": msg}), 401
    return Response("<!doctype html><meta charset=\"utf-8\"><title>Germano AI</title><body style=\"font-family:"
                    "system-ui,sans-serif;margin:3rem;max-width:40rem\"><h1>Germano AI</h1><p>" + msg + "</p></body>",
                    status=401, mimetype="text/html")


def _parse_host_header(raw_host):
    """Analizza rigorosamente l'intestazione Host: rifiuta userinfo (@), spazi, caratteri di controllo o porte invalide.
    Restituisce (hostname_lower, port_int_o_None) oppure (None, None)."""
    raw = str(raw_host or "").strip()
    if not raw or any(c in raw for c in ("@", "/", "\\", " ", "\t", "\r", "\n")):
        return None, None
    if raw.startswith("["):
        end = raw.find("]")
        if end < 2:
            return None, None
        hn = raw[1:end].lower()
        rest = raw[end + 1:]
        if rest:
            if not rest.startswith(":"):
                return None, None
            try:
                port = int(rest[1:])
            except ValueError:
                return None, None
            if not 1 <= port <= 65535:
                return None, None
            return hn, port
        return hn, None
    if raw.count(":") > 1:
        return None, None
    if ":" in raw:
        hn, pstr = raw.split(":", 1)
        try:
            port = int(pstr)
        except ValueError:
            return None, None
        if not hn or not 1 <= port <= 65535:
            return None, None
        return hn.lower(), port
    return raw.lower(), None


def _host_allowed(raw_host):
    """Anti DNS-rebinding: si accettano solo loopback, IP letterali e il nome di questo computer
    (un dominio controllato da un attaccante non corrisponde a nessuno di questi)."""
    hostname, _port = _parse_host_header(raw_host)
    if not hostname:
        return False
    if hostname in _LOOPBACK:
        return True
    try:
        import ipaddress
        ipaddress.ip_address(hostname)
        return True
    except ValueError:
        pass
    sn = (CFG.get("server_name") or "").lower()
    return hostname == MACHINE_NAME or (bool(sn) and hostname == sn)


def _same_origin(origin):
    """Origine identica a quella del server (schema, host e porta): mai una pagina web di un altro sito o di un'altra
    porta locale o LAN."""
    from urllib.parse import urlsplit
    try:
        o = urlsplit(str(origin or ""))
        port = o.port or (443 if o.scheme == "https" else 80)
    except ValueError:
        return False
    if o.scheme not in ("http", "https") or o.username or o.password:
        return False
    hn, hp = _parse_host_header(request.host)
    if not hn:
        return False
    if hp is None:
        hp = 443 if request.scheme == "https" else 80
    oh = (o.hostname or "").lower()
    loop = {"127.0.0.1", "localhost", "::1"}
    same_host = oh == hn or (oh in loop and hn in loop)
    return same_host and port == hp and o.scheme == request.scheme


def _bearer_token():
    auth = (request.headers.get("Authorization") or "").strip()
    if auth[:7].lower() == "bearer ":
        return auth[7:].strip()
    return (request.environ.get("germano.token") or request.headers.get("X-Germano-Auth") or "").strip()


def _integration_principal():
    """Identita' di chi chiama MCP o le API v1 dalla rete: token delle integrazioni oppure sessione di un utente
    (gestione utenti attiva). None = non autenticato."""
    tok = _bearer_token()
    if not tok or len(tok) > 256:
        return None
    if gint.token_matches(tok):
        return "token"
    user = gauth.SESSIONS.user_for(tok)
    if user and _auth_enabled():
        return "user:" + str(user)
    return None


def _auth_enabled(cfg=None):
    """Gestione utenti attiva (e almeno un utente: senza utenti nessuno potrebbe entrare)."""
    cfg = cfg or common.load_config()
    return bool(cfg.get("auth_enabled")) and bool(common.load_users())


def _session_token():
    """Token di sessione: intestazione X-Germano-Auth, prefisso /g/<token> (CLI) o, solo per le API, il cookie del
    browser (le API sono protette anche dal controllo anti-CSRF; il Proxy no, quindi li' il cookie non vale)."""
    tok = request.environ.get("germano.token") or request.headers.get("X-Germano-Auth", "")
    if not tok and request.path.startswith("/api/"):
        tok = request.cookies.get(gauth.COOKIE, "")
    return str(tok or "").strip()


def _session_user():
    tok = _session_token()
    return gauth.SESSIONS.user_for(tok) if tok else None


# Prefissi opzionali nel percorso, per le CLI che non inviano intestazioni personalizzate (basta il Base URL):
#   /g/<token>/     sessione dell'utente (gestione utenti attiva), es. http://<server>:8181/g/<token>/v1
#   /p/<servizio>/  servizio di AI di destinazione del Proxy, es. http://<server>:8181/p/deepseek/v1
#   /s/<ambito>/    ripristino limitato alle etichette della richiesta (usato dalle AI condivise del server)
_real_wsgi_app = app.wsgi_app
_PREFIXES = (("/g/", "germano.token"), ("/p/", "germano.provider"), ("/s/", "germano.scoped"))


def _wsgi_prefixes(environ, start_response):
    path = environ.get("PATH_INFO", "")
    for _ in range(len(_PREFIXES)):
        for prefix, key in _PREFIXES:
            if path.startswith(prefix):
                value, _, tail = path[len(prefix):].partition("/")
                if key == "germano.token" and not common.TOKEN_RE.match(value):
                    value = ""
                environ[key] = value
                path = "/" + tail
                break
        else:
            break
    environ["PATH_INFO"] = path
    return _real_wsgi_app(environ, start_response)


app.wsgi_app = _wsgi_prefixes

vault_reader = VaultReader()
UPDATER = gupdater.Updater()
_spawn_lock = threading.Lock()
_cache = {}
LIVE.DISCOVERY = None  # responder UDP di rilevamento (avviato in main() quando il server ascolta sulla LAN)
_NO_COOKIES = DefaultCookiePolicy(allowed_domains=[])
_daemon_http = requests.Session()
_daemon_http.trust_env = False  # le chiamate a 127.0.0.1 non devono mai passare da un proxy aziendale
_daemon_http.cookies.set_policy(_NO_COOKIES)
_upstream = requests.Session()  # verso gli LLM: usa proxy di sistema/ambiente se configurati, mai cookie condivisi
_upstream.cookies.set_policy(_NO_COOKIES)
_MCP_SSE_POOL = ThreadPoolExecutor(max_workers=16, thread_name_prefix="germano-mcp-sse")
common.ensure_dirs()


# Rilevamento delle AI: la scansione dura poche decine di millisecondi, quindi basta una cache breve perche' una CLI o
# un modello locale appena installati (o un servizio appena avviato o spento) compaiano da soli nelle pagine, che
# interrogano il server ogni 12 secondi e quando tornano in primo piano.
AI_DETECT_TTL = 5.0


def cached(key, ttl, fn):
    now = time.time()
    hit = _cache.get(key)
    if hit and now - hit[0] < ttl:
        return hit[1]
    val = fn()
    _cache[key] = (now, val)
    return val


# A fine installazione o avvio (assistente di configurazione) l'AI deve comparire subito: si svuota la cache
gassist.set_refresh_hook(lambda: _cache.pop("ai_detect", None))


# ------------------------------------------------------------------------------------------------
# Modalita' operativa: Standalone / Server / Client / Server + Client
# ------------------------------------------------------------------------------------------------
_MODE_LOCK = threading.RLock()
LIVE.LAN_SERVER = None   # listener werkzeug sulla rete (parte Server)


def _ensure_identity():
    """instance_id univoco per installazione e computer (serve a non rilevare se stessi in rete). Se la cartella
    del programma e' stata copiata da un altro PC, l'identificativo viene rigenerato."""
    cfg = common.load_config()
    if not cfg.get("instance_id") or (cfg.get("instance_host") or "") != MACHINE_NAME:
        common.save_config({"instance_id": uuid.uuid4().hex, "instance_host": MACHINE_NAME}, admin=True)


def _start_lan_listener():
    """Parte Server: secondo listener sulla rete + rilevamento UDP. Restituisce un messaggio d'errore o None."""
    with _MODE_LOCK:
        if LIVE.LAN_SERVER is not None:
            return None
        try:
            srv = gsecurity.BoundedThreadedWSGIServer(LAN_HOST, PORT, app, slots=_CONN_SLOTS)
        except OSError as e:
            return _L(f"impossibile mettersi in ascolto sulla rete ({LAN_HOST}:{PORT}): {e}",
                      f"cannot listen on the network ({LAN_HOST}:{PORT}): {e}")
        threading.Thread(target=srv.serve_forever, name="germano-lan", daemon=True).start()
        LIVE.LAN_SERVER = srv
        LIVE.LAN_MODE = True
        _network_warnings()          # avvia in background il controllo di reti e firewall (Windows)
        if common.load_config().get("discovery_enabled", True) and LIVE.DISCOVERY is None:
            try:
                from germano import discovery as gdiscovery
                LIVE.DISCOVERY = gdiscovery.DiscoveryResponder(_server_info, DISCOVERY_PORT)
                LIVE.DISCOVERY.start()
            except Exception as e:
                LIVE.DISCOVERY = None
                return _L(f"in ascolto sulla rete, ma il rilevamento automatico (UDP {DISCOVERY_PORT}) non e' partito: {e}",
                          f"listening on the network, but auto-discovery (UDP {DISCOVERY_PORT}) did not start: {e}")
        return None


def _network_warnings(wait=False):
    """Avvisi su reti e firewall di Windows che impedirebbero ai client di raggiungere la parte Server (rete
    «Pubblica», regola del firewall mancante, criteri di gruppo): [] se tutto e' a posto, None durante il primo
    controllo."""
    if not LIVE.LAN_MODE:
        return []
    from germano import netcheck
    installed = os.path.isfile(os.path.join(common.BASE_DIR, "germano_install.json"))
    return netcheck.warnings(program=sys.executable, installed=installed, port=PORT, discovery_port=DISCOVERY_PORT,
                             wait=wait)


# 2.00 (INT-13): le regole del firewall di Windows non si creano piu' all'installazione e non valgono piu' per tutte
# le porte. Si creano solo con la parte Server attiva, solo su richiesta di chi sta al computer, limitate alla porta
# della Dashboard (TCP) e a quella del rilevamento automatico (UDP). Windows chiede i permessi per il solo netsh.
_FIREWALL_LOCK = threading.Lock()
_FIREWALL_LAST = {"time": 0.0, "result": None}


def _apply_firewall_rules(remove=False):
    """Crea (o toglie) le due regole. Una richiesta alla volta: None se un'altra e' in corso. Con la variabile
    d'ambiente GERMANO_NO_FIREWALL (collaudi, installazioni gestite da criteri di gruppo) non tocca nulla."""
    if os.environ.get("GERMANO_NO_FIREWALL"):
        return {"ok": False, "disabled": True, "state": {},
                "message": _L("Gestione del firewall disattivata (GERMANO_NO_FIREWALL).",
                              "Firewall management disabled (GERMANO_NO_FIREWALL).")}
    from germano import netcheck
    if not _FIREWALL_LOCK.acquire(blocking=False):
        return None
    try:
        res = netcheck.apply_firewall(program=sys.executable, port=PORT, discovery_port=DISCOVERY_PORT, remove=remove)
        _FIREWALL_LAST.update(time=time.time(), result=dict(res, action="remove" if remove else "apply"))
        common.log(f"Firewall di Windows: {'rimozione' if remove else 'creazione'} delle regole della parte Server "
                   f"({PORT}/TCP, {DISCOVERY_PORT}/UDP) {'riuscita' if res.get('ok') else 'non riuscita'}"
                   + (f" ({res.get('message')})" if res.get("message") else ""))
        return res
    finally:
        _FIREWALL_LOCK.release()


def _ensure_firewall_rules():
    """Passaggio alla modalita' Server dalla Dashboard di un Germano installato: crea le regole solo se mancano
    (nessuna richiesta di permessi quando sono gia' a posto o quando lo stato del firewall non si riesce a leggere)."""
    if os.name != "nt" or os.environ.get("GERMANO_NO_FIREWALL"):
        return
    if not os.path.isfile(os.path.join(common.BASE_DIR, "germano_install.json")):
        return                       # dai sorgenti: e' Windows a chiedere se consentire Python
    from germano import netcheck
    try:
        data = netcheck.query()
        if data is None or netcheck.rules_state(data, sys.executable, PORT, DISCOVERY_PORT).get("restricted"):
            return
    except Exception:
        return
    _apply_firewall_rules()


@app.route("/api/network/firewall", methods=["GET", "POST"])
def api_network_firewall():
    """Stato (GET) e sistemazione (POST {"action": "apply" | "remove"}) delle regole del firewall di Windows per la
    parte Server. Solo da questo computer: mai dalla rete."""
    if not _remote_is_local():
        return jsonify({"status": "error", "message": _L(
            "Il firewall si gestisce solo sul computer dove gira Germano.",
            "The firewall can only be managed on the computer running Germano.")}), 403
    supported = os.name == "nt"
    if request.method == "GET":
        state = {}
        if supported:
            try:
                from germano import netcheck
                state = netcheck.rules_state(netcheck.query(), sys.executable, PORT, DISCOVERY_PORT)
            except Exception:
                state = {}
        return jsonify({"status": "success", "supported": supported, "server": bool(LIVE.LAN_MODE), "state": state,
                        "last": _FIREWALL_LAST["result"], "ports": {"tcp": PORT, "udp": DISCOVERY_PORT},
                        "disabled": bool(os.environ.get("GERMANO_NO_FIREWALL"))})
    data = request.get_json(silent=True) or {}
    action = str(data.get("action") or "apply").strip().lower()
    if action not in ("apply", "remove"):
        return jsonify({"status": "error", "message": _L("Azione non valida (apply o remove).",
                                                         "Invalid action (apply or remove).")}), 400
    if not supported:
        return jsonify({"status": "success", "supported": False, "state": {}, "message": _L(
            "Su questo sistema Germano non gestisce il firewall: apri tu le porte indicate, se serve.",
            "On this system Germano does not manage the firewall: open the listed ports yourself, if needed.")})
    if action == "apply" and not LIVE.LAN_MODE:
        return jsonify({"status": "error", "message": _L(
            "Le regole del firewall si creano solo con la modalità Server attiva.",
            "The firewall rules are created only while Server mode is on.")}), 409
    res = _apply_firewall_rules(remove=(action == "remove"))
    if res is None:
        return jsonify({"status": "busy", "message": _L(
            "Una richiesta al firewall è già in corso: rispondi alla finestra dei permessi di Windows.",
            "A firewall request is already in progress: answer the Windows permission window.")}), 409
    return jsonify({"status": "success" if res.get("ok") else ("disabled" if res.get("disabled") else "error"),
                    "supported": True, "message": res.get("message") or "", "state": res.get("state") or {}})


def _stop_lan_listener():
    """Spegne la parte Server: da quel momento i computer della rete non raggiungono piu' Germano."""
    with _MODE_LOCK:
        LIVE.LAN_MODE = False
        if LIVE.DISCOVERY is not None:
            try:
                LIVE.DISCOVERY.stop()
            except Exception:
                pass
            LIVE.DISCOVERY = None
        if LIVE.LAN_SERVER is not None:
            srv, LIVE.LAN_SERVER = LIVE.LAN_SERVER, None
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass


def _apply_operating_mode():
    """Applica dal vivo la modalita' in vigore (rete accesa/spenta). Restituisce (modalita', avvisi)."""
    mode = common.effective_operating_mode(common.load_config())
    server_on, _client_on = common.mode_flags(mode)
    notes = []
    if server_on:
        err = _start_lan_listener()
        if err:
            notes.append(err)
    else:
        _stop_lan_listener()
    return mode, notes


def _restart_daemon():
    try:
        stop_daemon()
        time.sleep(0.5)
        start_daemon()
    except Exception as e:
        common.log(f"Riavvio del motore non riuscito: {e}")


def _sync_engine(prev_mode, new_mode, prev_remote, cfg):
    """Il tipo di motore (locale o remoto) si sceglie all'avvio del demone: se cambia la parte Client, o i dati
    del server remoto, il motore in esecuzione si riavvia. Server e Client avviano il motore da soli."""
    prev_client = common.mode_flags(prev_mode)[1]
    new_client = common.mode_flags(new_mode)[1]
    remote_now = (cfg.get("remote_server"), cfg.get("remote_token"), cfg.get("client_fallback_local"))
    running = is_daemon_running()
    if running and (prev_client != new_client or (new_client and remote_now != prev_remote)):
        threading.Thread(target=_restart_daemon, name="germano-restart", daemon=True).start()
        return "restart"
    if not running and new_mode != "standalone":
        start_daemon()
        return "start"
    return None


# Limiti per-rotta sulla dimensione del corpo (evitano OOM su rotte JSON/auth anche se MAX_CONTENT_LENGTH e' 4 GB).
# Turno 37: la tabella copre tutte le rotte che ricevono un corpo (le altre /api/ hanno un tetto predefinito) e il
# limite vale anche SENZA Content-Length (Transfer-Encoding: chunked): _guard lo imposta come max_content_length della
# richiesta, cosi' Werkzeug smette di leggere al tetto della rotta invece che ai 4 GB globali. Prima il controllo
# guardava solo Content-Length e le rotte del motore condiviso, dell'Harness e del Remote Control non avevano tetto.
_MB = 1024 * 1024
ATTACH_MAX_COUNT = 12                 # allegati per richiesta (Studio, Harness AI, Remote Control)
ATTACH_MAX_BYTES = 150 * _MB          # dimensione di un allegato (oltre: scheda Sanitizzazione manuale)
_ATTACH_BODY_MAX = ATTACH_MAX_COUNT * ATTACH_MAX_BYTES + 64 * _MB    # allegati + prompt, cronologia e opzioni
_DEFAULT_API_BODY = 4 * _MB           # rotte /api/ non elencate: JSON di comando, mai file
_ROUTE_BODY_LIMITS = (
    (("/api/auth/",), 32 * 1024),
    (("/api/settings", "/api/mode", "/api/clear_vault", "/api/clear_logs", "/api/file_action",
      "/api/retry_failed", "/api/harness/v2/preview", "/api/integrations"), 4 * _MB),
    (("/api/v1/anonymize-text", "/api/v1/inspect-entities", "/api/v1/leak-check",
      "/api/v1/deanonymize-text", "/api/v1/workflow-roundtrip"), 8 * _MB),
    (("/api/addons/v1/anonymize", "/api/addons/v1/restore"), 16 * _MB),
    (("/api/addons/",), 4 * _MB),
    (("/v1/", "/chat/completions", "/responses", "/messages"), 64 * _MB),
    (("/mcp", "/api/v1/anonymize-file", "/api/v1/deanonymize-file"), 100 * _MB),
    # motore condiviso con i client della rete (stessi limiti che le rotte applicano al contenuto)
    (("/api/engine/v1/classify",), 16 * _MB),
    (("/api/engine/v1/transcribe",), 200 * _MB),
    (("/api/engine/v1/",), 80 * _MB),
    # chat protetta con allegati: Dashboard, Remote Control e Germano Client
    (("/api/harness/v2/run", "/api/studio/send", "/api/remote/v1/protect", "/api/remote/v1/ask"), _ATTACH_BODY_MAX),
    (("/api/remote/v1/anonymize_file", "/api/remote/v1/restore_file"), ATTACH_MAX_BYTES + 16 * _MB),
    # API REST di questo computer: testi lunghi; i file della Sanitizzazione manuale restano al limite globale (None)
    (("/api/v1/anonymize_text", "/api/v1/deanonymize_text"), 64 * _MB),
    (("/api/upload_files", "/api/v1/anonymize", "/api/v1/deanonymize_file"), None),
)
# Moduli multipart con campi di testo lunghi (prompt fino a 400.000 caratteri, cronologia, mappa di ripristino):
# Werkzeug 3.1 rifiuta con 413 ogni campo non-file oltre 500.000 byte, meno di quanto queste rotte dichiarano di
# accettare. Per loro il tetto di un campo sale a 8 MB, con al massimo 64 parti (memoria massima invariata).
_FORM_TEXT_ROUTES = ("/api/harness/v2/run", "/api/studio/send", "/api/remote/v1/protect", "/api/remote/v1/ask",
                     "/api/remote/v1/restore_file")
_FORM_FIELD_MAX = 8 * _MB
_FORM_PARTS_MAX = 64


def _route_body_limit(path):
    """Tetto del corpo per la rotta, in byte (None = solo il limite globale MAX_CONTENT_LENGTH)."""
    for prefixes, limit in _ROUTE_BODY_LIMITS:
        if _path_matches(path, prefixes):
            return limit
    return _DEFAULT_API_BODY if path.startswith("/api/") else None


def _read_bounded_body(limit):
    """Legge il corpo della richiesta fino a `limit` byte (anche con Transfer-Encoding: chunked). None se supera."""
    cl = request.content_length
    if cl is not None and cl > limit:
        return None
    try:
        data = request.stream.read(limit + 1)
    except RequestEntityTooLarge:      # tetto della rotta raggiunto da un corpo senza Content-Length
        return None
    if len(data) > limit:
        return None
    return data


def _too_large_response():
    msg = _L("Richiesta troppo grande.", "Request body too large.")
    return jsonify({"status": "error", "code": "payload_too_large", "error": msg, "message": msg}), 413


@app.errorhandler(413)
def _on_too_large(_exc):
    """Corpo, campo di un modulo o numero di parti oltre il limite: sempre JSON (prima la pagina riceveva l'HTML di
    Werkzeug e mostrava solo «HTTP 413»)."""
    return _too_large_response()


__all__ = [_n for _n in dir() if not _n.startswith("__")]
