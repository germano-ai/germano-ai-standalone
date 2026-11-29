"""germano.web.bp_integrations - Server MCP, UTCP, OpenAPI e API v1.

Generato da server.py (2.00) senza modificarne la logica: le sezioni del file unico sono diventate moduli,
nello stesso ordine. Ogni modulo riceve tutti i nomi del precedente; i riferimenti a nomi definiti piu' avanti
vengono collegati da germano/web/__init__.py dopo il caricamento. Stato riassegnabile: oggetto LIVE (state.py)."""
from .bp_remote_files import *  # noqa: F401,F403

# ------------------------------------------------------------------------------------------------
# Integrazioni (0.95, turno 30): Server MCP (Streamable HTTP, SSE legacy, stdio), UTCP, OpenAPI e API REST v1 per i
# flussi di lavoro in ingresso (anonimizzazione, ispezione, controllo delle fughe) e in uscita (ripristino). Un solo
# registro di strumenti, schemi e gestori: germano/integrations.py. Il backend qui sotto da' agli strumenti il motore,
# il Vault (sola lettura) e i file di QUESTO Germano, con le stesse regole dell'Harness e del Remote Control.
# ------------------------------------------------------------------------------------------------
import shutil  # noqa: E402

LIVE.HTTP_SERVING = False          # True quando questo processo e' il server HTTP (non il server MCP stdio nel processo)


