"""germano.web.bp_rest_legacy - API REST delle prime versioni.

Generato da server.py (2.00) senza modificarne la logica: le sezioni del file unico sono diventate moduli,
nello stesso ordine. Ogni modulo riceve tutti i nomi del precedente; i riferimenti a nomi definiti piu' avanti
vengono collegati da germano/web/__init__.py dopo il caricamento. Stato riassegnabile: oggetto LIVE (state.py)."""
from .bp_files import *  # noqa: F401,F403

# ------------------------------------------------------------------------------------------------
# API REST v1
# ------------------------------------------------------------------------------------------------
@app.route("/api/v1/deanonymize_text", methods=["POST"])
def api_deanonymize_text():
    data = request.get_json(force=True, silent=True)
    if not isinstance(data, dict) or "text" not in data:
        return jsonify({"error": _L("Fornire un JSON con il campo 'text'.", "Send a JSON body with the 'text' field.")}), 400
    tag_map = vault_reader.tag_map()
    try:
        restored = restore_text(str(data["text"]), tag_map)
    except ValueError as e:        # tetto anti-amplificazione del ripristino: errore chiaro, non un 500 di Flask
        return jsonify({"status": "error", "error": str(e)}), 413
    return jsonify({"status": "success", "restored": restored, "vault_count": len(tag_map)})


@app.route("/api/v1/deanonymize_file", methods=["POST"])
def api_deanonymize_file():
    files = request.files.getlist("files") or request.files.getlist("file")
    if not files:
        return jsonify({"status": "error", "message": _L("Nessun file selezionato per il ripristino.",
                                                         "No file selected for restoration.")}), 400
    tag_map = vault_reader.tag_map()
    out = []
    for f in files:
        if not f or not f.filename:
            continue
        name = common.safe_filename(f.filename)
        staged = os.path.join(common.UPLOAD_DIR, uuid.uuid4().hex[:10] + "_" + name)
        f.save(staged)
        try:
            out_name = name if name.startswith("ripristinato_") else "ripristinato_" + name
            tmp_out = os.path.join(common.UPLOAD_DIR, uuid.uuid4().hex[:10] + "_" + out_name)
            real = _restore_file_locally(staged, tmp_out, tag_map)
            final = _move_unique(real, os.path.join(common.OUTPUT_DIR, _restored_name(out_name, tmp_out, real)))
            n = os.path.basename(final)
            out.append({"name": n, "download_url": "/api/download/output/" + requests.utils.quote(n)})
        except Exception as e:
            return jsonify({"status": "error", "message": _L(f"Impossibile ripristinare {name}: {e}",
                                                             f"Cannot restore {name}: {e}")}), 400
        finally:
            common.remove_quietly(staged)
    if not out:
        return jsonify({"status": "error", "message": _L("Impossibile ripristinare il file.", "Cannot restore the file.")}), 400
    if request.args.get("raw") == "1" and len(out) == 1:
        return send_file(os.path.join(common.OUTPUT_DIR, out[0]["name"]), as_attachment=True, download_name=out[0]["name"])
    return jsonify({"status": "success", "restored_count": len(out), "files": out, "vault_count": len(tag_map)})


