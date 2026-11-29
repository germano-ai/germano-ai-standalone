"""germano.web.bp_remote - Remote Control e Germano Client.

Generato da server.py (2.00) senza modificarne la logica: le sezioni del file unico sono diventate moduli,
nello stesso ordine. Ogni modulo riceve tutti i nomi del precedente; i riferimenti a nomi definiti piu' avanti
vengono collegati da germano/web/__init__.py dopo il caricamento. Stato riassegnabile: oggetto LIVE (state.py)."""
from .bp_auth import *  # noqa: F401,F403

# ------------------------------------------------------------------------------------------------
# Remote Control (browser della rete) e Germano Client: AI del server, chat protetta e opzioni del client.
# Le opzioni scelte dal client valgono solo per le sue richieste; con il profilo PA o lock_settings sono bloccate.
# Il ripristino dei dati usa solo le etichette di QUELLA richiesta (mai l'intero Vault).
# ------------------------------------------------------------------------------------------------
REMOTE_HISTORY_TURNS = 12
REMOTE_HISTORY_CHARS = 60_000
REMOTE_ATTACH_HISTORY = 20_000     # caratteri di ogni allegato conservati nella cronologia della conversazione


def _lock_refusal(cfg):
    if cfg.get("compliance_mode") == "PA":
        msg = _L("🔒 Bloccato dal profilo di conformità PA del Server: le regole di protezione e i filtri di privacy sono "
                 "imposti centralmente e non possono essere alterati dal client.",
                 "🔒 Locked by the Server's PA compliance profile: protection rules and privacy filters are enforced "
                 "centrally and cannot be changed by the client.")
    else:
        msg = _L("🔒 Bloccato dall'amministratore del Server (lock_settings): le opzioni di elaborazione non possono "
                 "essere modificate dal client.",
                 "🔒 Locked by the Server administrator (lock_settings): processing options cannot be changed by the "
                 "client.")
    return _Refused(403, {"status": "locked", "code": "compliance_lock", "error": msg, "message": msg})


def _client_options(raw, cfg):
    """Opzioni inviate da un client (JSON): None se assenti o identiche a quelle del server. Profilo PA o
    lock_settings: qualsiasi modifica viene respinta con 403 (Compliance Lock)."""
    if raw in (None, "", {}):
        return None
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = None
    if not isinstance(raw, dict):
        raise _Refused(400, {"status": "error", "message": _L("Opzioni non valide (JSON atteso).",
                                                                "Invalid options (JSON expected).")})
    if common.options_locked(cfg):
        if common.options_differ(raw, cfg):
            raise _lock_refusal(cfg)
        return None
    return common.validate_options(raw, cfg)


def _restore_answer(text, tag_map):
    """(risposta con i dati ripristinati, avviso | None). Se il ripristino supera il tetto anti-amplificazione di
    restore_text la risposta dell'AI non va persa: torna com'e', con le etichette, insieme al motivo (prima
    l'eccezione faceva rispondere 500 o «errore imprevisto» a risposta gia' ricevuta)."""
    if not tag_map:
        return text, None
    try:
        return restore_text(text, tag_map), None
    except ValueError as e:
        return text, str(e)


def _entity_map(entities):
    """Etichetta -> dato originale per le sole entita' di QUESTA richiesta (ripristino limitato alla richiesta)."""
    out = {}
    for e in entities or []:
        tag = normalize_tag(e.get("label") or "")
        if tag and e.get("word"):
            out[tag] = e["word"]
    return out


def _listening_ports(detected):
    from germano import ai_detect
    ports = {}
    for t in detected.get("tools") or []:
        spec = next((s for s in ai_detect.CATALOG if s["id"] == t.get("id")), None)
        if spec and spec.get("port") and t.get("listening"):
            ports[spec["port"]] = True
    return ports


def _local_models(detected):
    """{porta: [modelli installati] | None} dei servizi di modelli locali in ascolto (Ollama, LM Studio, Jan)."""
    from germano import ai_detect
    out = {}
    for t in detected.get("tools") or []:
        spec = next((s for s in ai_detect.CATALOG if s["id"] == t.get("id")), None)
        if spec and spec.get("port") and t.get("listening") and "models" in t:
            out[spec["port"]] = t.get("models")
    return out


