"""germano.web.bp_harness - Harness AI e Glass Window.

Generato da server.py (2.00) senza modificarne la logica: le sezioni del file unico sono diventate moduli,
nello stesso ordine. Ogni modulo riceve tutti i nomi del precedente; i riferimenti a nomi definiti piu' avanti
vengono collegati da germano/web/__init__.py dopo il caricamento. Stato riassegnabile: oggetto LIVE (state.py)."""
from .bp_remote import *  # noqa: F401,F403

# ------------------------------------------------------------------------------------------------
# Harness AI (0.70): conversazione in streaming con una CLI, un modello locale o un servizio via API, sempre dopo la
# protezione di Germano, con ogni passo pubblicato per la Glass Window e interrompibile. Stesse regole del Remote
# Control per chi arriva dalla rete: CLI del server solo se condivise (profilo --bare con la chiave del server), chiavi
# del server solo con la condivisione, ripristino limitato alle etichette della richiesta. Da questo computer: le CLI
# installate con l'accesso dell'utente (profilo --restricted) e le chiavi impostate qui.
# ------------------------------------------------------------------------------------------------
HARNESS_HISTORY_TURNS = 40          # turni precedenti inviati (dopo la protezione) a ogni richiesta
HARNESS_HISTORY_CHARS = 200_000
HARNESS_SYSTEM_CHARS = 20_000
HARNESS_PREVIEW_CHARS = 12_000      # anteprima della Glass Window mentre si scrive
HARNESS_ATTACH_HISTORY = 20_000     # caratteri di ogni allegato conservati nella cronologia della conversazione
# Istruzione aggiunta (visibile nella Glass Window) quando il testo contiene etichette. L'esempio [CATEGORIA_N] non e'
# un'etichetta ripristinabile: un esempio numerato vero potrebbe essere ripetuto dal modello e «ripristinato».
_LABEL_HINT = {
    "it": ("Nel testo alcuni dati personali sono stati sostituiti da Germano con etichette tra parentesi quadre, "
           "formate da una categoria e da un numero (come [CATEGORIA_N]). Trattale come segnaposto: quando servono "
           "nella risposta riportale esattamente come sono, senza modificarle, tradurle o inventarne di nuove."),
    "en": ("In the text some personal data has been replaced by Germano with tags in square brackets, made of a "
           "category and a number (like [CATEGORY_N]). Treat them as placeholders: when they are needed in the "
           "answer, repeat them exactly as they are, without changing, translating or inventing new ones."),
}
def _requester():
    return (request.remote_addr or "", g.get("remote_user"))


def _short_name(name):
    return re.sub(r"\s*\(.*\)$", "", name or "")


