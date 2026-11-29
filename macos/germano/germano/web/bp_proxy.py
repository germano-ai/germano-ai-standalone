"""germano.web.bp_proxy - Proxy API per IDE e agenti.

Generato da server.py (2.00) senza modificarne la logica: le sezioni del file unico sono diventate moduli,
nello stesso ordine. Ogni modulo riceve tutti i nomi del precedente; i riferimenti a nomi definiti piu' avanti
vengono collegati da germano/web/__init__.py dopo il caricamento. Stato riassegnabile: oggetto LIVE (state.py)."""
from .bp_integrations import *  # noqa: F401,F403

# ------------------------------------------------------------------------------------------------
# Proxy API per IDE e agenti IA
# ------------------------------------------------------------------------------------------------
from germano import proxy as gproxy  # noqa: E402

_FWD_REQ_HEADERS = ("authorization", "x-api-key", "anthropic-version", "anthropic-beta", "openai-organization",
                    "openai-project", "openai-beta", "api-key", "x-goog-api-key", "accept", "user-agent",
                    "anthropic-dangerous-direct-browser-access")
_FWD_RESP_PREFIXES = ("x-ratelimit-", "anthropic-ratelimit-", "retry-after", "x-request-id", "request-id",
                      "openai-processing-ms", "openai-version", "openai-organization")
_SUFFIXES = ("/chat/completions", "/responses", "/messages", "/completions")


def _strip_suffix(url):
    url = (url or "").strip().rstrip("/")
    for s in _SUFFIXES:
        if url.endswith(s):
            return url[: -len(s)]
    return url


def _target(kind, sub):
    """Indirizzo del servizio di destinazione: quello indicato con /p/<servizio>/ oppure quelli configurati."""
    prov = request.environ.get("germano.provider")
    if prov:
        spec = gproviders.get(prov)
        if not spec:
            raise gproxy.ProxyBlock(f"Servizio «{prov[:32]}» sconosciuto per il Proxy di Germano. Servizi: "
                                    f"{', '.join(gproviders.SERVICES)}.", 404)
        fmt = "anthropic" if kind == "anthropic" else "openai"
        base = (spec.get(fmt) or "").rstrip("/")
        if not base:
            other = "/v1 (formato OpenAI)" if fmt == "anthropic" else " (formato Anthropic)"
            raise gproxy.ProxyBlock(f"{spec['name']} non offre il formato {'Anthropic' if fmt == 'anthropic' else 'OpenAI'}"
                                    f": usa .../p/{prov}{other}.", 400)
        url = base + ("/messages" + sub if kind == "anthropic" else "/responses" + sub if kind == "responses"
                      else "/chat/completions")
    else:
        cfg = common.load_config()
        base = _strip_suffix(cfg.get("target_api_url"))
        if kind == "anthropic":
            anth = _strip_suffix(cfg.get("target_anthropic_url") or "https://api.anthropic.com/v1")
            bh = _host_of(base).lower()
            if bh == "api.anthropic.com" or bh == "anthropic.com" or bh.endswith(".anthropic.com"):
                anth = base
            url = anth + "/messages" + sub
        elif kind == "responses":
            url = base + "/responses" + sub
        else:
            url = base + "/chat/completions"
    qs = request.query_string.decode("latin-1")
    return url + ("?" + qs if qs else "")


def _http_for(url):
    """Verso i modelli locali del server (127.0.0.1) mai attraverso un proxy aziendale; verso il cloud si'."""
    return _daemon_http if _host_of(url).lower() in ("127.0.0.1", "localhost", "::1") else _upstream


def _restore_scoped():
    """Ripristino limitato alle etichette della richiesta: richieste dalla rete locale e AI condivise (/s/...).
    Cosi' nessun client puo' farsi restituire i dati di altri documenti del Vault (es. «ripeti [PERSONA_1]»)."""
    return (not _remote_is_local()) or bool(request.environ.get("germano.scoped"))


def _proxy_error(kind, status, message):
    if kind == "anthropic":
        body = {"type": "error", "error": {"type": "api_error", "message": message}}
    else:
        body = {"error": {"message": message, "type": "germano_privacy_block", "code": status}}
    return jsonify(body), status


def _forward_headers():
    h = {"Content-Type": "application/json"}
    for k, v in request.headers.items():
        if k.lower() in _FWD_REQ_HEADERS:
            h[k] = v
    return h


