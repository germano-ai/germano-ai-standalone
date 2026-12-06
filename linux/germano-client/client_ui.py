"""Germano Client v2.00 - pannello locale (si apre in una finestra app dedicata, via germano_desktop.py).

E' LO STESSO Remote Control del Germano Server (remote/remote.html, remote.js, remote.css, harness.js, harness.css:
copie identiche di quelli del server), servito qui su 127.0.0.1: le sue richieste (/api/remote/v1/..., /api/auth/...,
/api/harness/v2/..., /api/addons/v1/...) vengono inoltrate al Germano Server configurato, aggiungendo la sessione
dell'utente salvata in client_config.json (mai consegnata alla pagina). L'Harness AI arriva in streaming: ogni evento
del server (Glass Window compresa) passa subito alla pagina, e l'interruzione chiude anche la connessione verso il server.
Funzioni in piu' rispetto al browser: ricerca del server in rete (UDP), indirizzo del server, gestione estensione Chrome
e plugin Microsoft Office (Word, Excel, PowerPoint con listener HTTPS loopback 127.0.0.1:<porta+3>), Guida offline e
aggiornamenti firmati Ed25519 del client (client_updater.py). Prima di inoltrare qualsiasi dato si verifica che
all'indirizzo risponda davvero un Germano Server (nessun dato verso servizi sconosciuti).
"""
import argparse
import atexit
import http.client
import json
import os
import re
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
import addons_manager as gaddons  # noqa: E402
import client  # noqa: E402  (stesse funzioni della riga di comando)
import client_updater  # noqa: E402
from flask import Flask, Response, jsonify, request, send_file  # noqa: E402

APP_VERSION = client.get_version()
PORT = int(os.environ.get("GERMANO_PORT") or 0) or 8360
REMOTE_DIR = os.path.join(BASE_DIR, "remote")
STATIC_FILES = ("remote.js", "remote.css", "harness.js", "harness.css", "assistant.js", "assistant.css")
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 512 * 1024 * 1024
# Intestazioni inoltrate al server (la chiave API del servizio passa solo verso il server, mai salvata qui)
_FORWARD = ("Content-Type", "X-Germano-Lang", "X-Germano-Provider-Key", "X-Germano-Addon")
_verified = {"base": None, "at": 0.0}
_lock = threading.Lock()
UPDATER = client_updater.ClientUpdater(settings=client.load_config)

_ADDON_SOURCES = frozenset(("chrome", "word", "excel", "powerpoint"))
_ADDON_EXT_ORIGIN_RE = re.compile(r"^(?:chrome-extension|moz-extension|ms-browser-extension)://[A-Za-z0-9._-]{4,128}$")
_ADDON_LOOPBACK_ORIGIN_RE = re.compile(r"^https?://(?:127\.0\.0\.1|localhost)(?::\d{1,5})?$")
_OFFICE_ALLOWED_EXT = frozenset((".html", ".js", ".css", ".png", ".xml", ".json", ".svg", ".ico"))
_OFFICE_CSP = ("default-src 'self'; script-src 'self' https://appsforoffice.microsoft.com; "
               "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
               "connect-src 'self' http://127.0.0.1:* https://127.0.0.1:* http://localhost:* https://localhost:*; "
               "object-src 'none'; base-uri 'none'")
_TAG_RE = re.compile(r"\[[A-Z0-9_]+\]")
_office_https_lock = threading.RLock()
_office_https_state = {"server": None, "port": 0}


def _addon_origin_valid(origin):
    o = str(origin or "").strip()
    return bool(o and (_ADDON_EXT_ORIGIN_RE.match(o) or _ADDON_LOOPBACK_ORIGIN_RE.match(o)))


def _addon_cors_allowed():
    if not request.path.startswith("/api/addons/v1/"):
        return False
    origin = (request.headers.get("Origin") or "").strip()
    if not _addon_origin_valid(origin):
        return False
    if request.method == "OPTIONS":
        return True
    src = (request.headers.get("X-Germano-Addon") or "").strip().lower()
    return src in _ADDON_SOURCES


