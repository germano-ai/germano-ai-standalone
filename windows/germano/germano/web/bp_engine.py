"""germano.web.bp_engine - parte Server: AI condivise e motore condiviso con i client della rete.

Generato da server.py (2.00) senza modificarne la logica: le sezioni del file unico sono diventate moduli,
nello stesso ordine. Ogni modulo riceve tutti i nomi del precedente; i riferimenti a nomi definiti piu' avanti
vengono collegati da germano/web/__init__.py dopo il caricamento. Stato riassegnabile: oggetto LIVE (state.py)."""
from .bp_system import *  # noqa: F401,F403

# ------------------------------------------------------------------------------------------------
# AI condivise (parte Server): i client della rete usano le CLI di AI installate su questo computer. L'esecuzione
# passa sempre dal Proxy locale (verso il cloud solo testo anonimizzato, dati ripristinati nella risposta) e va
# attivata dall'amministratore (share_ai_tools). Dalla rete: credenziali se la gestione utenti e' attiva (_LAN_PROTECTED).
# ------------------------------------------------------------------------------------------------
def _host_of(url):
    from urllib.parse import urlsplit
    try:
        return urlsplit(url or "").hostname or ""
    except ValueError:
        return ""


@app.route("/api/harness/v1/tools")
def api_harness_tools():
    from germano import ai_detect, harness
    cfg = common.load_config()
    sharing = bool(cfg.get("share_ai_tools"))
    data = cached("ai_detect", AI_DETECT_TTL, ai_detect.detect)
    return jsonify({
        "api": 1,
        "server": {"name": cfg.get("server_name") or MACHINE_NAME, "version": APP_VERSION, "engine_ready": daemon_ready()},
        "sharing": sharing,
        # servizi a cui il Proxy di questo server inoltra le richieste (solo il nome del servizio, mai chiavi)
        "proxy": {"anthropic": _host_of(cfg.get("target_anthropic_url")), "openai": _host_of(cfg.get("target_api_url"))},
        "tools": harness.catalog(data["tools"], sharing),
    })


@app.route("/api/harness/v1/run", methods=["POST"])
def api_harness_run():
    from germano import ai_detect, harness
    if not common.load_config().get("share_ai_tools"):
        return jsonify({"status": "error", "message": _L(
            "Questo server non condivide le sue AI con i client: l'amministratore puo' attivarle in Impostazioni > "
            "Accesso dalla rete («Condividi con i client le AI di questo computer»).",
            "This server does not share its AI tools with the clients: the administrator can enable them in Settings > "
            "Network access («Share this computer's AI tools with the clients»).")}), 403
    data = request.get_json(silent=True) or {}
    tool = str(data.get("tool") or "").strip().lower()[:40]
    prompt = str(data.get("prompt") or "")
    model = str(data.get("model") or "").strip()
    if not prompt.strip():
        return jsonify({"status": "error", "message": _L("Scrivi un prompt.", "Write a prompt.")}), 400
    if len(prompt) > harness.MAX_PROMPT:
        return jsonify({"status": "error", "message": _L(f"Prompt troppo lungo (massimo {harness.MAX_PROMPT} caratteri).",
                                                         f"Prompt too long (at most {harness.MAX_PROMPT} characters).")}), 413
    if not harness.valid_model(model):
        return jsonify({"status": "error", "message": _L("Nome del modello non valido.", "Invalid model name.")}), 400
    if tool not in harness.PROFILES:
        reason = harness.NOT_REMOTE.get(tool)
        return jsonify({"status": "error", "message": _L(f"«{tool}» non e' utilizzabile dai client",
                                                         f"«{tool}» cannot be used by the clients")
                        + (f": {reason}." if reason else ".")}), 404
    info = next((t for t in cached("ai_detect", AI_DETECT_TTL, ai_detect.detect)["tools"] if t.get("id") == tool), None)
    if not info or not info.get("detected") or not info.get("path"):
        return jsonify({"status": "error", "message": _L(f"{tool} non e' installata su questo server.",
                                                         f"{tool} is not installed on this server.")}), 404
    if not daemon_ready():
        return jsonify({"status": "blocked", "message": _L(
            "Il motore di Germano su questo server non e' pronto: richiesta bloccata, nessun dato inviato.",
            "The Germano engine on this server is not ready: request blocked, no data sent.")}), 503
    try:
        res = harness.run(tool, info["path"], prompt, PORT, model=model or None)
    except harness.HarnessError as e:
        common.log(f"AI condivise: {tool} per {request.remote_addr} non riuscita ({e.status}).")
        return jsonify({"status": "blocked" if e.status == 503 else "error", "message": str(e)}), e.status
    common.log(f"AI condivise: {tool} eseguita per {request.remote_addr} ({len(prompt)} caratteri, {res['seconds']} s).")
    return jsonify({"status": "success", "tool": tool, "tool_name": info.get("name"), "version": info.get("version"),
                    "answer": res["answer"], "seconds": res["seconds"]})