def _runnable_tools(detected, sharing):
    """CLI che il server sa eseguire per i client (harness.PROFILES), anche se non installate: la chat le mostra
    disattivate e in grigio finche' non vengono rilevate (o finche' la condivisione e' spenta)."""
    from germano import ai_detect, harness
    by_id = {t.get("id"): t for t in detected.get("tools") or []}
    out = []
    for tid in harness.PROFILES:
        t = by_id.get(tid) or {}
        spec = next((s for s in ai_detect.CATALOG if s["id"] == tid), {})
        detected_ok = bool(t.get("detected") and t.get("path"))
        out.append({"id": tid, "name": t.get("name") or spec.get("name") or tid, "detected": detected_ok,
                    "usable": detected_ok and sharing,
                    "reason": None if detected_ok and sharing else (
                        _L("non rilevata sul server", "not detected on the server") if not detected_ok else
                        _L("condivisione delle AI disattivata sul server", "sharing of the server AIs disabled"))})
    return out


def _service_key(service_id, sharing):
    """Chiave API per un servizio: quella inviata dall'utente (intestazione, mai salvata) oppure, se l'amministratore
    condivide le AI di questo computer, quella del server."""
    key = (request.headers.get("X-Germano-Provider-Key") or "").strip()
    if key:
        if not gproviders.KEY_RE.match(key):
            raise _Refused(400, {"status": "error", "message": _L("Chiave API non valida.", "Invalid API key.")})
        return key
    return gproviders.server_key(service_id) if sharing else ""


def _parse_history(raw):
    if not raw:
        return []
    try:
        items = json.loads(raw)
    except ValueError:
        items = None
    if not isinstance(items, list):
        raise _Refused(400, {"status": "error", "message": _L("Cronologia non valida.", "Invalid history.")})
    out = []
    for it in items[-REMOTE_HISTORY_TURNS * 2:]:
        if (isinstance(it, dict) and it.get("role") in ("user", "assistant") and isinstance(it.get("text"), str)
                and it["text"].strip()):
            out.append({"role": it["role"], "text": it["text"][:REMOTE_HISTORY_CHARS]})
    total = sum(len(h["text"]) for h in out)
    while out and total > REMOTE_HISTORY_CHARS:
        total -= len(out.pop(0)["text"])
    return out


def _transcript(history, current):
    """Un solo prompt per le CLI (che non conservano la conversazione): turni precedenti + nuova richiesta."""
    if not history:
        return current
    lines = [_L("Conversazione precedente (per contesto):", "Previous conversation (for context):")]
    for h in history:
        who = _L("Utente", "User") if h["role"] == "user" else _L("Assistente", "Assistant")
        lines.append(f"{who}: {h['text']}")
    lines += ["", _L("Nuova richiesta dell'utente:", "New user request:"), current]
    return "\n".join(lines)


@app.route("/api/remote/v1/info")
def api_remote_info():
    from germano import ai_detect, harness
    cfg = common.load_config()
    local = _remote_is_local()
    enabled = _auth_enabled(cfg)
    user = None if local else _session_user()
    authorized = local or not enabled or bool(user)
    locked = common.options_locked(cfg)
    info = {
        "api": 1, "service": "germano-remote", "version": APP_VERSION,
        "server": {"name": cfg.get("server_name") or MACHINE_NAME, "mode": common.effective_operating_mode(cfg),
                   "lan": LIVE.LAN_MODE, "engine_ready": daemon_ready(), "engine_running": is_daemon_running()},
        "auth": {"enabled": enabled, "required": enabled and not local, "logged_in": authorized, "user": user,
                 "local": local},
        "profile": cfg.get("compliance_mode"), "locked": locked,
        "lock_reason": ("pa" if cfg.get("compliance_mode") == "PA" else "admin") if locked else None,
        "limits": {"attachments": STUDIO_MAX_ATTACH, "prompt_chars": STUDIO_MAX_PROMPT},
    }
    if authorized:
        sharing = bool(cfg.get("share_ai_tools"))
        detected = cached("ai_detect", AI_DETECT_TTL, ai_detect.detect)
        base = f"{request.scheme}://{request.host}"
        info.update(
            options=common.server_options(cfg), option_keys=list(common.CLIENT_OPTION_KEYS),
            masking_modes=list(common.MASKING_MODES), sharing=sharing,
            tools=harness.catalog(detected["tools"], sharing),
            runnable=_runnable_tools(detected, sharing),
            services=gproviders.describe(sharing, _listening_ports(detected), _local_models(detected)),
            detected_at=detected.get("checked_at"),
            proxy={"base": base, "openai": base + "/v1", "anthropic": base, "services": base + "/p/<servizio>/v1",
                   "session_in_url": enabled and not local})
    return jsonify(info)