class _IntegrationBackend:
    """Motore, Vault e file per germano/integrations.py (server HTTP e modalita' stdio nel processo)."""

    def __init__(self):
        self._start_lock = threading.Lock()
        self._started_here = False
        self._by_type = (0.0, -1, {})

    # -------------------------------------------------------------- motore
    def engine_ready(self):
        return daemon_ready()

    def autostart_allowed(self):
        return bool(common.load_config().get("integrations_autostart_engine", True))

    def ensure_engine(self, wait_s):
        """Avvia il motore se e' fermo e ne attende il caricamento (al massimo wait_s secondi)."""
        with self._start_lock:
            if not is_daemon_running() and start_daemon():
                self._started_here = True
                common.log("Integrazioni: motore avviato da una richiesta MCP/UTCP (caricamento dei modelli).")
        deadline = time.time() + max(0.0, float(wait_s))
        while time.time() < deadline:
            if daemon_ready():
                return True
            if not is_daemon_running():
                return False                       # avvio non riuscito: errore nel registro del motore
            time.sleep(0.5)
        return daemon_ready()

    def _blocked(self, detail=""):
        extra_it = f" ({detail})" if detail else ""
        return gint.ToolError("engine_not_ready",
                              f"Motore di Germano non disponibile{extra_it}: richiesta bloccata, nessun dato e' stato "
                              "elaborato o inviato.",
                              f"Germano engine not available{extra_it}: request blocked, no data was processed or "
                              "sent.", status=503, kind="blocked")

    def anonymize_texts(self, texts, overrides, positions=False):
        try:
            r = daemon_call("/internal/anonymize_texts", {"texts": texts, "overrides": overrides,
                                                          "positions": bool(positions)}, timeout=1800)
        except Exception:
            raise self._blocked() from None
        if r.status_code == 503:
            raise self._blocked(_daemon_error(r))
        if r.status_code != 200:
            raise gint.ToolError("anonymization_failed", f"Anonimizzazione non riuscita ({r.status_code}): nessun dato "
                                                         "e' stato inviato.",
                                 f"Anonymization failed ({r.status_code}): no data was sent.", status=502)
        results = (r.json() or {}).get("results") or []
        if len(results) != len(texts) or not all(isinstance(x.get("anonymized"), str) for x in results):
            raise gint.ToolError("incomplete_result", "Risposta incompleta del motore: richiesta bloccata.",
                                 "Incomplete answer from the engine: request blocked.", status=502, kind="blocked")
        return results

    def process_file(self, staged, name, overrides):
        payload = {"filename": name, "mode": "anonymize", "src_path": staged, "return_path": True,
                   "overrides": overrides}
        try:
            r = daemon_call("/internal/process_file", payload, timeout=6 * 3600)
        except Exception:
            raise self._blocked() from None
        if r.status_code != 200:
            msg = _daemon_error(r)
            if r.status_code == 503:
                raise self._blocked(msg)
            code, status = {415: ("unsupported_format", 415), 422: ("processing_error", 422)}.get(
                r.status_code, ("processing_failed", 500))
            raise gint.ToolError(code, f"Elaborazione non riuscita: {msg}", f"Processing failed: {msg}", status=status)
        res = r.json()
        if res.get("out_path"):
            from germano.daemon_api import output_dir
            real = os.path.realpath(res["out_path"])
            root = os.path.realpath(output_dir())
            try:
                inside = os.path.commonpath([real, root]) == root
            except ValueError:
                inside = False
            if not inside or not os.path.isfile(real):
                raise gint.ToolError("processing_failed", "Percorso del file prodotto non valido.",
                                     "Invalid path of the produced file.", status=500)
            res["out_path"] = real
        else:
            import base64
            res["out_path"] = _stage_bytes(base64.b64decode(res.get("data_b64") or ""), res.get("filename") or name)
        return res

    # -------------------------------------------------------------- Vault e file
    def tag_map(self):
        return vault_reader.tag_map()

    def vault_generation(self):
        return vault_reader.generation()

    def vault_stats(self):
        now = time.time()
        at, count, by_type = self._by_type
        n = vault_reader.count()
        if now - at > 10 or n != count:
            from collections import Counter
            # solo i TIPI delle etichette ([PERSONA_12] -> PERSONA) e i conteggi: mai un valore del Vault
            by_type = dict(sorted(Counter(t[1:-1].rsplit("_", 1)[0] for t in vault_reader.tag_map()).items()))
            self._by_type = (now, n, by_type)
        backend = "sqlite" if vault_reader.use_sqlite and os.path.exists(vault_reader.db_path) else "json"
        return {"entries": n, "by_type": by_type, "backend": backend}

    def stage_bytes(self, data, name):
        return _stage_bytes(data, name)

    def stage_file(self, path, name):
        os.makedirs(common.UPLOAD_DIR, exist_ok=True)
        staged = os.path.join(common.UPLOAD_DIR, uuid.uuid4().hex[:10] + "_" + common.safe_filename(name))
        shutil.copyfile(path, staged)
        return staged

    def session_log(self, entities):
        """Corrispondenze della richiesta nel registro delle sessioni (come Proxy e Studio), se attivo."""
        gsessionlog.write(entities, "integrations")

    def audit_file(self, name, res):
        """Registro di audit del file anonimizzato in extracted/api (come l'API /api/v1/anonymize)."""
        try:
            audit_dir = os.path.join(common.EXTRACTED_DIR, "api")
            os.makedirs(audit_dir, exist_ok=True)
            entries = list(res.get("extracted_data") or [])
            entries += [{"word": "", "label": "[NOTA]", "entity": "NOTE", "score": 1.0, "note": n}
                        for n in res.get("notes") or []]
            entries += [dict(d, label="[SISTEMA2]") for d in res.get("system2") or []]
            entries += list(res.get("reports") or [])
            common.atomic_write_json(os.path.join(audit_dir, time.strftime("%Y%m%d-%H%M%S_") + name + ".json"),
                                     entries, indent=4)
        except Exception:
            pass

    # -------------------------------------------------------------- stato
    def status_info(self):
        cfg = common.load_config()
        running = is_daemon_running()
        ready = daemon_ready()
        if ready:
            state = "running"
        elif running:
            state = "loading_models"
        else:
            le = common.read_json(common.LAST_ERROR_FILE, None)
            state = "error" if isinstance(le, dict) and le.get("message") else "stopped"
        eng = (daemon_state().get("engine") or {}) if running else {}
        s2 = eng.get("system2") if isinstance(eng.get("system2"), dict) else {}
        engine = {"state": state, "ready": ready, "running": running, "autostart": self.autostart_allowed(),
                  "mode": eng.get("mode") or ("remote" if common.mode_flags(common.effective_operating_mode(cfg))[1]
                                              and not eng else "local"),
                  "system1": {"ready": ready, "privacy_filter": bool(eng.get("privacy_filter")),
                              "italian_ner": bool(eng.get("italian_ner")), "gliner2_pii": bool(eng.get("gliner2_pii")),
                              "regex": bool(cfg.get("enable_regex", True)),
                              "ocr": bool(eng.get("ocr")), "ocr_rapidocr": bool(eng.get("ocr_rapidocr"))},
                  "system2": {"enabled": bool(cfg.get("enable_system2", True)), "available": bool(s2.get("available")),
                              "model": s2.get("model") or ""}}
        if eng.get("device"):
            engine["device"] = str(eng.get("device"))
        eff = common.effective_operating_mode(cfg)
        return {"mode": eff, "profile": str(cfg.get("compliance_mode") or ""), "engine": engine,
                "vault": self.vault_stats(), "network": {"listening": LIVE.LAN_MODE, "port": PORT}}

    def shutdown(self):
        """Fine del server MCP stdio nel processo: si chiude il motore avviato da qui (mai quello della Dashboard)."""
        if self._started_here and not LIVE.HTTP_SERVING:
            try:
                stop_daemon(wait=4.0)
            except Exception:
                pass


