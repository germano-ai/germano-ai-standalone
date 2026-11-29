"""germano.web.bp_auth - accesso dalla rete e gestione utenti.

Generato da server.py (2.00) senza modificarne la logica: le sezioni del file unico sono diventate moduli,
nello stesso ordine. Ogni modulo riceve tutti i nomi del precedente; i riferimenti a nomi definiti piu' avanti
vengono collegati da germano/web/__init__.py dopo il caricamento. Stato riassegnabile: oggetto LIVE (state.py)."""
from .protect import *  # noqa: F401,F403

# ------------------------------------------------------------------------------------------------
# Accesso dalla rete: gestione utenti (germano/auth.py). Le rotte di amministrazione (utenti, attivazione) NON sono
# tra quelle raggiungibili dalla rete: si usano solo dal computer del server.
# ------------------------------------------------------------------------------------------------
_CTRL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


@app.route("/api/auth/status")
def api_auth_status():
    local = _remote_is_local()
    enabled = _auth_enabled()
    user = None if local else _session_user()
    return jsonify({"enabled": enabled, "local": local, "required": enabled and not local,
                    "logged_in": local or not enabled or bool(user), "user": user, "lan": LIVE.LAN_MODE})


@app.route("/api/auth/login", methods=["POST"])
def api_auth_login():
    ip = request.remote_addr or ""
    raw_body = _read_bounded_body(32 * 1024)
    if raw_body is None:
        return jsonify({"status": "error", "code": "payload_too_large",
                        "error": _L("Richiesta troppo grande.", "Request body too large.")}), 413
    ok_slot, wait = gauth.LIMITER.begin_attempt(ip)
    if not ok_slot:
        minutes = max(1, round(wait / 60))
        resp = jsonify({"status": "error", "code": "too_many", "retry_after": wait, "error": _L(
            f"Troppi tentativi non riusciti: riprova tra {minutes} minuti.",
            f"Too many failed attempts: try again in {minutes} minutes.")})
        resp.headers["Retry-After"] = str(wait)
        return resp, 429
    try:
        if not _auth_enabled():
            return jsonify({"status": "error", "code": "auth_disabled", "error": _L(
                "Su questo Germano Server la gestione utenti non e' attiva: non serve accedere.",
                "User management is not enabled on this Germano Server: no sign-in needed.")}), 400
        try:
            data = json.loads(raw_body.decode("utf-8") or "{}") if raw_body else {}
        except (ValueError, UnicodeDecodeError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        username = _CTRL_CHARS.sub("", str(data.get("username") or ""))[:64]
        user = gauth.authenticate(username, str(data.get("password") or "")[:gauth.MAX_PASSWORD])
        if not user:
            blocked = gauth.LIMITER.failed(ip, username)
            common.log(f"Remote Control: accesso non riuscito per l'utente «{username}» da {ip}"
                       + (" (indirizzo bloccato per 10 minuti)." if blocked else "."))
            return jsonify({"status": "error", "code": "bad_credentials",
                            "error": _L("Utente o password non corretti.", "Wrong user name or password.")}), 401
        gauth.LIMITER.succeeded(ip, user)
        client = bool(data.get("client"))
        token = gauth.SESSIONS.create(user, "client" if client else "web", ip)
        kind = "Germano Client o modalita' Client" if client else "browser"
        common.log(f"Remote Control: accesso di «{user}» da {ip} ({kind}).")
        body = {"status": "success", "user": user, "expires_days": gauth.SESSION_SECONDS // 86400}
        if client:
            body["token"] = token      # Germano Client e CLI lo conservano nella propria configurazione
        resp = jsonify(body)
        if not client:                 # browser: cookie non leggibile dagli script della pagina
            resp.set_cookie(gauth.COOKIE, token, max_age=gauth.SESSION_SECONDS, httponly=True, samesite="Strict", path="/")
        return resp
    finally:
        gauth.LIMITER.end_attempt(ip)


@app.route("/api/auth/logout", methods=["POST"])
def api_auth_logout():
    tok = _session_token()
    if tok:
        gauth.SESSIONS.revoke(tok)
    resp = jsonify({"status": "success"})
    resp.delete_cookie(gauth.COOKIE, path="/", samesite="Strict")
    return resp


def _auth_admin_state():
    cfg = common.load_config()
    return {"enabled": _auth_enabled(cfg), "users": gauth.users_public(), "sessions": gauth.SESSIONS.count(),
            "locked": bool(cfg.get("lock_settings")), "min_password": gauth.MIN_PASSWORD}


def _admin_locked():
    if common.load_config().get("lock_settings"):
        return jsonify({"status": "locked", "message": _L(
            "Impostazioni bloccate dall'amministratore (lock_settings in config.json).",
            "Settings locked by the administrator (lock_settings in config.json).")}), 403
    return None


@app.route("/api/auth/users", methods=["GET", "POST"])
def api_auth_users():
    if request.method == "GET":
        return jsonify(_auth_admin_state())
    refused = _admin_locked()
    if refused:
        return refused
    data = request.get_json(silent=True) or {}
    try:
        created = gauth.set_user(data.get("username"), data.get("password"))
    except gauth.AuthError as e:
        return jsonify({"status": "error", "message": _L(e.it, e.en)}), 400
    common.log(f"Remote Control: utente «{str(data.get('username')).strip()}» "
               f"{'aggiunto' if created else 'aggiornato (nuova password)'}.")
    return jsonify({"status": "success", "created": created, **_auth_admin_state()})


@app.route("/api/auth/users/delete", methods=["POST"])
def api_auth_users_delete():
    refused = _admin_locked()
    if refused:
        return refused
    data = request.get_json(silent=True) or {}
    if not gauth.delete_user(data.get("username")):
        return jsonify({"status": "error", "message": _L("Utente non trovato.", "User not found.")}), 404
    return jsonify({"status": "success", **_auth_admin_state()})


@app.route("/api/auth/enable", methods=["POST"])
def api_auth_enable():
    refused = _admin_locked()
    if refused:
        return refused
    data = request.get_json(silent=True) or {}
    enabled = common._to_bool(data.get("enabled"), False)
    if enabled and not common.load_users():
        return jsonify({"status": "error", "message": _L("Aggiungi prima almeno un utente.",
                                                         "Add at least one user first.")}), 400
    common.save_config({"auth_enabled": enabled}, admin=True)
    gauth.SESSIONS.revoke_all()    # attivando o disattivando la gestione utenti si riparte senza sessioni aperte
    common.log("Remote Control: gestione utenti " + ("attivata." if enabled else "disattivata (accesso libero dalla rete)."))
    return jsonify({"status": "success", **_auth_admin_state()})


__all__ = [_n for _n in dir() if not _n.startswith("__")]