@app.route("/api/v1/anonymize_text", methods=["POST"])
def api_anonymize_text():
    data = request.get_json(force=True, silent=True)
    if not isinstance(data, dict) or "text" not in data:
        return jsonify({"error": _L("Fornire un JSON con il campo 'text'.", "Send a JSON body with the 'text' field.")}), 400
    text = str(data["text"])
    force = bool(data.get("force_anonymize", False))
    if not force and common.load_config().get("enable_deanonymize", True):
        tag_map = vault_reader.tag_map()
        if contains_strict_tags(text, tag_map):
            try:
                restored = restore_text(text, tag_map)
            except ValueError as e:
                return jsonify({"error": str(e)}), 413
            return jsonify({"anonymized": restored, "restored": restored, "auto_restored": True, "extracted_data": []})
    if not daemon_ready():
        return jsonify({"error": _L("Il motore IA non e' pronto: avvialo dalla Dashboard e attendi il caricamento.",
                                    "The AI engine is not ready: start it from the Dashboard and wait for it to load.")}), 503
    try:
        r = daemon_call("/internal/anonymize_text", {"text": text, "force_anonymize": True}, timeout=900)
        if r.status_code == 200:
            return jsonify(r.json())
        if r.status_code == 503:
            return jsonify({"error": _L(f"Motore IA non disponibile: {_daemon_error(r)}",
                                        f"AI engine not available: {_daemon_error(r)}")}), 503
        return jsonify({"error": _L(f"Errore del motore IA ({r.status_code}): {r.text[:300]}",
                                    f"AI engine error ({r.status_code}): {r.text[:300]}")}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/v1/anonymize", methods=["POST"])
def api_anonymize_file():
    f = request.files.get("file")
    if f is None or not f.filename:
        return jsonify({"error": _L("Nessun file fornito. Usa multipart/form-data con la chiave 'file'.",
                                    "No file provided. Use multipart/form-data with the 'file' key.")}), 400
    name = common.safe_filename(f.filename)
    cfg = common.load_config()
    os.makedirs(common.UPLOAD_DIR, exist_ok=True)
    staged = os.path.join(common.UPLOAD_DIR, uuid.uuid4().hex[:10] + "_" + name)
    f.save(staged)                       # su disco una volta sola: il motore lo legge da li' (turno 26)
    try:
        if cfg.get("enable_deanonymize", True):
            tag_map = vault_reader.tag_map()
            if _is_return_file(staged, tag_map):
                tmp_out = os.path.join(common.UPLOAD_DIR, uuid.uuid4().hex[:10] + "_r_" + name)
                real = _restore_file_locally(staged, tmp_out, tag_map)
                with open(real, "rb") as fh:
                    out = fh.read()
                common.remove_quietly(real)
                return send_file(io.BytesIO(out), as_attachment=True, download_name=_restored_name(name, tmp_out, real))
        if not daemon_ready():
            return jsonify({"error": _L("Il motore IA non e' pronto: avvialo dalla Dashboard e attendi il caricamento.",
                                        "The AI engine is not ready: start it from the Dashboard and wait for it to load.")}), 503
        try:
            r = daemon_call("/internal/process_file", {"filename": name, "mode": "anonymize", "src_path": staged,
                                                        "return_path": True}, timeout=6 * 3600)
        except Exception as e:
            return jsonify({"error": str(e)}), 500
    finally:
        common.remove_quietly(staged)
    if r.status_code != 200:
        try:
            msg = r.json().get("error")
        except Exception:
            msg = r.text[:300]
        return jsonify({"error": _L(f"Elaborazione non riuscita: {msg}", f"Processing failed: {msg}")}), \
            r.status_code if r.status_code in (415, 422, 503) else 500
    res = r.json()
    try:
        audit_dir = os.path.join(common.EXTRACTED_DIR, "api")
        os.makedirs(audit_dir, exist_ok=True)
        entries = list(res.get("extracted_data") or [])
        entries += [{"word": "", "label": "[NOTA]", "entity": "NOTE", "score": 1.0, "note": n} for n in res.get("notes") or []]
        entries += [dict(d, label="[SISTEMA2]") for d in res.get("system2") or []]      # anche i dubbi rilasciati
        entries += list(res.get("reports") or [])                 # estrazione degli archivi, trascrizioni audio
        common.atomic_write_json(os.path.join(audit_dir, time.strftime("%Y%m%d-%H%M%S_") + name + ".json"), entries, indent=4)
    except Exception:
        pass
    out_name = res.get("filename") or name
    return send_file(io.BytesIO(_take_output(res)), as_attachment=True, download_name=out_name)


__all__ = [_n for _n in dir() if not _n.startswith("__")]