@app.route("/api/remote/v1/options", methods=["POST"])
def api_remote_options():
    """Convalida le opzioni di elaborazione scelte da un client (le conserva il client stesso). Profilo PA o
    lock_settings: 403 (Compliance Lock)."""
    cfg = common.load_config()
    if common.options_locked(cfg):
        return _lock_refusal(cfg).response()
    data = request.get_json(silent=True) or {}
    raw = data.get("options", data)
    if not isinstance(raw, dict):
        return jsonify({"status": "error", "message": _L("Opzioni non valide.", "Invalid options.")}), 400
    return jsonify({"status": "success", "options": common.validate_options(raw, cfg)})


def _remote_files():
    files = [f for f in request.files.getlist("files") if f and f.filename]
    if len(files) > STUDIO_MAX_ATTACH:
        raise _Refused(413, {"status": "error", "message": _L(f"Al massimo {STUDIO_MAX_ATTACH} allegati per richiesta.",
                                                                f"At most {STUDIO_MAX_ATTACH} attachments per request.")})
    return files


@app.route("/api/remote/v1/protect", methods=["POST"])
def api_remote_protect():
    """Protegge testo e allegati (con le opzioni del client) e restituisce il testo pronto per qualsiasi AI, con le
    corrispondenze dei SOLI dati di questa richiesta (servono al client per ripristinare la risposta da se')."""
    cfg = common.load_config()
    prompt = (request.form.get("prompt") or "").strip()
    try:
        options = _client_options(request.form.get("options"), cfg)
        files = _remote_files()
        if not prompt and not files:
            raise _Refused(400, {"status": "error", "message": _L("Scrivi un testo o allega un file.",
                                                                    "Write a text or attach a file.")})
        if len(prompt) > STUDIO_MAX_PROMPT:
            raise _Refused(413, {"status": "error", "message": _L("Il testo e' troppo lungo.", "The text is too long.")})
        if not daemon_ready():
            raise _engine_blocked()
        attachments, parts = _studio_attachments(files)
        texts = ([prompt] if prompt else []) + [t for _, t in parts]
        if not texts:
            raise _no_text_in_attachments()
        results = _anonymize_many(texts, options)
    except _Refused as e:
        return e.response()
    entities = [e for r in results for e in (r.get("extracted_data") or [])]
    idx = 1 if prompt else 0
    clean_prompt = results[0]["anonymized"] if prompt else ""
    clean_attachments = [{"name": n, "anonymized": r["anonymized"]} for (n, _), r in zip(parts, results[idx:])]
    masking = (options or common.server_options(cfg))["masking"]
    _session_log(entities)
    body = {"status": "success", "protected": _studio_compose(clean_prompt, clean_attachments),
            "attachments": attachments, "entity_count": len(entities),
            "labels": sorted({e["label"] for e in entities if e.get("label")}), "masking": masking}
    if masking == "numbered":
        body["map"] = _entity_map(entities)   # solo i dati di questa richiesta, che il client stesso ha inviato
    return jsonify(body)