@app.after_request
def _no_cache(resp):
    resp.headers["Cache-Control"] = "no-store"
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    if _addon_cors_allowed():
        resp.headers["Access-Control-Allow-Origin"] = (request.headers.get("Origin") or "").strip()
        resp.headers["Vary"] = "Origin"
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Germano-Addon, X-Germano-Lang, X-Germano-Auth"
        resp.headers["Access-Control-Max-Age"] = "600"
    if request.path.startswith("/addons/office/"):
        resp.headers.setdefault("Content-Security-Policy", _OFFICE_CSP)
    if request.path == "/":
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Content-Security-Policy", (
            "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; "
            "form-action 'self'; frame-src 'self'; frame-ancestors 'none'"))
    elif request.path == "/guide":
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    return resp


_LOCAL_HOST_RE = re.compile(r"^(?:127\.0\.0\.1|localhost|\[::1\])(?::(\d{1,5}))?$", re.IGNORECASE)


def _valid_local_host(host_header):
    raw = str(host_header or "").strip()
    if not raw or any(c in raw for c in "@ \t\r\n/\\"):
        return False
    m = _LOCAL_HOST_RE.match(raw)
    if not m:
        return False
    if m.group(1):
        p = int(m.group(1))
        if not (1 <= p <= 65535):
            return False
    return True


def _origin_matches_request(origin):
    try:
        u = urllib.parse.urlsplit(origin)
        oh = (u.hostname or "").lower()
        op = u.port or (443 if u.scheme == "https" else 80 if u.scheme == "http" else -1)
    except ValueError:
        return False
    if u.scheme not in ("http", "https") or op <= 0 or oh not in ("127.0.0.1", "localhost", "::1"):
        return False
    try:
        ru = urllib.parse.urlsplit("http://" + (request.host or ""))
        rh = (ru.hostname or "").lower()
        rp = ru.port or (443 if request.scheme == "https" else 80)
    except ValueError:
        return False
    if op != rp:
        return False
    return oh == rh or (oh in ("127.0.0.1", "localhost", "::1") and rh in ("127.0.0.1", "localhost", "::1"))


def _bad_path(path):
    raw = str(path or "")
    if "\\" in raw or "\r" in raw or "\n" in raw:
        return True
    parts = [urllib.parse.unquote(seg) for seg in raw.split("/")]
    return any(seg == ".." or "\\" in seg or "/" in seg for seg in parts)


@app.before_request
def _guard():
    ra = request.remote_addr or ""
    if ra not in ("127.0.0.1", "::1") and not ra.startswith("127."):
        return ("Solo locale", 403)
    if not _valid_local_host(request.headers.get("Host", "")):
        return jsonify({"error": "Intestazione Host non consentita."}), 403
    if _bad_path(request.path):
        return jsonify({"error": "Percorso non valido."}), 400
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if not _addon_cors_allowed():
            sfs = (request.headers.get("Sec-Fetch-Site") or "").strip().lower()
            if sfs in ("cross-site", "same-site"):
                return jsonify({"error": "Richiesta da un altro sito o porta bloccata."}), 403
            origin = request.headers.get("Origin")
            if origin and not _origin_matches_request(origin):
                return jsonify({"error": "Richiesta da un sito o porta esterni bloccata."}), 403
    elif request.path.startswith("/api/addons/v1/"):
        origin = (request.headers.get("Origin") or "").strip()
        if origin and not _origin_matches_request(origin) and not _addon_cors_allowed():
            return jsonify({"error": "Richiesta da un altro sito bloccata."}), 403
    return None


@app.route("/favicon.ico")
def favicon():
    return send_file(os.path.join(BASE_DIR, "favicon.ico"), mimetype="image/x-icon", max_age=86400)


@app.route("/api/status")
def status():
    # usato da germano_desktop per sapere che il pannello e' pronto
    return jsonify({"service": "germano-client-ui", "version": APP_VERSION})


@app.route("/")
def index():
    with open(os.path.join(REMOTE_DIR, "remote.html"), encoding="utf-8") as f:
        page = f.read().replace("{{ version }}", APP_VERSION)
    # stessa pagina del server, in modalita' Germano Client (collegamento al server, ricerca in rete, aggiornamenti)
    page = page.replace('<script src="/static/harness.js', '<script>window.GERMANO_CLIENT = true;</script>\n'
                        '<script src="/static/harness.js', 1)
    return Response(page, mimetype="text/html")