INTEGRATION_BACKEND = _IntegrationBackend()


def integration_backend():
    return INTEGRATION_BACKEND


def _integration_base():
    prefix = request.environ.get("germano.token")
    return f"{request.scheme}://{request.host}", (f"/g/{prefix}" if prefix else "")


def _integration_ctx(transport):
    local = _remote_is_local()
    principal = "local" if local else (getattr(g, "integration_principal", None) or "remote")
    base, prefix = _integration_base()
    return gint.CallContext(INTEGRATION_BACKEND, local=local, principal=principal, lang=_lang(), transport=transport,
                            base_url=base + prefix)


def _tool_args():
    """Argomenti di uno strumento: corpo JSON (anche nella forma {"body": {...}} dei client UTCP) oppure, se il corpo
    manca, i parametri della query (client UTCP che inviano gli argomenti nell'indirizzo)."""
    raw = request.get_data(cache=True)
    if raw.strip():
        data = request.get_json(force=True, silent=True)
        if not isinstance(data, dict):
            raise gint.ToolError("invalid_json", "Corpo della richiesta non valido: serve un oggetto JSON.",
                                 "Invalid request body: a JSON object is required.", status=400)
        if set(data) == {"body"} and isinstance(data["body"], dict):
            data = data["body"]
        return data
    args = {}
    for k, v in request.args.items():
        if k in ("lang",):
            continue
        if v.strip().startswith(("{", "[")):
            try:
                v = json.loads(v)
            except ValueError:
                pass
        args[k] = v
    return args


def _rest_tool(name):
    ctx = _integration_ctx("utcp-rest")
    try:
        args = _tool_args() if request.method != "GET" else {}
        return jsonify(gint.call_tool(name, args, ctx))
    except gint.ToolError as e:
        resp = jsonify(e.payload(ctx.lang, name))
        if e.data.get("retry_after"):
            resp.headers["Retry-After"] = str(e.data["retry_after"])
        return resp, e.status


@app.route("/api/v1/anonymize-text", methods=["POST"])
def api_v1_anonymize_text():
    return _rest_tool("germano_anonymize_text")


@app.route("/api/v1/anonymize-file", methods=["POST"])
def api_v1_anonymize_file():
    return _rest_tool("germano_anonymize_file")


@app.route("/api/v1/inspect-entities", methods=["POST"])
def api_v1_inspect_entities():
    return _rest_tool("germano_inspect_entities")


@app.route("/api/v1/leak-check", methods=["POST"])
def api_v1_leak_check():
    return _rest_tool("germano_leak_check")