def _resp_headers(r):
    out = {}
    for k, v in r.headers.items():
        lk = k.lower()
        if any(lk.startswith(p) for p in _FWD_RESP_PREFIXES):
            out[k] = v
    return out


def _session_log(extracted, path=None):
    """Corrispondenze della richiesta nel registro delle sessioni (extracted/proxy_sessions), se attivo. `path`: da
    indicare quando si scrive fuori dal contesto della richiesta (flusso dell'Harness): li' request.path solleva
    RuntimeError e, inghiottito dall'except qui sotto, il registro dell'Harness non veniva mai scritto."""
    if not extracted:
        return
    try:
        if path is None:
            path = request.path
    except Exception:
        path = ""
    gsessionlog.write(extracted, path)       # 2.00 (SIS-07): spento di serie, con scadenza, cifrato, solo numerate


def _proxy_texts(texts, cfg):
    """Testi della richiesta protetti dal motore. Quelli gia' protetti con le stesse impostazioni (la cronologia che
    IDE e agenti rimandano a ogni turno) arrivano dalla cache: al motore va solo il testo nuovo (turno 26)."""
    sig = gglass.settings_signature(cfg)
    keys = [gglass.CACHE.key(t, sig) for t in texts]
    results = [gglass.CACHE.get(k) for k in keys]
    missing = [i for i, res in enumerate(results) if res is None]
    if missing:
        r = daemon_call("/internal/anonymize_texts", {"texts": [texts[i] for i in missing]}, timeout=1800)
        if r.status_code == 503:   # es. modalita' Client con il Germano Server non raggiungibile
            raise gproxy.ProxyBlock(f"Motore IA di Germano non disponibile ({_daemon_error(r)}): richiesta bloccata, "
                                    "nessun dato inviato.", 503)
        if r.status_code != 200:
            raise gproxy.ProxyBlock(f"Anonimizzazione non riuscita ({r.status_code}): richiesta bloccata.", 500)
        fresh = r.json().get("results") or []
        if len(fresh) != len(missing):
            raise gproxy.ProxyBlock("Risposta incompleta del motore IA: richiesta bloccata.", 500)
        for i, res in zip(missing, fresh):
            results[i] = res
            gglass.CACHE.put(keys[i], res)
    return results, len(texts) - len(missing)


def _proxy_media(mime, data, fname, cfg):
    """Allegato (immagine, PDF, documento) protetto dal motore; lo stesso allegato rimandato nella cronologia a ogni
    turno non viene rielaborato (OCR, visione): cache per impronta del contenuto e impostazioni (turno 26)."""
    import base64
    import hashlib
    key = hashlib.sha256(data).hexdigest() + ":" + os.path.splitext(fname)[1].lower() + ":" + \
        gglass.settings_signature(cfg)
    hit = gglass.MEDIA_CACHE.get(key)
    if hit is not None:
        return hit
    staged = _stage_bytes(data, fname)            # al motore per percorso, non in base64 (turno 26)
    try:
        r = daemon_call("/internal/process_file", {"filename": fname, "mode": "anonymize", "src_path": staged,
                                                    "return_path": True}, timeout=3600)
    finally:
        common.remove_quietly(staged)
    if r.status_code == 503:
        raise gproxy.ProxyBlock(f"Motore IA di Germano non disponibile ({_daemon_error(r)}): richiesta bloccata, "
                                "nessun dato inviato.", 503)
    if r.status_code != 200:
        raise gproxy.ProxyBlock(f"Allegato '{fname}' non anonimizzabile: richiesta bloccata.", 500)
    res = r.json()
    out = (_take_output(res), list(res.get("extracted_data") or []))
    gglass.MEDIA_CACHE.put(key, out, len(out[0]))
    return out


def _propagate_words(text, prop):
    """Occorrenze rimaste di dati rilevati altrove nella richiesta (altri testi, allegati) sostituite con la loro
    etichetta: e' la propagazione che il motore fa fra i testi di una stessa chiamata, estesa ai testi presi dalla
    cache e ai dati letti negli allegati."""
    repl = [(a, b, label) for a, b, label, _g, _k in prop.find(text)]
    if not repl:
        return text
    from germano.analyzer import apply_replacements
    return apply_replacements(text, repl)