@app.route("/static/<name>")
def static_file(name):
    if name not in STATIC_FILES:
        return ("Non trovato", 404)
    return send_file(os.path.join(REMOTE_DIR, name), max_age=0)


@app.route("/guide")
def guide():
    """Guida offline (la stessa dell'installer), anche dentro la scheda «Guida» del pannello."""
    return send_file(os.path.join(BASE_DIR, "GUIDA_OFFLINE.html"), mimetype="text/html", max_age=0)


# ------------------------------------------------------------------ collegamento al server
@app.route("/client/config", methods=["GET", "POST"])
def client_config():
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        cfg = client.load_config()
        try:
            s = (data.get("server") or "").strip()
            if s:
                base, tok = client.parse_server(s)
                if base != (cfg.get("server_url") or ""):
                    cfg["token"], cfg["user"] = (tok or ""), ""    # sessione legata al server precedente
                cfg["server_url"] = base
            else:
                cfg["server_url"] = ""
            cfg.setdefault("discovery_port", client.discovery.DEFAULT_PORT)
            client.save_config(cfg)
        except client.ClientError as e:
            return jsonify({"status": "error", "message": str(e)}), 400
        with _lock:
            _verified["base"] = None
    cfg = client.load_config()
    return jsonify({"server_url": cfg.get("server_url") or "", "user": cfg.get("user") or "",
                    "logged_in": bool(cfg.get("token"))})


@app.route("/client/discover")
def client_discover():
    try:
        found = client.discover_servers(timeout=2.0)
    except Exception as e:  # noqa: BLE001
        return jsonify({"status": "error", "message": str(e)}), 500
    return jsonify({"servers": [{"name": s.get("name"), "url": f"http://{s['ip']}:{s['port']}",
                                 "version": s.get("version"), "engine_ready": bool(s.get("engine_ready")),
                                 "auth_required": bool(s.get("auth_required", s.get("token_required")))}
                                for s in found]})


# ------------------------------------------------------------------ preferenze dell'interfaccia del client
@app.route("/client/prefs", methods=["GET", "POST"])
def client_prefs():
    """Assistente interattivo «Occhialoni» (2.00, turno 42): preferenza salvata in client_config.json. Rotta propria:
    /client/config azzererebbe l'indirizzo del server se ricevesse un corpo senza «server»."""
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict) or not isinstance(data.get("enable_assistant"), bool):
            return jsonify({"status": "error", "message": "enable_assistant (true/false) richiesto."}), 400
        cfg = client.load_config()
        cfg["enable_assistant"] = data["enable_assistant"]
        try:
            client.save_config(cfg)
        except client.ClientError as e:
            return jsonify({"status": "error", "message": str(e)}), 400
    cfg = client.load_config()
    return jsonify({"status": "success", "enable_assistant": cfg.get("enable_assistant", True) is not False})


# ------------------------------------------------------------------ aggiornamenti silenziosi del client
@app.route("/client/update/status")
def client_update_status():
    return jsonify(UPDATER.snapshot())


@app.route("/client/update/check", methods=["POST"])
def client_update_check():
    UPDATER.request_check()
    return jsonify({"status": "success"})


@app.route("/client/update/settings", methods=["POST"])
def client_update_settings():
    data = request.get_json(silent=True) or {}
    cfg = client.load_config()
    for k in ("check_updates", "auto_update"):
        if k in data:
            cfg[k] = bool(data[k])
    try:
        client.save_config(cfg)
    except client.ClientError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    return jsonify(UPDATER.snapshot())


@app.route("/client/update/install", methods=["POST"])
def client_update_install():
    """«Riavvia per aggiornare»: l'installer aggiorna il client in pochi secondi e lo riapre."""
    try:
        how = UPDATER.launch_install()
    except client_updater.UpdateError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    if how == "opened":
        return jsonify({"status": "success", "how": how})

    def shutdown():
        time.sleep(1.0)
        os._exit(10)   # codice 10 = aggiornamento in corso: il lanciatore chiude la finestra senza errori
    threading.Thread(target=shutdown, daemon=True).start()
    return jsonify({"status": "success", "how": how})


