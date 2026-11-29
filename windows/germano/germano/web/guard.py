"""germano.web.guard - controlli su ogni richiesta (host, rete locale, segreto locale, anti-CSRF) e intestazioni di sicurezza.

Generato da server.py (2.00) senza modificarne la logica: le sezioni del file unico sono diventate moduli,
nello stesso ordine. Ogni modulo riceve tutti i nomi del precedente; i riferimenti a nomi definiti piu' avanti
vengono collegati da germano/web/__init__.py dopo il caricamento. Stato riassegnabile: oggetto LIVE (state.py)."""
from .state import *  # noqa: F401,F403

# ------------------------------------------------------------------------------------------------
# Sicurezza: solo host locali (anti DNS-rebinding) e nessuna azione da siti web esterni (anti CSRF)
# ------------------------------------------------------------------------------------------------
_ADDON_SOURCES = frozenset(("chrome", "word", "excel", "powerpoint"))
_ADDON_EXT_ORIGIN_RE = re.compile(r"^(?:chrome-extension|moz-extension|ms-browser-extension)://[A-Za-z0-9._-]{4,128}$")
_ADDON_LOOPBACK_ORIGIN_RE = re.compile(r"^https?://(?:127\.0\.0\.1|localhost)(?::\d{1,5})?$")


def _addon_origin_valid(origin):
    o = str(origin or "").strip()
    return bool(o and (_ADDON_EXT_ORIGIN_RE.match(o) or _ADDON_LOOPBACK_ORIGIN_RE.match(o)))


def _addon_cors_allowed():
    """Origine consentita per /api/addons/v1/* (estensione Chrome e taskpane Office locali, MAI siti web esterni)."""
    if not (_remote_is_local() and request.path.startswith("/api/addons/v1/")):
        return False
    origin = (request.headers.get("Origin") or "").strip()
    if not _addon_origin_valid(origin):
        return False
    if request.method == "OPTIONS":
        return True
    src = (request.headers.get("X-Germano-Addon") or "").strip().lower()
    return src in _ADDON_SOURCES