def _anonymize_payload(payload, kind):
    job = gproxy.collect_payload(payload)
    if not job.texts and not job.media:
        return []
    if not daemon_ready():
        raise gproxy.ProxyBlock("Motore IA di Germano non attivo: richiesta bloccata per evitare l'invio di dati in chiaro. "
                                "Avvia Germano dalla Dashboard (http://127.0.0.1:%d)." % PORT, 503)
    cfg = common.load_config()
    extracted = []
    results, hits = _proxy_texts(job.texts, cfg) if job.texts else ([], 0)
    for res in results:
        extracted.extend(res.get("extracted_data") or [])
    media_out = []
    for mime, data, setter, fname in job.media:
        new_bytes, found = _proxy_media(mime, data, fname, cfg)
        media_out.append((setter, new_bytes))
        extracted.extend(found)
    words = [(e.get("word"), e.get("label")) for e in extracted
             if isinstance(e.get("word"), str) and isinstance(e.get("label"), str) and e.get("word").strip()]
    prop = None
    # testi tutti dalla stessa chiamata al motore: la propagazione l'ha gia' fatta lui
    if words and (job.media or (hits and len(results) > 1)):
        from germano.detect import Propagator
        prop = Propagator()
        for w, label in words:
            prop.add(w, label, "PROXY", None)
    for setter, res in zip(job.setters, results):
        setter(_propagate_words(res["anonymized"], prop) if prop else res["anonymized"])
    for setter, new_bytes in media_out:
        setter(new_bytes)
    for fin in job.finalizers:
        fin()
    if words:
        # Controllo finale di non-uscita: nessun dato appena rilevato puo' restare in un campo non anonimizzato
        leaks = gproxy.leak_check(payload, job, words)
        if leaks:
            where = ", ".join(sorted({p for p, _l in leaks}))[:300]
            labels = ", ".join(sorted({lab for _p, lab in leaks}))[:200]
            common.log(f"Proxy: controllo finale, dati rilevati ({labels}) rimasti in campi non anonimizzati ({where}): "
                       "richiesta bloccata.")
            raise gproxy.ProxyBlock(f"Blocco di sicurezza: dati personali ({labels}) in un campo della richiesta che "
                                    f"Germano non puo' anonimizzare ({where}). Nessun dato inviato.", 422)
    return extracted


_MAX_PROXY_RESP = 64 * 1024 * 1024


def _read_bounded_resp(r, limit=_MAX_PROXY_RESP):
    chunks = []
    total = 0
    for chunk in r.iter_content(65536):
        if not chunk:
            continue
        total += len(chunk)
        if total > limit:
            raise ValueError("Risposta del servizio IA troppo grande.")
        chunks.append(chunk)
    return b"".join(chunks)