@app.route("/api/v1/deanonymize-text", methods=["POST"])
def api_v1_deanonymize_text():
    return _rest_tool("germano_deanonymize_text")


@app.route("/api/v1/deanonymize-file", methods=["POST"])
def api_v1_deanonymize_file():
    return _rest_tool("germano_deanonymize_file")


@app.route("/api/v1/workflow-roundtrip", methods=["POST"])
def api_v1_workflow_roundtrip():
    return _rest_tool("germano_workflow_roundtrip")


@app.route("/api/v1/status", methods=["GET"])
def api_v1_status():
    return _rest_tool("germano_status")


def _utcp_response():
    base, prefix = _integration_base()
    fmt = (request.args.get("format") or "1.0").strip().lower()
    fmt = fmt if fmt in ("1.0", "extended", "legacy") else "1.0"
    resp = jsonify(gutcp.manual(base, local=_remote_is_local(), fmt=fmt, prefix=prefix))
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.route("/utcp", methods=["GET"])
@app.route("/.well-known/utcp.json", methods=["GET"])
@app.route("/api/v1/utcp", methods=["GET"])
def utcp_manual():
    return _utcp_response()


@app.route("/openapi.json", methods=["GET"])
def openapi_document():
    base, prefix = _integration_base()
    resp = jsonify(gutcp.openapi(base, local=_remote_is_local(), prefix=prefix))
    resp.headers["Cache-Control"] = "no-cache"
    return resp


# --- Server MCP: Streamable HTTP (POST/GET/DELETE /mcp) ---
def _mcp_json(obj, status=200, headers=None):
    resp = Response(json.dumps(obj, ensure_ascii=False), status=status, content_type="application/json")
    for k, v in (headers or {}).items():
        resp.headers[k] = v
    return resp


@app.route("/mcp", methods=["POST", "GET", "DELETE"])
def mcp_endpoint():
    principal = "local" if _remote_is_local() else (getattr(g, "integration_principal", None) or "remote")
    if request.method == "GET":
        if "text/event-stream" in (request.headers.get("Accept") or ""):
            # nessun flusso server -> client (nessuna notifica spontanea): 405 come prevede la specifica
            return Response(status=405, headers={"Allow": "POST, DELETE"})
        base, prefix = _integration_base()
        return jsonify(gmcp.server_description(base + prefix))
    sid = request.headers.get("Mcp-Session-Id")
    if request.method == "DELETE":
        if not sid:
            return _mcp_json(gmcp.error(None, gmcp.INVALID_REQUEST, "Missing Mcp-Session-Id header"), 400)
        s = gmcp.HTTP_SESSIONS.get(sid)
        if s is None or s.principal != principal:
            return _mcp_json(gmcp.error(None, gmcp.INVALID_REQUEST, "Session not found"), 404)
        gmcp.HTTP_SESSIONS.delete(sid)
        return Response(status=200)
    raw = _read_bounded_body(100 * 1024 * 1024)
    if raw is None:
        return _mcp_json(gmcp.error(None, gmcp.INVALID_REQUEST, "Payload too large"), 413)
    try:
        payload = json.loads(raw.decode("utf-8")) if raw else None
    except (ValueError, UnicodeDecodeError):
        payload = None
    if payload is None or not isinstance(payload, (dict, list)):
        return _mcp_json(gmcp.error(None, gmcp.PARSE_ERROR, "Parse error"), 400)
    header_version = request.headers.get("MCP-Protocol-Version")
    init = gmcp.is_initialize(payload)
    session = None
    if sid and not init:
        session = gmcp.HTTP_SESSIONS.get(sid)
        if session is None or session.principal != principal:
            return _mcp_json(gmcp.error(None, -32001, "Session not found: send initialize again"), 404)
    if session is None and not init and gmcp.modern_request(payload, header_version):
        # revisione senza handshake (2026-07-28): errore classico, il client dual-era ripiega su initialize
        rid = payload.get("id") if isinstance(payload, dict) else None
        return _mcp_json(gmcp.legacy_only_error(rid), 400)
    if header_version and header_version not in gmcp.PROTOCOL_VERSIONS and not init:
        return _mcp_json(gmcp.error(None, gmcp.INVALID_REQUEST, f"Unsupported MCP-Protocol-Version: "
                                    f"{header_version[:40]}", {"supported": list(gmcp.PROTOCOL_VERSIONS)}), 400)
    headers = {}
    if init:
        session = gmcp.HTTP_SESSIONS.create(principal)
        headers["Mcp-Session-Id"] = session.id
    elif session is None:
        session = gmcp.Session(principal, "mcp-http")      # senza sessione: richiesta isolata (es. curl)
        session.protocol_version = header_version or gmcp.DEFAULT_HTTP_VERSION
    out = gmcp.handle_payload(payload, session, lambda: _integration_ctx("mcp-http"))
    if out is None:
        return Response(status=202, headers=headers)
    return _mcp_json(out, 200, headers)