# ------------------------------------------------------------------ inoltro al Germano Server
def _server():
    """(base del server verificato come Germano Server, token di sessione). Solleva ClientError."""
    base, _origin = client.resolve_server(argparse.Namespace(server=None, token=None), non_interactive=True)
    tok = client.load_config().get("token") or ""
    with _lock:
        fresh = _verified["base"] == base and time.time() - _verified["at"] < 30
    if not fresh:
        client.check_server(base, tok, timeout=6.0)        # solleva ClientError se non e' un Germano Server
        with _lock:
            _verified.update(base=base, at=time.time())
    return base, tok


def _headers(tok):
    headers = {k: v for k, v in request.headers.items() if k in _FORWARD}
    if tok:
        headers["X-Germano-Auth"] = tok
    return headers


LONG_TIMEOUT = 4 * 3600      # file elaborati dal server: una registrazione audio lunga richiede decine di minuti


def _forward(path, body=None, extra_json=None, response_headers=None):
    try:
        base, tok = _server()
    except client.ClientError as e:
        return None, jsonify({"status": "error", "error": str(e), "message": str(e)}), 502
    headers = _headers(tok)
    data = body if body is not None else (request.get_data() if request.method != "GET" else None)
    if extra_json is not None:
        data = json.dumps(extra_json, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    url = base + path + (("?" + request.query_string.decode("latin-1")) if request.query_string else "")
    timeout = LONG_TIMEOUT if path.endswith(("/anonymize_file", "/restore_file")) else 900
    try:
        st, raw = client._request(request.method, url, data=data, headers=headers, timeout=timeout,
                                  response_headers=response_headers)
    except client.ClientError as e:
        return None, jsonify({"status": "error", "error": str(e), "message": str(e)}), 502
    return (st, raw), None, None


# Niente «defaults» nelle rotte: con piu' rotte dello stesso endpoint e gli stessi valori predefiniti Werkzeug
# reindirizzerebbe una all'altra (redirect_defaults: /targets finirebbe su /models).
@app.route("/api/remote/v1/<path:sub>", methods=["GET", "POST"])
@app.route("/api/auth/status", methods=["GET"])
@app.route("/api/harness/v2/targets", methods=["GET"])
@app.route("/api/harness/v2/models", methods=["GET"])
@app.route("/api/harness/v2/param_schema", methods=["GET"])
@app.route("/api/harness/v2/preview", methods=["POST"])
@app.route("/api/harness/v2/runs/<path:sub>", methods=["POST"])
def proxy_remote(sub=None):
    if sub is not None and _bad_path(sub):
        return jsonify({"status": "error", "error": "Percorso non valido."}), 400
    path = request.path
    got = {}
    res, err, code = _forward(path, response_headers=got)
    if err is not None:
        return err, code
    st, raw = res
    ctype = "application/json"
    extra = {}
    if path.endswith("/restore_file") and st == 200:
        ctype = "application/octet-stream"
        disposition = next((v for k, v in got.items() if k.lower() == "content-disposition"), None)
        if disposition:        # nome del file deciso dal server (es. un archivio RAR ripristinato torna come ZIP)
            extra["Content-Disposition"] = disposition
    return Response(raw, status=st, content_type=ctype, headers=extra)


@app.route("/api/harness/v2/run", methods=["POST"])
def proxy_harness_run():
    """Harness AI in streaming: il flusso NDJSON del server passa alla pagina man mano che arriva (Glass Window in
    tempo reale). Se la pagina interrompe la lettura, si chiude anche la connessione verso il server, che ferma
    l'esecuzione."""
    try:
        base, tok = _server()
    except client.ClientError as e:
        return jsonify({"status": "error", "error": str(e), "message": str(e)}), 502
    try:
        req = urllib.request.Request(base + "/api/harness/v2/run", data=request.get_data(), headers=_headers(tok),
                                     method="POST")
        req.add_header("User-Agent", f"GermanoClient/{APP_VERSION}")
        upstream = client._HTTP.open(req, timeout=900)
    except urllib.error.HTTPError as e:
        try:
            raw = e.read()
        except OSError:
            raw = b""
        return Response(raw, status=e.code, content_type="application/json")
    except (urllib.error.URLError, OSError) as e:
        msg = client._network_problem(getattr(e, "reason", e), base, 900)
        return jsonify({"status": "error", "error": msg, "message": msg}), 502
    except (http.client.HTTPException, ValueError) as e:
        # risposta che non e' HTTP (servizio diverso, server che si riavvia) o intestazione non valida: come in
        # client._request, un errore leggibile per la pagina invece di un 500 del pannello
        msg = f"{client._where(base)} non risponde come un Germano Server ({e.__class__.__name__})."
        return jsonify({"status": "error", "error": msg, "message": msg}), 502

    def relay():
        try:
            while True:
                chunk = upstream.read1(65536) if hasattr(upstream, "read1") else upstream.read(65536)
                if not chunk:
                    break
                yield chunk
        except (OSError, http.client.HTTPException):   # anche il flusso a blocchi troncato (IncompleteRead)
            return
        finally:
            try:
                upstream.close()
            except OSError:
                pass

    return Response(relay(), status=upstream.status, content_type=upstream.headers.get("Content-Type") or
                    "application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.route("/api/auth/login", methods=["POST"])
def proxy_login():
    data = request.get_json(silent=True) or {}
    res, err, code = _forward("/api/auth/login", extra_json={"username": data.get("username", ""),
                                                             "password": data.get("password", ""), "client": True})
    if err is not None:
        return err, code
    st, raw = res
    out = client._json(raw) or {}
    if st == 200 and out.get("token"):
        cfg = client.load_config()
        cfg["token"], cfg["user"] = out["token"], out.get("user") or ""
        try:
            client.save_config(cfg)
        except client.ClientError as e:
            return jsonify({"status": "error", "error": str(e), "message": str(e)}), 500
        return jsonify({"status": "success", "user": out.get("user")})   # il token resta nel client
    return Response(raw, status=st, content_type="application/json")


@app.route("/api/auth/logout", methods=["POST"])
def proxy_logout():
    _forward("/api/auth/logout", extra_json={})
    cfg = client.load_config()
    cfg["token"], cfg["user"] = "", ""
    try:
        client.save_config(cfg)
    except client.ClientError as e:
        return jsonify({"status": "error", "error": str(e), "message": str(e)}), 500
    return jsonify({"status": "success"})


# ------------------------------------------------------------------ estensione Chrome e plugin Microsoft Office
def _stop_office_https():
    with _office_https_lock:
        srv = _office_https_state["server"]
        _office_https_state["server"] = None
        _office_https_state["port"] = 0
        if srv is not None:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass


def _sync_office_https():
    with _office_https_lock:
        st = gaddons.get_status(edition="client", program_dir=BASE_DIR, http_port=PORT)
        if not st.get("any_office_installed"):
            _stop_office_https()
            return False
        https_port = int(st["office_https_port"])
        if _office_https_state["server"] is not None and _office_https_state["port"] == https_port:
            return True
        _stop_office_https()
        cert_path, key_path = gaddons.office_tls_paths(edition="client")
        if not (os.path.isfile(cert_path) and os.path.isfile(key_path)):
            ok, cert_path, key_path, _note = gaddons._ensure_office_tls(st["addons_root"], trust=False)
            if not ok:
                return False
        try:
            from werkzeug.serving import make_server
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(certfile=cert_path, keyfile=key_path)
            srv = make_server("127.0.0.1", https_port, app, threaded=True, ssl_context=ctx)
        except Exception:
            return False
        threading.Thread(target=srv.serve_forever, name="germano-client-office-https", daemon=True).start()
        _office_https_state["server"] = srv
        _office_https_state["port"] = https_port
        return True


@app.route("/client/addons/status", methods=["GET"])
def client_addons_status():
    st = gaddons.get_status(edition="client", program_dir=BASE_DIR, http_port=PORT)
    st["office_https_running"] = _office_https_state["server"] is not None
    st["status"] = "success"
    return jsonify(st)


@app.route("/client/addons/apply", methods=["POST"])
def client_addons_apply():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"status": "error", "message": "Richiesta JSON non valida."}), 400
    sel = {k: bool(data[k]) for k in gaddons.ADDON_KEYS if k in data}
    res = gaddons.apply_selection(sel, edition="client", program_dir=BASE_DIR, http_port=PORT)
    res["office_https_running"] = _sync_office_https()
    res["status"] = "success" if res.get("ok") else "error"
    return jsonify(res), (200 if res.get("ok") else 500)