@app.route("/api/remote/v1/ask", methods=["POST"])
def api_remote_ask():
    """Chat protetta con un'AI del server: una CLI condivisa (tool:<id>, eseguita qui senza strumenti) o un servizio
    via API (service:<id>, con la chiave dell'utente o quella condivisa del server). Cronologia, richiesta e allegati
    vengono anonimizzati qui; la risposta torna con i dati originali di QUESTA richiesta."""
    from germano import ai_detect, harness
    cfg = common.load_config()
    target = (request.form.get("target") or "").strip().lower()
    kind, _, ident = target.partition(":")
    model = (request.form.get("model") or "").strip()
    prompt = (request.form.get("prompt") or "").strip()
    sharing = bool(cfg.get("share_ai_tools"))
    tool_info = spec = None
    key = ""
    try:
        options = _client_options(request.form.get("options"), cfg)
        history = _parse_history(request.form.get("history"))
        files = _remote_files()
        if not prompt and not files:
            raise _Refused(400, {"status": "error", "message": _L("Scrivi la richiesta.", "Write your request.")})
        if len(prompt) > STUDIO_MAX_PROMPT:
            raise _Refused(413, {"status": "error", "message": _L("Il testo e' troppo lungo.", "The text is too long.")})
        if kind == "tool":
            if not sharing:
                raise _Refused(403, {"status": "error", "message": _L(
                    "Questo server non condivide le sue AI: l'amministratore puo' attivarle in Impostazioni > Accesso "
                    "dalla rete («Condividi le AI di questo computer»).",
                    "This server does not share its AIs: the administrator can enable them in Settings > Network "
                    "access («Share this computer's AIs»).")})
            if ident not in harness.PROFILES:
                reason = harness.NOT_REMOTE.get(ident)
                raise _Refused(404, {"status": "error", "message": _L(f"«{ident}» non e' eseguibile dal server",
                                                                        f"«{ident}» cannot be run by the server")
                                     + (f": {reason}." if reason else ".")})
            tool_info = next((t for t in cached("ai_detect", AI_DETECT_TTL, ai_detect.detect)["tools"] if t.get("id") == ident),
                             None)
            if not tool_info or not tool_info.get("detected") or not tool_info.get("path"):
                raise _Refused(404, {"status": "error", "message": _L(f"{ident} non e' installata su questo server.",
                                                                        f"{ident} is not installed on this server.")})
            if not harness.valid_model(model):
                raise _Refused(400, {"status": "error", "message": _L("Nome del modello non valido.",
                                                                        "Invalid model name.")})
        elif kind == "service":
            spec = gproviders.get(ident)
            if not spec:
                raise _Refused(404, {"status": "error", "message": _L("Servizio sconosciuto.", "Unknown service.")})
            key = _service_key(ident, sharing)
            if not spec.get("local") and not key:
                raise _Refused(400, {"status": "error", "code": "key_needed", "message": _L(
                    f"Serve la chiave API di {spec['name']}: inseriscila nel Remote Control (resta su questo dispositivo "
                    "e non viene salvata dal server).",
                    f"The {spec['name']} API key is needed: enter it in the Remote Control (it stays on this device and "
                    "is not saved by the server).")})
            if not model or not gproviders.MODEL_RE.match(model):
                raise _Refused(400, {"status": "error", "message": _L("Indica il modello da usare.",
                                                                        "Enter the model to use.")})
            if spec.get("local"):
                # modelli locali: solo quelli rilevati (in ascolto e installati), come nel selettore della chat
                det = cached("ai_detect", AI_DETECT_TTL, ai_detect.detect)
                port = spec.get("port")
                if not _listening_ports(det).get(port):
                    raise _Refused(409, {"status": "error", "code": "not_detected", "message": _L(
                        f"{spec['name']} non e' in esecuzione sul server.", f"{spec['name']} is not running on the server.")})
                installed = _local_models(det).get(port)
                if isinstance(installed, list) and model not in installed:
                    raise _Refused(409, {"status": "error", "code": "not_detected", "message": _L(
                        f"Il modello «{model}» non e' installato in {spec['name']} sul server.",
                        f"The model «{model}» is not installed in {spec['name']} on the server.")})
        else:
            raise _Refused(400, {"status": "error", "message": _L("Scegli un'AI.", "Choose an AI.")})
        if not daemon_ready():
            raise _engine_blocked()
        attachments, parts = _studio_attachments(files)
        texts = [h["text"] for h in history] + [prompt or " "] + [t for _, t in parts]
        results = _anonymize_many(texts, options)
    except _Refused as e:
        return e.response()
    entities = [e for r in results for e in (r.get("extracted_data") or [])]
    n = len(history)
    protected_history = [{"role": h["role"], "text": results[i]["anonymized"]} for i, h in enumerate(history)]
    clean_prompt = results[n]["anonymized"].strip() if prompt else ""
    clean_attachments = [{"name": nm, "anonymized": r["anonymized"]} for (nm, _), r in zip(parts, results[n + 1:])]
    current = _studio_compose(clean_prompt, clean_attachments)
    masking = (options or common.server_options(cfg))["masking"]
    t0 = time.time()
    try:
        if kind == "tool":
            transcript = _transcript(protected_history, current)
            if len(transcript) > harness.MAX_PROMPT:
                return jsonify({"status": "error", "message": _L(
                    f"Conversazione troppo lunga per {ident} (massimo {harness.MAX_PROMPT} caratteri): iniziane una nuova.",
                    f"Conversation too long for {ident} (at most {harness.MAX_PROMPT} characters): start a new one.")}), 413
            answer_protected = harness.run(ident, tool_info["path"], transcript, PORT, model=model or None)["answer"]
            target_name = tool_info.get("name") or ident
        else:
            messages = [{"role": h["role"], "content": h["text"]} for h in protected_history]
            messages.append({"role": "user", "content": current})
            answer_protected = gproviders.chat(ident, model, messages, api_key=key)
            target_name = spec["name"]
    except harness.HarnessError as e:
        msg = gglass.scrub_server_paths(gglass.redact_text(str(e)), not _remote_is_local())
        return jsonify({"status": "blocked" if e.status == 503 else "error", "message": msg}), e.status
    except gproviders.ServiceError as e:
        msg = gglass.scrub_server_paths(gglass.redact_text(str(e)), not _remote_is_local())
        return jsonify({"status": "error", "message": msg}), e.status
    _session_log(entities)
    tag_map = _entity_map(entities) if masking == "numbered" else {}
    answer, restore_note = _restore_answer(answer_protected, tag_map)
    seconds = round(time.time() - t0, 1)
    # Turno dell'utente in chiaro (i suoi dati) per la cronologia: al turno successivo viene di nuovo protetto qui
    user_text = prompt
    for nm, text in parts:
        user_text += f"\n\n----- {nm} -----\n{text[:REMOTE_ATTACH_HISTORY]}"
    common.log(f"Remote Control: {target} per {g.remote_user or request.remote_addr} ({len(current)} caratteri "
               f"protetti, {len(entities)} dati oscurati, {seconds} s).")
    body = {"status": "success", "target": target, "target_name": target_name, "model": model,
            "answer": answer, "answer_protected": answer_protected, "protected": current,
            "user_text": user_text.strip(), "attachments": attachments, "entity_count": len(entities),
            "labels": sorted({e["label"] for e in entities if e.get("label")}), "masking": masking,
            "seconds": seconds}
    if restore_note:
        body["restore_note"] = restore_note
    return jsonify(body)