# ------------------------------------------------------------------------------------------------
# Motore condiviso (parte Server): inferenza per i client Germano della rete. Mai il Vault: si restituiscono
# solo posizioni, categorie e punteggi. Dalla rete: credenziali se la gestione utenti e' attiva (_LAN_PROTECTED).
# ------------------------------------------------------------------------------------------------
_ENGINE_KINDS = ("ocr", "faces", "signatures", "plates")


def _engine_forward(path, payload, timeout):
    if not daemon_ready():
        return jsonify({"error": _L("Il motore di questo Germano Server non e' ancora pronto.",
                                    "The engine of this Germano Server is not ready yet.")}), 503
    try:
        r = daemon_call(path, payload, timeout=timeout)
    except Exception as e:
        return jsonify({"error": _L(f"Motore non raggiungibile: {e}", f"Engine unreachable: {e}")}), 503
    return Response(r.content, status=r.status_code, content_type="application/json")


@app.route("/api/engine/v1/info")
def api_engine_info():
    cfg = common.load_config()
    base = {"api": 1, "name": cfg.get("server_name") or MACHINE_NAME, "version": APP_VERSION,
            "engine_ready": False, "engine_mode": "local", "instance_id": cfg.get("instance_id") or ""}
    if not daemon_ready():
        return jsonify(base)
    try:
        r = daemon_call("/internal/engine/info", method="GET", timeout=10)
    except Exception:
        return jsonify(base)
    if r.status_code == 409:
        base["engine_mode"] = "remote"
        return jsonify(base), 409
    if r.status_code != 200:
        return jsonify(base)
    info = r.json()
    info.update(name=base["name"], version=APP_VERSION, instance_id=base["instance_id"])
    return jsonify(info)


@app.route("/api/engine/v1/classify", methods=["POST"])
def api_engine_classify():
    payload = request.get_json(force=True, silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": _L("Corpo della richiesta non valido (JSON atteso).",
                                    "Invalid request body (JSON expected).")}), 400
    return _engine_forward("/internal/engine/classify", payload, timeout=3600)


ENGINE_AUDIO_MAX = 200 * 1024 * 1024


@app.route("/api/engine/v1/transcribe", methods=["POST"])
def api_engine_transcribe():
    """Motore condiviso: trascrizione di un file audio per un Germano in modalita' Client. Il corpo e' il file;
    nome, lingua e durata massima arrivano nell'indirizzo. Il server non conserva ne' l'audio ne' il testo."""
    import base64
    if (request.content_length or 0) > ENGINE_AUDIO_MAX:      # rifiutato prima di leggere il corpo
        return jsonify({"error": _L("File audio troppo grande per il motore condiviso (massimo 200 MB).",
                                    "Audio file too large for the shared engine (at most 200 MB).")}), 413
    data = request.get_data(cache=False)
    if not data:
        return jsonify({"error": _L("File audio mancante.", "Audio file missing.")}), 400
    if len(data) > ENGINE_AUDIO_MAX:
        return jsonify({"error": _L("File audio troppo grande per il motore condiviso (massimo 200 MB).",
                                    "Audio file too large for the shared engine (at most 200 MB).")}), 413
    settings = {k: request.args.get(k) for k in ("speech_language", "speech_max_minutes", "speech_engine")
                if request.args.get(k)}
    name = common.safe_filename(request.args.get("name") or "audio.bin", max_len=80)
    staged = _stage_bytes(data, name)
    del data
    try:
        return _engine_forward("/internal/engine/transcribe", {"filename": name, "src_path": staged,
                                                               "settings": settings}, timeout=6 * 3600)
    finally:
        common.remove_quietly(staged)


@app.route("/api/engine/v1/<kind>", methods=["POST"])
def api_engine_image(kind):
    import base64
    if kind not in _ENGINE_KINDS:
        return jsonify({"error": _L("Analisi sconosciuta.", "Unknown analysis.")}), 404
    if (request.content_length or 0) > 80 * 1024 * 1024:     # rifiutato prima di leggere il corpo
        return jsonify({"error": _L("Immagine troppo grande.", "Image too large.")}), 413
    data = request.get_data(cache=False)
    if not data:
        return jsonify({"error": _L("Immagine mancante.", "Image missing.")}), 400
    if len(data) > 80 * 1024 * 1024:
        return jsonify({"error": _L("Immagine troppo grande.", "Image too large.")}), 413
    payload = {"png_b64": base64.b64encode(data).decode("ascii")}
    if kind == "ocr" and request.args.get("ocr_mode"):
        payload["ocr_mode"] = request.args.get("ocr_mode")
    return _engine_forward(f"/internal/engine/{kind}", payload, timeout=1800)


__all__ = [_n for _n in dir() if not _n.startswith("__")]