@app.route("/client/addons/open-folder", methods=["POST"])
def client_addons_open_folder():
    data = request.get_json(silent=True) or {}
    target = "chrome" if str(data.get("target") or "chrome").lower() == "chrome" else "office"
    ok, info = gaddons.open_folder(target, edition="client")
    return jsonify({"status": "success" if ok else "error", "path": info if ok else "",
                    "message": "" if ok else info}), (200 if ok else 404)


@app.route("/client/addons/trust-cert", methods=["POST"])
def client_addons_trust_cert():
    res = gaddons.trust_office_certificate(edition="client")
    return jsonify({"status": "success" if res.get("ok") else "error", **res}), (200 if res.get("ok") else 500)


@app.route("/addons/office/<path:filename>", methods=["GET"])
def client_addons_office_asset(filename):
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
        https_port = gaddons.office_https_port(edition="client", http_port=PORT)
        xml = gaddons._render_office_manifest(open(full, "r", encoding="utf-8").read(),
                                              f"https://127.0.0.1:{https_port}/addons/office")
        return Response(xml, mimetype="application/xml")
    return send_file(full)


@app.route("/api/addons/v1/<path:_sub>", methods=["OPTIONS"])
def client_addons_v1_preflight(_sub):
    return Response(status=204)


@app.route("/api/addons/v1/info", methods=["GET", "OPTIONS"])
def client_addons_v1_info():
    if request.method == "OPTIONS":
        return Response(status=204)
    res, err, code = _forward("/api/addons/v1/info")
    if err is not None:
        return err, code
    st, raw = res
    if st == 200:
        out = client._json(raw)
        if isinstance(out, dict):
            out["edition"] = "client"
            return jsonify(out)
    return Response(raw, status=st, content_type="application/json")