# --- Server MCP: SSE legacy (2024-11-05) per n8n e client meno recenti ---
@app.route("/mcp/sse", methods=["GET"])
def mcp_sse():
    if request.method == "HEAD":
        # Nessun flusso da aprire: il corpo di una risposta HEAD non viene mai letto, quindi la sessione aperta qui
        # non si chiuderebbe piu' (dopo 32 richieste HEAD il trasporto SSE restava «occupato» fino al riavvio).
        return Response(status=200, mimetype="text/event-stream", headers={"Cache-Control": "no-cache"})
    principal = "local" if _remote_is_local() else (getattr(g, "integration_principal", None) or "remote")
    session = gmcp.SSE_HUB.open(principal)
    if session is None:
        return jsonify({"status": "error", "code": "too_many_sessions", "error": _L(
            "Troppe sessioni SSE aperte: chiudine qualcuna o usa Streamable HTTP (/mcp).",
            "Too many open SSE sessions: close some or use Streamable HTTP (/mcp).")}), 503
    _base, prefix = _integration_base()
    endpoint = f"{prefix}/mcp/messages?session_id={session.id}"

    def stream():
        session.attached = True          # il flusso e' partito: da qui la chiusura e' garantita dal finally
        try:
            yield f"event: endpoint\ndata: {endpoint}\n\n"
            while not session.closed:
                try:
                    msg = session.queue.get(timeout=15)
                except queue.Empty:
                    yield ": ping\n\n"          # mantiene viva la connessione e scopre i client chiusi
                    continue
                yield f"event: message\ndata: {msg}\n\n"
        finally:
            gmcp.SSE_HUB.close(session.id)

    return Response(stream_with_context(stream()), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.route("/mcp/messages", methods=["POST"])
def mcp_sse_messages():
    principal = "local" if _remote_is_local() else (getattr(g, "integration_principal", None) or "remote")
    sid = request.args.get("session_id") or request.args.get("sessionId") or ""
    session = gmcp.SSE_HUB.get(sid)
    if session is None or session.principal != principal:
        return jsonify({"status": "error", "error": "Session not found"}), 404
    raw_msg = _read_bounded_body(100 * 1024 * 1024)
    if raw_msg is None:
        return jsonify({"status": "error", "code": "payload_too_large", "error": "Payload too large"}), 413
    try:
        payload = json.loads(raw_msg.decode("utf-8") or "null")
    except (ValueError, UnicodeDecodeError):
        payload = None
    if not isinstance(payload, (dict, list)):
        try:
            session.queue.put(json.dumps(gmcp.error(None, gmcp.PARSE_ERROR, "Parse error")), timeout=2)
        except queue.Full:
            pass
        return Response("Accepted", status=202)
    ctx_factory = (lambda: _integration_ctx("mcp-sse"))
    environ = dict(request.environ)

    def work():
        # la risposta viaggia sul flusso SSE: l'elaborazione continua anche dopo il 202 di questo POST
        with app.request_context(environ):
            g.integration_principal = principal if principal != "local" else None
            out = gmcp.handle_payload(payload, session, ctx_factory)
        for item in (out if isinstance(out, list) else [out] if out is not None else []):
            try:
                session.queue.put(json.dumps(item, ensure_ascii=False), timeout=30)
            except queue.Full:
                break

    _MCP_SSE_POOL.submit(work)
    return Response("Accepted", status=202)


# --- Pannello «Integrazioni» della Dashboard (solo da questo computer: non e' tra le rotte aperte alla rete) ---
def _integrations_json_only():
    if not _remote_is_local():
        return jsonify({"status": "error", "message": _L("Solo da questo computer.", "Only from this computer.")}), 403
    if request.method == "POST" and not (request.mimetype == "application/json"):
        return jsonify({"status": "error", "message": _L("Richiesta non valida (JSON atteso).",
                                                         "Invalid request (JSON expected).")}), 415
    return None


def _integrations_state():
    from germano import discovery as gdiscovery
    cfg = common.load_config()
    base = f"http://127.0.0.1:{PORT}"
    lan = []
    if LIVE.LAN_MODE:
        lan = [f"http://{ip}:{PORT}" for ip in gdiscovery.local_ipv4_addresses()]
    manual = gutcp.manual(base, local=True)
    return {"status": "success", "version": APP_VERSION, "endpoints": gint.endpoints(base),
            "lan": {"listening": LIVE.LAN_MODE, "bases": lan}, "stdio": gint.stdio_command(),
            "token": gint.ensure_token(), "autostart_engine": bool(cfg.get("integrations_autostart_engine", True)),
            "tools": [{"name": t["name"], "title": t["title"], "tags": t["tags"], "route": "/api/v1/" + t["route"],
                       "method": t["method"]} for t in gint.TOOLS],
            "resources": [r["uri"] for r in gint.RESOURCES], "prompts": [p["name"] for p in gint.PROMPTS],
            "protocol_versions": list(gmcp.PROTOCOL_VERSIONS), "utcp_version": gutcp.UTCP_VERSION,
            "utcp_check": gutcp.validate_manual(manual), "calls": gint.STATS.snapshot(),
            "sessions": {"http": gmcp.HTTP_SESSIONS.count(), "sse": gmcp.SSE_HUB.count()},
            "paths": gint.path_policy(_lang()), "clients": gassist.mcp_clients(_lang())}


@app.route("/api/integrations", methods=["GET"])
def api_integrations():
    refused = _integrations_json_only()
    if refused:
        return refused
    return jsonify(_integrations_state())


@app.route("/api/integrations/token", methods=["POST"])
def api_integrations_token():
    refused = _integrations_json_only() or _admin_locked()
    if refused:
        return refused
    gint.regenerate_token()
    common.log("Integrazioni: token rigenerato dalla Dashboard (il precedente non vale piu').")
    return jsonify(_integrations_state())


@app.route("/api/integrations/settings", methods=["POST"])
def api_integrations_settings():
    refused = _integrations_json_only() or _admin_locked()
    if refused:
        return refused
    data = request.get_json(silent=True) or {}
    if "autostart_engine" in data:
        common.save_config({"integrations_autostart_engine": common._to_bool(data.get("autostart_engine"), True)},
                           admin=True)
    return jsonify(_integrations_state())


@app.route("/api/integrations/connect", methods=["POST"])
def api_integrations_connect():
    """«Collega con 1 clic»: registra Germano (stdio) nel file MCP di un client rilevato, con copia di sicurezza."""
    refused = _integrations_json_only() or _admin_locked()
    if refused:
        return refused
    data = request.get_json(silent=True) or {}
    try:
        res = gassist.mcp_connect(str(data.get("client") or ""), gint.stdio_command(),
                                  remove=bool(data.get("remove")), lang=_lang())
    except gassist.AssistError as e:
        return jsonify({"status": "error", "message": str(e)}), e.status
    state = _integrations_state()
    state["result"] = res
    return jsonify(state)


__all__ = [_n for _n in dir() if not _n.startswith("__")]