def _harness_targets(local, sharing, lang="it"):
    """Tutte le destinazioni dell'Harness, utilizzabili o no: le prime si scelgono, le altre restano in grigio con il
    motivo (stessa regola dei selettori del turno 21). Mai percorsi o chiavi."""
    from germano import ai_detect, harness

    def L(it, en):
        return en if lang == "en" else it
    det = cached("ai_detect", AI_DETECT_TTL, ai_detect.detect)
    tools = {t.get("id"): t for t in det.get("tools") or []}
    catalog = {s["id"]: s for s in ai_detect.CATALOG}
    out = [{"id": "protect", "kind": "protect", "enabled": True,
            "name": L("Solo protezione · copia il testo protetto", "Protection only · copy the protected text"),
            "vendor": "Germano", "param_schema": {"fields": []}}]
    runnable = set(harness.LOCAL_PROFILES) | set(harness.PROFILES)
    for tid in sorted(runnable):
        t = tools.get(tid) or {}
        spec = catalog.get(tid, {})
        detected = bool(t.get("detected") and t.get("path"))
        prof = harness.profile(tid, local)
        why = None
        if not detected:
            why = L("non rilevata su questo computer", "not detected on this computer") if local else \
                L("non rilevata sul server", "not detected on the server")
        elif not prof:
            why = L("non eseguibile dall'Harness", "not runnable by the Harness")
        elif not local and not sharing:
            why = L("condivisione delle AI disattivata sul server", "sharing of the server AIs disabled")
        elif not local and prof.get("needs") and not os.environ.get(prof["needs"]):
            why = L(f"il server non ha la chiave {prof['needs']}", f"the server has no {prof['needs']} key")
        models = list(harness.CLAUDE_MODELS) if tid == "claude-code" else []
        model_labels = None
        model_aliases = None
        agy_cat = None
        if tid == "agy" and local and t.get("path"):
            try:    # modelli rilevati da «agy models» (cache dell'assistente: avvia refresh in background se vuota)
                agy_ms = gassist.agy_status(t["path"], refresh_if_stale=True).get("models") or []
                agy_cat = harness.agy_catalog(agy_ms)
                if agy_cat:
                    models = agy_cat["models"]
                    model_labels = agy_cat["model_labels"]
                    model_aliases = agy_cat["model_aliases"]
            except Exception:
                models = []
        param_schemas = {m: harness.param_schema_for(tid, local and not _policy_locked(), model=m, catalog=agy_cat)
                         for m in models if m and m != "default"}
        item_cli = {"id": f"cli:{tid}", "kind": "cli", "tool": tid, "name": t.get("name") or spec.get("name") or tid,
                    "vendor": spec.get("vendor"), "version": t.get("version"), "enabled": why is None, "reason": why,
                    "models": models, "model_optional": True,
                    "param_schema": harness.param_schema_for(tid, local and not _policy_locked(), model=None,
                                                             catalog=agy_cat),
                    "param_schemas": param_schemas,
                    "where": L("questo computer", "this computer") if local else L("server", "server")}
        if model_labels:
            item_cli["model_labels"] = model_labels
        if model_aliases:
            item_cli["model_aliases"] = model_aliases
        out.append(item_cli)
    ports = _listening_ports(det)
    installed = _local_models(det)
    for sid, spec in gproviders.SERVICES.items():
        if not spec.get("local"):
            continue
        port = spec.get("port")
        name = _short_name(spec["name"])
        models = installed.get(port)
        if ports.get(port) and models:
            for m in models:
                if gproviders.MODEL_RE.match(m):
                    out.append({"id": f"local:{sid}|{m}", "kind": "local", "service": sid, "model": m,
                                "name": f"{name} · {m}", "vendor": name, "enabled": True,
                                "param_schema": gproviders.param_schema_for(sid, m)})
        elif ports.get(port) and models is None:
            out.append({"id": f"local:{sid}", "kind": "local", "service": sid, "model": None, "name": name,
                        "vendor": name, "enabled": True, "model_required": True,
                        "param_schema": gproviders.param_schema_for(sid)})
        else:
            out.append({"id": f"local:{sid}", "kind": "local", "service": sid, "name": name, "vendor": name,
                        "enabled": False, "reason": (L("nessun modello installato", "no model installed")
                                                     if ports.get(port) else L("non in esecuzione", "not running")),
                        "param_schema": gproviders.param_schema_for(sid)})
    for sid, spec in gproviders.SERVICES.items():
        if spec.get("local"):
            continue
        server_key = bool(gproviders.server_key(sid)) and (local or sharing)
        cmodels = list(spec.get("models", ()))
        item = {"id": f"cloud:{sid}", "kind": "cloud", "service": sid, "name": spec["name"], "vendor": _short_name(spec["name"]),
                "enabled": True, "key": "server" if server_key else "user", "models": cmodels,
                "model_required": True, "formats": [f for f in ("openai", "anthropic") if spec.get(f)],
                "param_schema": gproviders.param_schema_for(sid, cmodels[0] if cmodels else None),
                "param_schemas": {m: gproviders.param_schema_for(sid, m) for m in cmodels}}
        if local and server_key:
            item["key_vars"] = list(spec.get("keys", ()))
        out.append(item)
    for tid, spec in catalog.items():
        if tid in runnable or spec.get("kind") == "service" and tid in ("ollama", "lm-studio", "jan"):
            continue
        t = tools.get(tid) or {}
        detected = bool(t.get("detected"))
        alt = gproviders.get(spec.get("service"))
        if not detected:
            why = L("non rilevata", "not detected")
        elif spec.get("kind") == "app":
            why = L("applicazione grafica: non passa da Germano", "desktop app: it does not go through Germano")
        elif spec.get("kind") == "service":
            why = L("modelli locali: collegali al Proxy come servizio compatibile OpenAI",
                    "local models: connect them to the Proxy as an OpenAI-compatible service")
        else:
            why = L("agente che eseguirebbe comandi: Germano non lo avvia nell'Harness (usalo con il Proxy)",
                    "agent that would run commands: Germano does not start it in the Harness (use it with the Proxy)")
        if detected and alt and not alt.get("local"):
            why += L(f"; per gli stessi modelli usa «{_short_name(alt['name'])}»",
                     f"; for the same models use «{_short_name(alt['name'])}»")
        out.append({"id": f"other:{tid}", "kind": "other", "tool": tid, "name": t.get("name") or spec.get("name") or tid,
                    "vendor": spec.get("vendor"), "enabled": False, "reason": why, "detected": detected,
                    "alt": f"cloud:{spec['service']}" if detected and alt and not alt.get("local") else None})
    if local:
        # Assistente di configurazione (solo per chi usa questo computer): pulsante contestuale accanto alle voci
        # («Installa CLI», «Avvia», «Recupera chiave», «Configura»), modelli di agy e modelli gia' sul disco.
        try:
            gassist.annotate(out, det.get("tools") or [], lang)
        except Exception as e:
            common.log(f"Assistente AI: annotazione non riuscita ({type(e).__name__}: {e})")
    return out, det.get("checked_at")


@app.route("/api/harness/v2/targets")
def api_harness_targets():
    """Destinazioni dell'Harness AI (rilevamento automatico: le pagine lo chiedono ogni 12 secondi)."""
    if request.args.get("refresh") in ("1", "true", "yes"):
        _cache.pop("ai_detect", None)
    cfg = common.load_config()
    local = _remote_is_local()
    sharing = bool(cfg.get("share_ai_tools"))
    targets, checked = _harness_targets(local, sharing, _lang())
    return jsonify({"api": 2, "local": local, "sharing": sharing, "targets": targets, "detected_at": checked,
                    "engine": {"ready": daemon_ready(), "running": is_daemon_running()},
                    "profile": cfg.get("compliance_mode"), "locked": common.options_locked(cfg),
                    "masking": common.server_options(cfg)["masking"], "label_hint": True,
                    "limits": {"attachments": STUDIO_MAX_ATTACH, "prompt_chars": STUDIO_MAX_PROMPT,
                               "history_turns": HARNESS_HISTORY_TURNS, "history_chars": HARNESS_HISTORY_CHARS,
                               "attachment_bytes": ATTACH_MAX_BYTES, "preview_chars": HARNESS_PREVIEW_CHARS}})


def _harness_history(raw):
    if not raw:
        return []
    try:
        items = json.loads(raw)
    except ValueError:
        items = None
    if not isinstance(items, list):
        raise _Refused(400, {"status": "error", "message": _L("Cronologia non valida.", "Invalid history.")})
    out = []
    for it in items[-HARNESS_HISTORY_TURNS * 2:]:
        if (isinstance(it, dict) and it.get("role") in ("user", "assistant") and isinstance(it.get("text"), str)
                and it["text"].strip()):
            out.append({"role": it["role"], "text": it["text"][:HARNESS_HISTORY_CHARS]})
    total = sum(len(h["text"]) for h in out)
    while out and total > HARNESS_HISTORY_CHARS:
        total -= len(out.pop(0)["text"])
    return out


def _anonymize_cached(texts, options, cfg, owner=None):
    """Come _anonymize_many, ma i testi gia' protetti con le stesse impostazioni (turni precedenti della
    conversazione, anteprima della Glass Window) non tornano al motore. La chiave e' isolata per utente."""
    if owner is None:
        try:
            owner = "local" if _remote_is_local() else str(_requester())
        except RuntimeError:
            owner = "local"
    sig = gglass.settings_signature(cfg, options)
    keys = [gglass.CACHE.key(t, sig, owner=owner) for t in texts]
    results = [gglass.CACHE.get(k) for k in keys]
    missing = [i for i, r in enumerate(results) if r is None]
    if missing:
        fresh = _anonymize_many([texts[i] for i in missing], options)
        for i, r in zip(missing, fresh):
            results[i] = r
            gglass.CACHE.put(keys[i], r)
    return results, len(texts) - len(missing)