@app.route("/api/remote/v1/models")
def api_remote_models():
    """Modelli offerti da un servizio (elenco del servizio: nessun dato personale)."""
    sid = (request.args.get("service") or "").strip().lower()
    if not gproviders.get(sid):
        return jsonify({"status": "error", "message": _L("Servizio sconosciuto.", "Unknown service.")}), 404
    try:
        key = _service_key(sid, bool(common.load_config().get("share_ai_tools")))
        models = gproviders.list_models(sid, key)
    except _Refused as e:
        return e.response()
    except gproviders.ServiceError as e:
        msg = gglass.scrub_server_paths(gglass.redact_text(str(e)), not _remote_is_local())
        return jsonify({"status": "error", "message": msg}), e.status
    return jsonify({"status": "success", "service": sid, "models": models})


@app.route("/api/remote/v1/token", methods=["POST"])
def api_remote_token():
    """Token per le CLI di questo dispositivo (Base URL .../g/<token>/v1), se la gestione utenti e' attiva."""
    if _remote_is_local() or not _auth_enabled():
        return jsonify({"status": "success", "needed": False, "token": ""})
    token = gauth.SESSIONS.create(g.remote_user, "cli", request.remote_addr or "")
    return jsonify({"status": "success", "needed": True, "token": token, "user": g.remote_user})


__all__ = [_n for _n in dir() if not _n.startswith("__")]