@app.before_request
def _guard():
    if not _host_allowed(request.host):
        return jsonify({"error": _L("Host non consentito: usa l'indirizzo IP del server.",
                                    "Host not allowed: use the server's IP address.")}), 403

    if request.method not in ("GET", "HEAD", "OPTIONS"):
        limit = _route_body_limit(request.path)
        if limit is not None:
            if request.content_length is not None and request.content_length > limit:
                return _too_large_response()
            # +1: chi legge il corpo intero (get_data) riconosce il superamento e risponde 413 invece di elaborare
            # un contenuto troncato; i moduli multipart si fermano da soli con 413 (vedi _on_too_large).
            request.max_content_length = limit + 1
        if _path_matches(request.path, _FORM_TEXT_ROUTES):
            request.max_form_memory_size = _FORM_FIELD_MAX
            request.max_form_parts = _FORM_PARTS_MAX

    g.remote_user = None
    if LIVE.LOCAL_SESSION is not None and _remote_is_local():
        refused = _local_session_gate()
        if refused is not None:
            return refused
    if not _remote_is_local():
        # Richiesta da un altro computer (o dispositivo) della rete locale.
        if not LIVE.LAN_MODE:
            return jsonify({"error": _L("Germano non e' in ascolto sulla rete locale: accetta solo connessioni dal server.",
                                        "Germano is not listening on the local network: it only accepts connections "
                                        "from the server itself.")}), 403
        path = request.path
        if path == "/":
            return redirect("/remote")   # dalla rete si apre il Remote Control; la Dashboard completa e' solo sul server
        if _path_matches(path, _LAN_OPEN):
            pass  # pagine, stato senza dati personali e accesso
        elif _path_matches(path, _LAN_INTEGRATION):
            principal = _integration_principal()
            if not principal:
                resp = jsonify({"status": "error", "code": "auth_required", "auth_required": True, "error": _L(
                    "Accesso richiesto: dalla rete MCP e API v1 vogliono il token delle integrazioni (intestazione "
                    "Authorization: Bearer <token>, lo trovi nella Dashboard del server in Impostazioni > Integrazioni) "
                    "oppure la sessione di un utente.",
                    "Authentication required: from the network MCP and API v1 need the integration token (header "
                    "Authorization: Bearer <token>, shown in the server Dashboard under Settings > Integrations) or "
                    "a user session.")})
                resp.headers["WWW-Authenticate"] = 'Bearer realm="germano"'
                return resp, 401
            g.integration_principal = principal
        elif _path_matches(path, _LAN_PROTECTED):
            if _auth_enabled():
                user = _session_user()
                if not user:
                    return jsonify({"error": _L(
                        "Accesso richiesto: su questo Germano Server la gestione utenti e' attiva. Accedi con utente e "
                        "password (Remote Control nel browser, oppure «client login» da Germano Client); le CLI usano "
                        "il Base URL http://<server>:%d/g/<token>/v1 con il token della sessione." % PORT,
                        "Login required: user management is enabled on this Germano Server. Sign in with user name and "
                        "password (Remote Control in the browser, or «client login» from Germano Client); CLIs use the "
                        "Base URL http://<server>:%d/g/<token>/v1 with the session token." % PORT),
                        "auth_required": True}), 401
                g.remote_user = user
        else:
            return jsonify({"error": _L("Operazione riservata al computer del server (accessibile solo in locale).",
                                        "Operation reserved to the server computer (local access only).")}), 403

    # Anti-CSRF rigoroso (same-origin: schema + host + porta): vale per TUTTE le mutazioni (/api/*, /mcp*, /v1/*)
    # e per i flussi GET /mcp*. I client non-browser (CLI, IDE, curl, n8n, Germano Client) non inviano Origin ne'
    # Sec-Fetch-Site e continuano a funzionare; qualsiasi pagina web di un altro sito o di un'altra porta viene bloccata.
    # Unica eccezione controllata: /api/addons/v1/* da estensione Chrome/Edge o taskpane Office locale con X-Germano-Addon.
    if request.method not in ("GET", "HEAD", "OPTIONS") or _path_matches(request.path, ("/mcp",)):
        origin = request.headers.get("Origin")
        sfs = (request.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if not _addon_cors_allowed():
            if (origin and not _same_origin(origin)) or sfs in ("cross-site", "same-site"):
                return jsonify({"status": "error", "code": "origin_blocked", "error": _L(
                    "Richiesta da un'altra pagina web o porta bloccata.",
                    "Request from another web page or port blocked.")}), 403
    elif request.path.startswith("/api/addons/v1/"):
        origin = (request.headers.get("Origin") or "").strip()
        if origin and not _same_origin(origin) and not _addon_cors_allowed():
            return jsonify({"status": "error", "code": "origin_blocked", "error": _L(
                "Richiesta da un'altra pagina web bloccata.",
                "Request from another web page blocked.")}), 403
    return None


# Pagine: nessuna risorsa esterna. connect-src/img-src 'self' impediscono che un testo restituito da un'AI (mostrato
# nell'Harness) possa far partire richieste verso altri siti (es. immagini con dati nell'indirizzo).
_CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; connect-src 'self'; font-src 'self' data:; object-src 'none'; base-uri 'none'; "
        "form-action 'self'; frame-src 'self'; frame-ancestors {fa}")
_OFFICE_CSP = ("default-src 'self'; script-src 'self' https://appsforoffice.microsoft.com; "
               "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
               "connect-src 'self' http://127.0.0.1:* https://127.0.0.1:* http://localhost:* https://localhost:*; "
               "object-src 'none'; base-uri 'none'")


@app.after_request
def _headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.path.startswith(("/api/remote/", "/api/auth/", "/api/harness/", "/api/ai/assist", "/api/v1/",
                                "/api/integrations", "/api/addons/", "/mcp")):
        resp.headers["Cache-Control"] = "no-store"
    if _addon_cors_allowed():
        resp.headers["Access-Control-Allow-Origin"] = (request.headers.get("Origin") or "").strip()
        resp.headers["Vary"] = "Origin"
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Germano-Addon, X-Germano-Lang, X-Germano-Auth"
        resp.headers["Access-Control-Max-Age"] = "600"
    if request.path.startswith("/addons/office/"):
        resp.headers.setdefault("Content-Security-Policy", _OFFICE_CSP)
        resp.headers["Cache-Control"] = "no-store"
    if request.path in ("/", "/remote"):
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Content-Security-Policy", _CSP.format(fa="'none'"))
        resp.headers["Cache-Control"] = "no-store"
    elif request.path in ("/guide", "/guide.html"):
        # la Guida si apre anche dentro la scheda «Guida» della Dashboard e del Remote Control (stessa origine)
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("Content-Security-Policy", _CSP.format(fa="'self'"))
        resp.headers["Cache-Control"] = "no-store"
    return resp


__all__ = [_n for _n in dir() if not _n.startswith("__")]