def _attachments_from_bytes(items, op=None):
    """[(nome, bytes | None, dimensione)] -> (descrizione degli allegati, [(nome, testo)] di quelli con testo). `op`:
    identificativo dell'esecuzione, per poter annullare nel motore una trascrizione lunga. bytes None = allegato
    troppo grande (non letto): resta fuori, con il motivo."""
    attachments, parts = [], []
    for name, data, size in items:
        safe = common.safe_filename(name)
        why = []
        text = _studio_attachment_text(name, data, op=op, why=why)
        textual = bool(text.strip())
        attachments.append({"name": safe, "size": size, "chars": len(text), "textual": textual})
        if why:
            attachments[-1]["note"] = why[0]
        if textual:
            parts.append((safe, text))
    return attachments, parts


def _skipped_names(attachments):
    """Allegati non inclusi, con il motivo quando c'e' (es. «nota.mp3 (registrazione troppo lunga...)»)."""
    return [a["name"] + (f" ({a['note']})" if a.get("note") else "") for a in attachments if not a["textual"]]


def _validate_harness_target(target, model, local, sharing, cfg):
    """(tipo, dettagli) della destinazione; _Refused se non utilizzabile da chi chiede."""
    from germano import ai_detect, harness
    kind, _, ident = target.partition(":")
    if target == "protect":
        return "protect", {"name": _L("Solo protezione", "Protection only")}
    if kind == "cli":
        prof = harness.profile(ident, local)
        if not prof:
            reason = harness.NOT_REMOTE.get(ident)
            raise _Refused(404, {"status": "error", "message": _L(f"«{ident[:40]}» non e' eseguibile dall'Harness",
                                                                    f"«{ident[:40]}» cannot be run by the Harness")
                                 + (f": {reason}." if reason and not local else ".")})
        if not local and not sharing:
            raise _Refused(403, {"status": "error", "message": _L(
                "Questo server non condivide le sue AI: l'amministratore puo' attivarle in Impostazioni > Modalita' e "
                "rete («Condividi le AI di questo computer»).",
                "This server does not share its AIs: the administrator can enable them in Settings > Mode and "
                "network («Share this computer's AIs»).")})
        info = next((t for t in cached("ai_detect", AI_DETECT_TTL, ai_detect.detect)["tools"] if t.get("id") == ident),
                    None)
        if not info or not info.get("detected") or not info.get("path") or not ai_detect.runnable(info["path"]):
            raise _Refused(404, {"status": "error", "code": "not_detected", "message": _L(
                f"{ident} non e' installata (o non eseguibile) su questo computer." if local else f"{ident} non e' installata sul server.",
                f"{ident} is not installed (or not runnable) on this computer." if local else f"{ident} is not installed on the server.")})
        if not harness.valid_model(model):
            raise _Refused(400, {"status": "error", "message": _L("Nome del modello non valido.", "Invalid model name.")})
        return "cli", {"tool": ident, "info": info, "profile": prof, "name": info.get("name") or ident}
    if kind in ("local", "cloud"):
        sid, _, fixed = ident.partition("|")
        spec = gproviders.get(sid)
        if not spec or bool(spec.get("local")) != (kind == "local"):
            raise _Refused(404, {"status": "error", "message": _L("Servizio sconosciuto.", "Unknown service.")})
        model = fixed or model
        if not model or not gproviders.MODEL_RE.match(model):
            raise _Refused(400, {"status": "error", "code": "model_needed", "message": _L(
                "Indica il modello da usare.", "Enter the model to use.")})
        key = ""
        if kind == "local":
            det = cached("ai_detect", AI_DETECT_TTL, ai_detect.detect)
            port = spec.get("port")
            if not _listening_ports(det).get(port):
                raise _Refused(409, {"status": "error", "code": "not_detected", "message": _L(
                    f"{_short_name(spec['name'])} non e' in esecuzione.", f"{_short_name(spec['name'])} is not running.")})
            installed = _local_models(det).get(port)
            if isinstance(installed, list) and model not in installed:
                raise _Refused(409, {"status": "error", "code": "not_detected", "message": _L(
                    f"Il modello «{model}» non e' installato in {_short_name(spec['name'])}.",
                    f"The model «{model}» is not installed in {_short_name(spec['name'])}.")})
        else:
            key = (request.headers.get("X-Germano-Provider-Key") or "").strip()
            if key and not gproviders.KEY_RE.match(key):
                raise _Refused(400, {"status": "error", "message": _L("Chiave API non valida.", "Invalid API key.")})
            if not key and (local or sharing):
                key = gproviders.server_key(sid)
            if not key:
                raise _Refused(400, {"status": "error", "code": "key_needed", "message": _L(
                    f"Serve la chiave API di {spec['name']}: inseriscila nelle Impostazioni (resta su questo dispositivo).",
                    f"The {spec['name']} API key is needed: enter it in Settings (it stays on this device).")})
        return kind, {"service": sid, "spec": spec, "model": model, "key": key, "name": _short_name(spec["name"])}
    raise _Refused(400, {"status": "error", "message": _L("Scegli un'AI.", "Choose an AI.")})