@app.route("/api/addons/v1/anonymize", methods=["POST", "OPTIONS"])
def client_addons_v1_anonymize():
    if request.method == "OPTIONS":
        return Response(status=204)
    res, err, code = _forward("/api/addons/v1/anonymize")
    if err is not None:
        return err, code
    st, raw = res
    return Response(raw, status=st, content_type="application/json")


@app.route("/api/addons/v1/restore", methods=["POST", "OPTIONS"])
def client_addons_v1_restore():
    """Ripristino locale sulla sola mappa di sessione del plugin (nessuna esposizione del Vault remoto)."""
    if request.method == "OPTIONS":
        return Response(status=204)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"status": "error", "message": "Corpo JSON non valido."}), 400
    texts = data.get("texts")
    raw_map = data.get("mapping")
    if not isinstance(texts, list) or not isinstance(raw_map, dict):
        return jsonify({"status": "error", "message": "Parametri 'texts' e 'mapping' richiesti."}), 400
    tag_map = {}
    for k, v in raw_map.items():
        nk = str(k or "").strip().upper()
        if nk.startswith("[") and nk.endswith("]") and isinstance(v, str) and v:
            tag_map[nk] = v

    def _sub(m):
        return tag_map.get(m.group(0).upper(), m.group(0))

    restored = [_TAG_RE.sub(_sub, t if isinstance(t, str) else str(t or "")) for t in texts]
    return jsonify({"status": "success", "results": restored})


def main():
    import logging
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    from werkzeug.serving import run_simple
    atexit.register(_stop_office_https)
    _sync_office_https()
    UPDATER.start_background()   # controllo silenzioso, solo con la connessione a Internet segnalata dal sistema
    run_simple("127.0.0.1", PORT, app, threaded=True, use_reloader=False, use_debugger=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