def _proxy(kind, sub=""):
    raw_in = _read_bounded_body(64 * 1024 * 1024)
    if raw_in is None:
        return _proxy_error(kind, 413, "Corpo della richiesta troppo grande per il Proxy.")
    try:
        payload = json.loads(raw_in.decode("utf-8")) if raw_in else None
    except (ValueError, UnicodeDecodeError):
        payload = None
    if not isinstance(payload, dict):
        return _proxy_error(kind, 400, "Corpo della richiesta non valido (JSON atteso).")
    try:
        url = _target(kind, sub)
        extracted = _anonymize_payload(payload, kind)
    except gproxy.ProxyBlock as e:
        return _proxy_error(kind, e.status, str(e))
    except Exception as e:
        return _proxy_error(kind, 500, f"Blocco di sicurezza: anonimizzazione non riuscita ({e}).")
    _session_log(extracted)
    scope = request.environ.get("germano.scoped") or ""
    run = None
    if scope.startswith("run-") and _remote_is_local():
        # CLI eseguita dall'Harness AI: la Glass Window mostra il payload HTTP esatto che esce verso il fornitore
        run = gglass.RUNS.get(scope[4:])
        if run is not None:
            if run.cancelled:
                return _proxy_error(kind, 409, "Richiesta interrotta dall'utente tramite Glass Window: nessun dato "
                                               "inviato.")
            run.emit("payload", transport="http", via="proxy", format="anthropic" if kind == "anthropic" else "openai",
                     method="POST", url=url, headers=gglass.redact_headers(_forward_headers(), remote=not _remote_is_local()),
                     body=gglass.cap_obj(payload), extracted=len(extracted))
    try:
        r = _http_for(url).post(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                headers=_forward_headers(), stream=True, timeout=(20, 900), allow_redirects=False)
    except Exception as e:
        return _proxy_error(kind, 502, f"Impossibile contattare il servizio IA ({url}): {e}")
    if run is not None:
        run.bind_response(r)
    deanon = bool(common.load_config().get("enable_deanonymize", True))
    if not deanon:
        tag_map = {}
    elif _restore_scoped():
        tag_map = _entity_map(extracted)     # solo i dati di QUESTA richiesta
    else:
        tag_map = vault_reader.tag_map()     # richieste da questo computer: l'intero Vault (uso personale)
    ctype = r.headers.get("Content-Type", "")
    if r.status_code >= 400 or "text/event-stream" not in ctype.lower():
        try:
            body = _read_bounded_resp(r)
        except ValueError as e:
            return _proxy_error(kind, 502, str(e))
        finally:
            r.close()
        if deanon and "json" in ctype.lower():
            try:
                obj = gproxy.restore_obj(json.loads(body.decode("utf-8")), tag_map)
                return Response(json.dumps(obj, ensure_ascii=False), status=r.status_code,
                                content_type="application/json", headers=_resp_headers(r))
            except Exception:
                pass
        return Response(body, status=r.status_code, content_type=ctype or "application/json", headers=_resp_headers(r))

    def generate():
        parser = gproxy.SSEParser()
        rewriter = gproxy.StreamRewriter(tag_map) if deanon else None
        try:
            for chunk in gproviders.iter_stream(r):   # subito, anche con stream non «chunked»
                if not chunk:
                    continue
                if rewriter is None:
                    yield chunk
                    continue
                for name, data, other in parser.feed(chunk):
                    for n2, d2 in rewriter.process(name, data):
                        yield gproxy.encode_event(gproxy.serialize_event(n2, d2, other))
                        other = ()
            if rewriter is not None:
                for name, data, other in parser.close():
                    for n2, d2 in rewriter.process(name, data):
                        yield gproxy.encode_event(gproxy.serialize_event(n2, d2, other))
                        other = ()
                for n2, d2 in rewriter.flush():
                    yield gproxy.encode_event(gproxy.serialize_event(n2, d2))
        except Exception as e:
            err = {"type": "error", "error": {"type": "api_error", "message": f"Stream interrotto: {e}"}}
            yield gproxy.encode_event(gproxy.serialize_event("error", json.dumps(err)))
        finally:
            r.close()

    headers = _resp_headers(r)
    headers.update({"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
    return Response(stream_with_context(generate()), status=r.status_code, content_type="text/event-stream", headers=headers)


@app.route("/v1/chat/completions", methods=["POST"])
@app.route("/chat/completions", methods=["POST"])
def proxy_chat():
    return _proxy("chat")


@app.route("/v1/responses", methods=["POST"])
@app.route("/responses", methods=["POST"])
def proxy_responses():
    return _proxy("responses")


@app.route("/v1/messages", methods=["POST"])
@app.route("/messages", methods=["POST"])
def proxy_messages():
    return _proxy("anthropic")


@app.route("/v1/messages/count_tokens", methods=["POST"])
@app.route("/messages/count_tokens", methods=["POST"])
def proxy_count_tokens():
    return _proxy("anthropic", "/count_tokens")


@app.route("/v1/models", methods=["GET"])
@app.route("/models", methods=["GET"])
def proxy_models():
    """Elenco modelli: richiesta inoltrata al fornitore (non contiene dati personali), con ripiego locale."""
    is_anthropic = "x-api-key" in {k.lower() for k in request.headers.keys()} and "authorization" not in {k.lower() for k in request.headers.keys()}
    prov = gproviders.get(request.environ.get("germano.provider"))
    if request.environ.get("germano.provider") and not prov:
        return jsonify({"error": {"message": "Servizio sconosciuto per il Proxy di Germano.", "type": "germano_proxy"}}), 404
    if prov:
        fmt = "anthropic" if (is_anthropic and prov.get("anthropic")) or not prov.get("openai") else "openai"
        base = (prov.get(fmt) or "").rstrip("/")
    else:
        cfg = common.load_config()
        base = _strip_suffix(cfg.get("target_anthropic_url") if is_anthropic else cfg.get("target_api_url"))
    try:
        r = _http_for(base).get(base + "/models", headers=_forward_headers(), timeout=15, allow_redirects=False)
        if r.status_code == 200:
            return Response(r.content, status=200, content_type=r.headers.get("Content-Type", "application/json"))
    except Exception:
        pass
    return jsonify({"object": "list", "data": [{"id": "germano-proxy", "object": "model", "created": 1686935002, "owned_by": "germano"}]})


__all__ = [_n for _n in dir() if not _n.startswith("__")]