@app.route("/api/harness/v2/run", methods=["POST"])
def api_harness_run_v2():
    """Esegue una richiesta dell'Harness e restituisce un flusso NDJSON di eventi per la pagina e la Glass Window:
    start, original, phase, entities, sanitized, payload, gate (revisione), delta, thinking, usage, frame, cli,
    ping, done | aborted | error. Gli errori di validazione arrivano prima del flusso, come JSON con lo stato HTTP."""
    from germano import harness
    cfg = common.load_config()
    local = _remote_is_local()
    sharing = bool(cfg.get("share_ai_tools"))
    lang = _lang()
    target = (request.form.get("target") or "").strip()[:200]
    model = (request.form.get("model") or "").strip()[:128]
    prompt = (request.form.get("prompt") or "").strip()
    system = (request.form.get("system") or "").strip()[:HARNESS_SYSTEM_CHARS]
    review = request.form.get("review") in ("1", "true")
    raw_frames = request.form.get("raw_frames") in ("1", "true")
    label_hint = request.form.get("label_hint", "1") not in ("0", "false")
    raw_params = (request.form.get("params") or "").strip()
    try:
        options = None if local else _client_options(request.form.get("options"), cfg)
        history = _harness_history(request.form.get("history"))
        files = _remote_files()
        if not prompt and not files:
            raise _Refused(400, {"status": "error", "message": _L("Scrivi la richiesta.", "Write your request.")})
        if len(prompt) > STUDIO_MAX_PROMPT:
            raise _Refused(413, {"status": "error", "message": _L("Il testo e' troppo lungo.", "The text is too long.")})
        kind, dest = _validate_harness_target(target, model, local, sharing, cfg)
        # Parametri del modello/CLI (turno 31): whitelist rigorosa; le opzioni locali (permessi, strumenti) sono
        # vietate a chi arriva dalla rete (403), i valori non validi danno 400 prima di qualsiasi invio.
        params_in = {}
        if raw_params:
            if len(raw_params) > 4000:
                raise _Refused(400, {"status": "error", "message": _L("Parametri troppo lunghi.",
                                                                      "Parameters too long.")})
            try:
                params_in = json.loads(raw_params)
            except ValueError:
                params_in = None
            if not isinstance(params_in, dict):
                raise _Refused(400, {"status": "error", "message": _L(
                    "Parametri non validi: serve un oggetto JSON.", "Invalid parameters: a JSON object is needed.")})
        eff_model = dest.get("model") or model
        agy_cat = None
        if kind == "cli" and dest["tool"] == "agy" and local and dest.get("info", {}).get("path"):
            try:
                agy_ms = gassist.agy_status(dest["info"]["path"], refresh_if_stale=False).get("models") or []
                agy_cat = harness.agy_catalog(agy_ms)
            except Exception:
                agy_cat = None
        try:
            if kind == "cli":
                params = harness.validate_params(dest["tool"], params_in, local, model=eff_model, catalog=agy_cat,
                                                 policy_locked=common.options_locked(cfg))
            elif kind in ("cloud", "local"):
                params = gproviders.validate_params(dest["service"], params_in, model=eff_model)
            else:
                params = {}
        except harness.ParamsForbidden as e:
            raise _Refused(403, {"status": "error", "message": str(e)})
        except (harness.ParamsError, gproviders.ParamsError) as e:
            raise _Refused(400, {"status": "error", "message": str(e)})
        if not daemon_ready():
            raise _engine_blocked()
        file_items = [(f.filename,) + _attachment_data(f) for f in files]     # (nome, bytes | None, dimensione)
        run = gglass.RUNS.register(_requester(), local, target, eff_model)
        if run is None:
            raise _Refused(429, {"status": "error", "message": _L(
                "Hai gia' altre richieste in corso: attendi che finiscano o interrompile.",
                "You already have other requests in progress: wait for them to finish or stop them.")})
    except _Refused as e:
        return e.response()
    owner_key = "local" if local else str(_requester())
    ctx = {"kind": kind, "dest": dest, "target": target, "model": eff_model, "prompt": prompt,
           "system": system, "history": history, "files": file_items, "options": options, "review": review,
           "raw_frames": raw_frames, "label_hint": label_hint, "lang": lang, "cfg": cfg, "local": local,
           "owner": owner_key, "params": params, "agy_cat": agy_cat,
           "who": g.get("remote_user") or request.remote_addr}
    return Response(_harness_stream(run, ctx), mimetype="application/x-ndjson",
                    headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no", "X-Germano-Run": run.id})


def _harness_stream(run, ctx):
    from germano import harness
    lang = ctx["lang"]

    def L(it, en):
        return en if lang == "en" else it

    def ev(etype, **data):
        data["type"] = etype
        data.setdefault("t", run.elapsed_ms())
        return gglass.ndjson(data)

    def aborted_event():
        run.phase = "aborted"
        msg = gglass.ABORT_EN if lang == "en" else gglass.ABORT_IT
        detail = (L(f"Interrotta durante la risposta: {run.received} caratteri ricevuti prima dell'interruzione.",
                    f"Stopped while answering: {run.received} characters received before the stop.")
                  if run.transmitted else
                  L("Interrotta prima dell'invio: nessun dato e' stato trasmesso al servizio di AI.",
                    "Stopped before sending: no data was transmitted to the AI service."))
        when = "dopo l'invio" if run.transmitted else "prima dell'invio"
        common.log(f"Harness: richiesta interrotta dall'utente ({when}, {run.target}).")
        return ev("aborted", message=msg, detail=detail, transmitted=run.transmitted, received=run.received,
                  reason=run.reason or "user")

    kind, dest, cfg = ctx["kind"], ctx["dest"], ctx["cfg"]
    scrub = not ctx["local"]
    t0 = time.time()
    _THREAD_LANG.value = lang            # il flusso gira dopo la fine della richiesta: vedi _lang()
    try:
        yield ev("start", run_id=run.id, target=ctx["target"], target_name=dest.get("name"), kind=kind,
                 model=ctx["model"] or None, local=ctx["local"], review=ctx["review"], version=APP_VERSION)
        yield ev("original", prompt=gglass.cap(ctx["prompt"]), system=gglass.cap(ctx["system"]),
                 history=[{"role": h["role"], "chars": len(h["text"])} for h in ctx["history"]],
                 attachments=[{"name": common.safe_filename(n), "size": size} for n, _b, size in ctx["files"]])
        # ---------------------------------------------------------------- protezione con il motore di Germano
        run.phase = "protecting"
        yield ev("phase", phase="protecting")
        box = {}

        def protect():
            _THREAD_LANG.value = lang
            try:
                attachments, parts = _attachments_from_bytes(ctx["files"], op=run.id)
                system_text = ctx["system"]
                texts = ([system_text] if system_text else []) + [h["text"] for h in ctx["history"]] + \
                        [ctx["prompt"] or " "] + [t for _, t in parts]
                results, cached_n = _anonymize_cached(texts, ctx["options"], cfg, owner=ctx.get("owner"))
                box.update(attachments=attachments, parts=parts, results=results, cached=cached_n,
                           has_system=bool(system_text))
            except _Refused as e:
                box["refused"] = e.payload
            except Exception as e:   # mai inviare nulla se la protezione non e' riuscita
                box["refused"] = {"status": "error", "message": L(f"Protezione non riuscita: {e}",
                                                                  f"Protection failed: {e}")}
        worker = threading.Thread(target=protect, name="germano-harness-protect", daemon=True)
        worker.start()
        last_ping = time.time()
        while worker.is_alive():
            worker.join(0.25)
            if run.cancelled:
                try:    # ferma anche il lavoro in corso nel motore (es. la trascrizione di un allegato audio)
                    daemon_call("/internal/cancel", {"op": run.id}, timeout=5)
                except Exception:
                    pass
                yield aborted_event()
                return
            if time.time() - last_ping > 5:
                last_ping = time.time()
                yield ev("ping", phase="protecting")
        if "refused" in box:
            run.phase = "error"
            payload = box["refused"]
            yield ev("error", status=payload.get("status") or "error", code=payload.get("code"),
                     message=payload.get("message") or payload.get("error") or "", transmitted=False)
            return
        protect_ms = round((time.time() - t0) * 1000)
        results = box["results"]
        idx = 0
        p_system = ""
        if box["has_system"]:
            p_system = results[0]["anonymized"]
            idx = 1
        n = len(ctx["history"])
        p_history = [{"role": h["role"], "text": results[idx + i]["anonymized"]} for i, h in enumerate(ctx["history"])]
        p_prompt = results[idx + n]["anonymized"].strip() if ctx["prompt"] else ""
        p_attach = [{"name": nm, "anonymized": r["anonymized"]}
                    for (nm, _), r in zip(box["parts"], results[idx + n + 1:])]
        current = _studio_compose(p_prompt, p_attach)
        entities = [e for r in results for e in (r.get("extracted_data") or [])]
        masking = (ctx["options"] or common.server_options(cfg))["masking"]
        tag_map = _entity_map(entities) if masking == "numbered" else {}
        hint = _LABEL_HINT["en" if lang == "en" else "it"] if ctx["label_hint"] and tag_map else ""
        sys_out = "\n\n".join(x for x in (hint, p_system) if x)
        _session_log(entities, "/api/harness/v2/run")
        cur_entities = [e for r in results[idx + n:] for e in (r.get("extracted_data") or [])]
        yield ev("entities", items=gglass.public_entities(cur_entities, "request"),
                 history_items=gglass.public_entities([e for r in results[:idx + n] for e in (r.get("extracted_data") or [])],
                                                      "history"),
                 count=len(cur_entities), total=len(entities), masking=masking, protect_ms=protect_ms,
                 cached=box["cached"], map=tag_map,
                 system2=gglass.public_system2([d for r in results[idx + n:] for d in (r.get("system2") or [])],
                                               "request"))
        messages = ([{"role": "system", "content": sys_out}] if sys_out else []) + \
            [{"role": h["role"], "content": h["text"]} for h in p_history] + [{"role": "user", "content": current}]
        yield ev("sanitized", system=gglass.cap(sys_out), hint=bool(hint),
                 messages=gglass.cap_obj(messages), current=gglass.cap(current),
                 attachments=[{"name": a["name"], "text": gglass.cap(a["anonymized"], 60_000)} for a in p_attach],
                 skipped=_skipped_names(box["attachments"]))
        user_text = ctx["prompt"]
        for nm, text in box["parts"]:
            user_text += f"\n\n----- {nm} -----\n{text[:HARNESS_ATTACH_HISTORY]}"
        if kind == "protect":
            run.phase = "done"
            common.log(f"Harness: testo protetto per {ctx['who']} ({len(current)} caratteri, {len(cur_entities)} dati "
                       "oscurati, nessun invio).")
            yield ev("done", protect_only=True, protected=gglass.cap(current), answer="", answer_protected="",
                     elapsed_ms=run.elapsed_ms(), protect_ms=protect_ms, entity_count=len(cur_entities),
                     user_text=user_text.strip(), masking=masking)
            return
        # ---------------------------------------------------------------- payload esatto
        scope = "run-" + run.id
        if kind == "cli":
            # Le CLI non conservano la conversazione: istruzioni, turni precedenti e richiesta in un solo testo, che
            # passa dallo standard input (mai tra gli argomenti, vedi germano/harness.py).
            cli_prof = dest.get("profile") or {}
            prm = ctx.get("params") or {}
            agy_yolo = dest["tool"] == "agy" and harness.agy_allow_tools(prm, ctx["local"])
            lines = []
            if cli_prof.get("no_tools_hint") and not agy_yolo:
                # In modalita' strict agy non ha un'opzione per togliere tutti gli strumenti: lo si chiede (visibile
                # nella Glass Window) e Germano interrompe comunque la risposta al primo strumento annunciato.
                sys_out = "\n\n".join(x for x in (L(
                    "Rispondi solo con testo, direttamente: non usare strumenti (file, comandi, browser, ricerche web, "
                    "MCP o sotto-agenti).", "Answer with text only, directly: do not use tools (files, commands, "
                    "browser, web searches, MCP or subagents)."), sys_out) if x)
            if sys_out:
                lines += [L("Istruzioni per l'assistente:", "Instructions for the assistant:"), sys_out, ""]
            if p_history:
                lines.append(L("Conversazione precedente (per contesto):", "Previous conversation (for context):"))
                for h in p_history:
                    who = L("Utente", "User") if h["role"] == "user" else L("Assistente", "Assistant")
                    lines.append(f"{who}: {h['text']}")
                lines += ["", L("Nuova richiesta dell'utente:", "New user request:")]
            transcript = "\n".join(lines + [current]) if lines else current
            if len(transcript) > harness.MAX_PROMPT:
                yield ev("error", status="error", transmitted=False, message=L(
                    f"Conversazione troppo lunga per {dest['name']} (massimo {harness.MAX_PROMPT} caratteri): "
                    "iniziane una nuova.", f"Conversation too long for {dest['name']} (at most {harness.MAX_PROMPT} "
                    "characters): start a new one."))
                return
            prof, argv = harness.command_line(dest["tool"], dest["info"]["path"], ctx["model"] or None, ctx["local"],
                                              params=prm, catalog=ctx.get("agy_cat"))
            if not prof:
                yield ev("error", status="error", transmitted=False,
                         message=L("Modello non valido per la CLI.", "Invalid model for the CLI."))
                return
            shown = [os.path.basename(argv[0])] + [gglass.cap(a, 2000) for a in argv[1:]]
            # trasparenza: con permessi o strumenti sbloccati (solo in locale) la Glass Window evidenzia la modalita' YOLO.
            if dest["tool"] == "agy":
                advanced = agy_yolo
                warn = L("Modalita' permissiva attiva per QUESTA richiesta (--dangerously-skip-permissions / "
                         "strumenti abilitati): agy parla direttamente con Google senza Proxy e i suoi strumenti "
                         "girano come te su questo computer. Alla prossima richiesta torna «strict» (solo testo).",
                         "Permissive mode active for THIS request (--dangerously-skip-permissions / tools enabled): "
                         "agy talks directly to Google without the Proxy and its tools run as you on this computer. "
                         "The next request goes back to «strict» (text only).") if advanced else None
            else:
                advanced = bool(prm.get("skip_permissions") or prm.get("tools_mode") == "default"
                                or prm.get("permission_mode") not in (None, "restricted"))
                warn = L("Modalita' permissiva attiva per QUESTA richiesta: il profilo chiuso «restricted» e' "
                         "disattivato (strumenti della CLI o permessi senza conferma). Il Proxy di Germano protegge "
                         "solo le chiamate al modello: comandi, file e connessioni degli strumenti della CLI girano "
                         "come te su questo computer e NON passano dal Proxy.",
                         "Permissive mode active for THIS request: the safe «restricted» profile is off (CLI tools "
                         "or permissions without prompts). The Germano Proxy protects the model calls only: "
                         "commands, files and connections made by the CLI tools run as you on this computer and do "
                         "NOT go through the Proxy.") if advanced else None
            if prof.get("direct"):
                agy_note = (
                    L(f"La CLI invia il testo qui sopra, gia' protetto da Germano, direttamente a {prof['direct']} "
                      "con l'account di Antigravity (senza Proxy), in modalita' locale YOLO con approvazione "
                      "automatica degli strumenti.",
                      f"The CLI sends the text above, already protected by Germano, directly to {prof['direct']} "
                      "with the Antigravity account (without Proxy), in local YOLO mode with automatic tool approval.")
                    if agy_yolo else
                    L(f"La CLI invia il testo qui sopra, gia' protetto da Germano, direttamente a "
                      f"{prof['direct']} con l'account di Antigravity: non passa dal Proxy, quindi le sue "
                      "istruzioni interne (circa 10.000 token con la cartella di lavoro) non sono visibili qui. "
                      "Germano la avvia senza le impostazioni dell'utente, in una cartella vuota, con tutti "
                      "gli strumenti negati, e la ferma se prova comunque a usarne uno.",
                      f"The CLI sends the text above, already protected by Germano, directly to "
                      f"{prof['direct']} with the Antigravity account: it does not go through the Proxy, so "
                      "its internal instructions (about 10,000 tokens with the working folder) are not visible "
                      "here. Germano starts it without the user's settings, in an empty folder, with every "
                      "tool denied, and stops it if it tries to use one anyway.")
                )
                yield ev("payload", transport="cli", via="direct", tool=dest["tool"], argv=shown,
                         env=harness.germano_env(prof, PORT, scope),
                         stdin=gglass.cap(harness.stdin_payload(prof, transcript).decode("utf-8")),
                         profile=L("yolo-locale", "local-yolo") if agy_yolo else
                                 ("isolato" if prof.get("isolate_home") else "sessione"),
                         params=prm or None, warning=warn, note=agy_note)
            else:
                yield ev("payload", transport="cli", via="germano", tool=dest["tool"], argv=shown,
                         env=harness.germano_env(prof, PORT, scope), stdin=gglass.cap(transcript),
                         profile="restricted" if ctx["local"] and not advanced else
                                 (L("avanzato", "advanced") if ctx["local"] else "bare"),
                         params=prm or None, warning=warn,
                         note=L("La CLI invia la richiesta al Proxy di Germano, che la anonimizza di nuovo e la inoltra: "
                                "il payload HTTP esatto compare qui appena parte.",
                                "The CLI sends the request to the Germano Proxy, which anonymizes it again and forwards "
                                "it: the exact HTTP payload appears here as soon as it leaves."))
        else:
            url, headers, body, fmt = gproviders.build_request(dest["service"], dest["model"], messages, dest["key"],
                                                               params=ctx.get("params"))
            yield ev("payload", transport="http", via="germano", format=fmt, method="POST", url=url,
                     headers=gglass.redact_headers(headers), body=gglass.cap_obj(body),
                     params=ctx.get("params") or None,
                     local_only=bool(dest["spec"].get("local")))
        # ---------------------------------------------------------------- revisione manuale (facoltativa)
        if ctx["review"]:
            run.phase = "review"
            yield ev("gate", phase="review", message=L(
                "In attesa della tua conferma nella Glass Window: nulla e' ancora stato inviato.",
                "Waiting for your confirmation in the Glass Window: nothing has been sent yet."))
            end = time.time() + gglass.REVIEW_TIMEOUT
            approved = False
            while time.time() < end:
                if run._approve.wait(5.0):
                    approved = not run.cancelled
                    break
                yield ev("ping", phase="review")
            if not approved:
                if not run.cancelled:
                    run.abort("timeout")
                yield aborted_event()
                return
            yield ev("phase", phase="approved")
        if run.cancelled:
            yield aborted_event()
            return
        # ---------------------------------------------------------------- invio e risposta in streaming
        run.phase = "transmitting"
        yield ev("phase", phase="transmitting")
        q = run.queue

        def push(kind_, data):
            if kind_ == "delta":
                q.put({"type": "delta", "text": data})
            elif kind_ == "thinking":
                q.put({"type": "thinking", "text": data})
            elif kind_ == "usage":
                q.put({"type": "usage", "usage": data})
            elif kind_ == "frame":
                q.put({"type": "frame", "text": data[:4000]})
            elif kind_ == "cli":
                q.put({"type": "cli", "line": gglass.scrub_server_paths(data, scrub)})

        def transmit():
            try:
                if run.cancelled:
                    raise gproviders.Interrupted()
                run.transmitted = True
                if kind == "cli":
                    res = harness.stream_run(dest["tool"], dest["info"]["path"], transcript, PORT, push,
                                             model=ctx["model"] or None, scope=scope, local=ctx["local"], cancel=run,
                                             params=ctx.get("params"), catalog=ctx.get("agy_cat"))
                else:
                    res = gproviders.stream_chat(dest["service"], dest["model"], messages, dest["key"], push,
                                                 cancel=run, raw_frames=ctx["raw_frames"],
                                                 request=(url, headers, body, fmt), params=ctx.get("params"))
                q.put({"type": "_end", "result": res})
            except (harness.HarnessInterrupted, gproviders.Interrupted):
                q.put({"type": "_end", "interrupted": True})
            except harness.HarnessError as e:
                msg = gglass.scrub_server_paths(gglass.redact_text(str(e)), scrub)
                q.put({"type": "_fail", "status": "blocked" if e.status == 503 else "error", "message": msg})
            except gproviders.ServiceError as e:
                msg = gglass.scrub_server_paths(gglass.redact_text(str(e)), scrub)
                q.put({"type": "_fail", "status": "error", "message": msg})
            except Exception as e:
                msg = gglass.scrub_server_paths(gglass.redact_text(
                    L(f"Errore imprevisto: {e}", f"Unexpected error: {e}")), scrub)
                q.put({"type": "_fail", "status": "error", "message": msg})
        sender = threading.Thread(target=transmit, name="germano-harness-send", daemon=True)
        sender.start()
        parts, first_ms, result, failure, usage = [], None, None, None, {}
        last_ping = time.time()
        while True:
            if run.cancelled:
                break
            try:
                item = q.get(timeout=5)
            except queue.Empty:
                if run.cancelled:
                    break
                yield ev("ping", phase=run.phase)
                last_ping = time.time()
                continue
            typ = item.get("type")
            if typ == "_wake":
                if run.cancelled:
                    break
                continue
            if typ == "_end":
                result = item
                break
            if typ == "_fail":
                failure = item
                break
            if typ == "delta":
                if first_ms is None:
                    first_ms = run.elapsed_ms()
                    run.phase = "streaming"
                    yield ev("phase", phase="streaming", first_token_ms=first_ms)
                parts.append(item["text"])
                run.received += len(item["text"])
            elif typ == "usage":
                usage = item.get("usage") or usage
            elif typ == "payload":
                item = gglass.scrub_server_paths(item, scrub)
            item.setdefault("t", run.elapsed_ms())
            yield gglass.ndjson(item)
            if time.time() - last_ping > 15:
                last_ping = time.time()
        if run.cancelled or (result and result.get("interrupted")):
            yield aborted_event()
            return
        if failure:
            run.phase = "error"
            yield ev("error", status=failure.get("status"), message=failure.get("message"), transmitted=True,
                     received=run.received, partial=gglass.cap("".join(parts)))
            return
        res = result.get("result") or {}
        answer_protected = res.get("answer") if isinstance(res.get("answer"), str) else "".join(parts)
        usage = res.get("usage") or usage
        restored_n = sum(1 for m in TAG_RE.finditer(answer_protected) if normalize_tag(m.group(0)) in tag_map)
        answer, restore_note = _restore_answer(answer_protected, tag_map)
        if restore_note:
            restored_n = 0
        run.phase = "done"
        seconds = round(time.time() - t0, 1)
        common.log(f"Harness: {ctx['target']} per {ctx['who']} ({len(current)} caratteri protetti, "
                   f"{len(cur_entities)} dati oscurati, {seconds} s).")
        extra = {"restore_note": restore_note} if restore_note else {}
        yield ev("done", answer=gglass.cap(answer), answer_protected=gglass.cap(answer_protected),
                 elapsed_ms=run.elapsed_ms(), protect_ms=protect_ms, first_token_ms=first_ms, usage=usage,
                 entity_count=len(cur_entities), restored=restored_n, chars=len(answer_protected),
                 words=len(answer_protected.split()), user_text=user_text.strip(), masking=masking,
                 target_name=dest.get("name"), model=ctx["model"] or None, **extra)
    except GeneratorExit:
        run.abort("client")        # la pagina si e' chiusa o ha interrotto la lettura: si ferma tutto
        raise
    except Exception as e:
        # Errore imprevisto (turno 26, rilievo del turno 25): prima il flusso si chiudeva senza nessun evento e la
        # pagina restava in attesa. Ora arriva sempre un evento «error», con l'indicazione se qualcosa era gia' partito.
        # Turno 37: l'invio ancora in corso (connessione con il servizio o processo della CLI) viene fermato; prima
        # proseguiva da solo, senza piu' nessuno a leggerne la risposta.
        run.abort("error")
        common.log(f"Harness: errore imprevisto ({type(e).__name__}: {e}).")
        yield ev("error", status="error", transmitted=bool(run.transmitted), message=L(
            f"Errore imprevisto di Germano ({type(e).__name__}): "
            + ("la richiesta era gia' stata inviata al servizio di AI." if run.transmitted
               else "nessun dato e' stato inviato al servizio di AI."),
            f"Unexpected Germano error ({type(e).__name__}): "
            + ("the request had already been sent to the AI service." if run.transmitted
               else "no data was sent to the AI service.")))
    finally:
        _THREAD_LANG.value = None
        gglass.RUNS.finish(run)


def _run_for_requester(rid):
    run = gglass.RUNS.get(rid)
    if run is None:
        return None, (jsonify({"status": "error", "message": _L("Richiesta non trovata (gia' conclusa?).",
                                                                 "Request not found (already finished?).")}), 404)
    if not _remote_is_local() and run.owner != _requester():
        return None, (jsonify({"status": "error", "message": _L("Richiesta di un altro utente.",
                                                                 "Request of another user.")}), 403)
    return run, None


@app.route("/api/harness/v2/runs/<rid>/abort", methods=["POST"])
def api_harness_abort(rid):
    """Interrompe subito una richiesta dell'Harness (Glass Window): prima dell'invio non parte nulla; durante la
    risposta si chiude la connessione con il servizio o si termina la CLI."""
    run, err = _run_for_requester(rid)
    if err:
        return err
    done = run.abort("user")
    return jsonify({"status": "success", "aborted": done, "transmitted": run.transmitted, "phase": run.phase,
                    "received": run.received})


@app.route("/api/harness/v2/runs/<rid>/approve", methods=["POST"])
def api_harness_approve(rid):
    """Conferma l'invio dopo la revisione del payload nella Glass Window."""
    run, err = _run_for_requester(rid)
    if err:
        return err
    if run.phase != "review":
        return jsonify({"status": "error", "message": _L("Nessuna revisione in attesa.", "No review pending.")}), 409
    run.approve()
    return jsonify({"status": "success"})


@app.route("/api/harness/v2/preview", methods=["POST"])
def api_harness_preview():
    """Anteprima della protezione mentre si scrive (Glass Window aperta): cosa verrebbe oscurato, senza inviare nulla.
    Il risultato resta in cache, cosi' all'invio quel testo non torna al motore."""
    cfg = common.load_config()
    data = request.get_json(silent=True) or {}
    text = str(data.get("text") or "")
    if not text.strip():
        return jsonify({"status": "success", "anonymized": "", "entities": [], "elapsed_ms": 0})
    if len(text) > HARNESS_PREVIEW_CHARS:
        return jsonify({"status": "skipped", "message": _L(
            f"Anteprima disponibile fino a {HARNESS_PREVIEW_CHARS} caratteri: il testo completo viene protetto all'invio.",
            f"Preview available up to {HARNESS_PREVIEW_CHARS} characters: the full text is protected when sent.")})
    if not daemon_ready():
        return _engine_blocked().response()
    t0 = time.time()
    try:
        options = None if _remote_is_local() else _client_options(data.get("options"), cfg)
        results, cached_n = _anonymize_cached([text], options, cfg)
    except _Refused as e:
        return e.response()
    r = results[0]
    payload = {"status": "success", "anonymized": r["anonymized"],
               "entities": gglass.public_entities(r.get("extracted_data") or [], "preview"),
               "system2": gglass.public_system2(r.get("system2") or [], "preview"),
               "elapsed_ms": round((time.time() - t0) * 1000)}
    if _remote_is_local():
        payload["cached"] = bool(cached_n)
    return jsonify(payload)


@app.route("/api/harness/v2/models")
def api_harness_models():
    """Modelli offerti da un servizio (elenco del servizio: nessun dato personale), con le regole delle chiavi
    dell'Harness (da questo computer anche le chiavi impostate qui)."""
    sid = (request.args.get("service") or "").strip().lower()
    spec = gproviders.get(sid)
    if not spec:
        return jsonify({"status": "error", "message": _L("Servizio sconosciuto.", "Unknown service.")}), 404
    local = _remote_is_local()
    key = (request.headers.get("X-Germano-Provider-Key") or "").strip()
    if key and not gproviders.KEY_RE.match(key):
        return jsonify({"status": "error", "message": _L("Chiave API non valida.", "Invalid API key.")}), 400
    if not key and (local or common.load_config().get("share_ai_tools")):
        key = gproviders.server_key(sid)
    try:
        models = gproviders.list_models(sid, key)
    except gproviders.ServiceError as e:
        return jsonify({"status": "error", "message": gglass.redact_text(str(e))}), e.status
    return jsonify({"status": "success", "service": sid, "models": models})


@app.route("/api/harness/v2/param_schema")
def api_harness_param_schema():
    """Schema dei parametri specifico per una coppia (destinazione, modello): usato dall'interfaccia quando
    l'utente digita un modello personalizzato o sceglie un modello caricato con «Elenca modelli»."""
    from germano import ai_detect, harness
    target = (request.args.get("target") or "").strip()
    model = (request.args.get("model") or "").strip()
    local = _remote_is_local()
    if target.startswith("cli:"):
        tid = target[4:].strip()
        if tid not in harness.LOCAL_PROFILES and tid not in harness.PROFILES:
            return jsonify({"status": "error", "message": _L("CLI sconosciuta.", "Unknown CLI.")}), 404
        if model and not harness.valid_model(model):
            return jsonify({"status": "error", "message": _L("Nome del modello non valido.", "Invalid model name.")}), 400
        agy_cat = None
        if tid == "agy" and local:
            try:
                det = cached("ai_detect", AI_DETECT_TTL, ai_detect.detect)
                t = next((x for x in (det.get("tools") or []) if x.get("id") == "agy"), None) or {}
                if t.get("path"):
                    agy_ms = gassist.agy_status(t["path"], refresh_if_stale=False).get("models") or []
                    agy_cat = harness.agy_catalog(agy_ms)
            except Exception:
                agy_cat = None
        schema = harness.param_schema_for(tid, local and not _policy_locked(), model=model or None, catalog=agy_cat)
        return jsonify({"status": "success", "target": target, "model": model or None, "param_schema": schema})
    if target.startswith(("cloud:", "local:")):
        rest = target.split(":", 1)[1]
        if "|" in rest:
            sid, fixed_m = rest.split("|", 1)
            model = model or fixed_m
        else:
            sid = rest
        sid = sid.strip().lower()
        if not gproviders.get(sid):
            return jsonify({"status": "error", "message": _L("Servizio sconosciuto.", "Unknown service.")}), 404
        if model and not gproviders.MODEL_RE.match(model):
            return jsonify({"status": "error", "message": _L("Nome del modello non valido.", "Invalid model name.")}), 400
        schema = gproviders.param_schema_for(sid, model or None)
        return jsonify({"status": "success", "target": target, "model": model or None, "param_schema": schema})
    return jsonify({"status": "error", "message": _L("Destinazione sconosciuta.", "Unknown target.")}), 404


__all__ = [_n for _n in dir() if not _n.startswith("__")]
