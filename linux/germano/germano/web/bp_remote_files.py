"""germano.web.bp_remote_files - sanitizzazione manuale di file dal Remote Control e dal client.

Generato da server.py (2.00) senza modificarne la logica: le sezioni del file unico sono diventate moduli,
nello stesso ordine. Ogni modulo riceve tutti i nomi del precedente; i riferimenti a nomi definiti piu' avanti
vengono collegati da germano/web/__init__.py dopo il caricamento. Stato riassegnabile: oggetto LIVE (state.py)."""
from .bp_harness import *  # noqa: F401,F403

# ------------------------------------------------------------------------------------------------
# Remote Control e Germano Client: sanitizzazione manuale di interi file (scheda «Sanitizzazione manuale»).
# Il file anonimizzato torna a chi l'ha inviato con le SOLE corrispondenze dei suoi dati (mai il Vault del server);
# il ripristino di un file restituito da un'AI usa solo le corrispondenze che il dispositivo stesso conserva.
# ------------------------------------------------------------------------------------------------
REMOTE_FILE_MAX = 150 * 1024 * 1024


@app.route("/api/remote/v1/anonymize_file", methods=["POST"])
def api_remote_anonymize_file():
    import base64
    cfg = common.load_config()
    f = request.files.get("file")
    if f is None or not f.filename:
        return jsonify({"status": "error", "message": _L("Nessun file.", "No file.")}), 400
    try:
        options = _client_options(request.form.get("options"), cfg) if not _remote_is_local() else None
    except _Refused as e:
        return e.response()
    data = f.read(REMOTE_FILE_MAX + 1)
    if len(data) > REMOTE_FILE_MAX:
        return jsonify({"status": "error", "message": _L("File troppo grande (massimo 150 MB).",
                                                         "File too large (at most 150 MB).")}), 413
    if not daemon_ready():
        return _engine_blocked().response()
    name = common.safe_filename(f.filename)
    staged = _stage_bytes(data, name)            # al motore per percorso (turno 26), non in base64
    del data
    payload = {"filename": name, "mode": "anonymize", "src_path": staged, "return_path": True}
    if options is not None:
        payload["options"] = options
    try:
        r = daemon_call("/internal/process_file", payload, timeout=6 * 3600)
    except Exception as e:
        return jsonify({"status": "error", "message": _L(f"Motore IA non raggiungibile: {e}",
                                                         f"AI engine unreachable: {e}")}), 502
    finally:
        common.remove_quietly(staged)
    if r.status_code != 200:
        return jsonify({"status": "error", "message": _L(f"Elaborazione non riuscita: {_daemon_error(r)}",
                                                         f"Processing failed: {_daemon_error(r)}")}), \
            r.status_code if r.status_code in (415, 422, 503) else 500
    res = r.json()
    entities = res.get("extracted_data") or []
    masking = (options or common.server_options(cfg))["masking"]
    _session_log(entities)
    common.log(f"Sanitizzazione manuale: «{name}» per {g.remote_user or request.remote_addr} "
               f"({len(entities)} dati oscurati).")
    body = {"status": "success", "filename": res.get("filename") or name,
            "data_b64": base64.b64encode(_take_output(res)).decode("ascii"),
            "entity_count": len(entities), "labels": sorted({e["label"] for e in entities if e.get("label")}),
            "notes": res.get("notes") or [], "masking": masking}
    if masking == "numbered":
        body["map"] = _entity_map(entities)
    return jsonify(body)


@app.route("/api/remote/v1/restore_file", methods=["POST"])
def api_remote_restore_file():
    """Ripristina un file restituito da un'AI con le corrispondenze inviate dal dispositivo (le sue): nessun accesso
    al Vault del server. Non richiede il motore."""
    f = request.files.get("file")
    if f is None or not f.filename:
        return jsonify({"status": "error", "message": _L("Nessun file.", "No file.")}), 400
    try:
        raw = json.loads(request.form.get("map") or "{}")
    except ValueError:
        raw = None
    if not isinstance(raw, dict) or not raw:
        return jsonify({"status": "error", "message": _L(
            "Nessuna corrispondenza da ripristinare: proteggi prima i dati da questo dispositivo.",
            "No mappings to restore: protect the data from this device first.")}), 400
    tag_map = {}
    for k, v in list(raw.items())[:20000]:
        nk = normalize_tag(k)
        if nk and isinstance(v, str) and v:
            tag_map[nk] = v[:2000]
    data = f.read(REMOTE_FILE_MAX + 1)
    if len(data) > REMOTE_FILE_MAX:
        return jsonify({"status": "error", "message": _L("File troppo grande (massimo 150 MB).",
                                                         "File too large (at most 150 MB).")}), 413
    name = common.safe_filename(f.filename)
    os.makedirs(common.UPLOAD_DIR, exist_ok=True)
    staged = os.path.join(common.UPLOAD_DIR, uuid.uuid4().hex[:10] + "_" + name)
    out_name = name if name.startswith("ripristinato_") else "ripristinato_" + name
    tmp_out = os.path.join(common.UPLOAD_DIR, uuid.uuid4().hex[:10] + "_" + out_name)
    real = None
    try:
        with open(staged, "wb") as fh:
            fh.write(data)
        real = _restore_file_locally(staged, tmp_out, tag_map)
        with open(real, "rb") as fh:
            out = fh.read()
        out_name = _restored_name(out_name, tmp_out, real)   # es. un archivio RAR ripristinato torna come .rar.zip
    except Exception as e:
        return jsonify({"status": "error", "message": _L(f"Impossibile ripristinare {name}: {e}",
                                                         f"Cannot restore {name}: {e}")}), 400
    finally:
        common.remove_quietly(staged)
        common.remove_quietly(tmp_out)
        if real:
            common.remove_quietly(real)
    return send_file(io.BytesIO(out), as_attachment=True, download_name=out_name)


__all__ = [_n for _n in dir() if not _n.startswith("__")]
