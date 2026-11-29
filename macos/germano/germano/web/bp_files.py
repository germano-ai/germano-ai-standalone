"""germano.web.bp_files - cartelle di lavoro e file.

Generato da server.py (2.00) senza modificarne la logica: le sezioni del file unico sono diventate moduli,
nello stesso ordine. Ogni modulo riceve tutti i nomi del precedente; i riferimenti a nomi definiti piu' avanti
vengono collegati da germano/web/__init__.py dopo il caricamento. Stato riassegnabile: oggetto LIVE (state.py)."""
from .bp_settings import *  # noqa: F401,F403

# ------------------------------------------------------------------------------------------------
# File
# ------------------------------------------------------------------------------------------------
def _restore_file_locally(src, dest, tag_map):
    """Ripristino dei dati veri (non richiede i modelli IA: avviene nel server)."""
    from germano import formats
    ctx = formats.Ctx("restore", common.load_config(), tag_map=tag_map)
    return formats.process_file(src, dest, ctx)


def _restored_name(name, tmp_out, real):
    """Nome del file ripristinato quando l'elaborazione ne ha cambiato l'estensione (es. un archivio RAR, che non si
    puo' ricreare, torna come «nome.rar.zip»)."""
    if real and real != tmp_out and real.startswith(tmp_out):
        return name + real[len(tmp_out):]
    return name


def _is_return_file(path, tag_map):
    if not tag_map:
        return False
    from germano import formats
    try:
        return contains_strict_tags(formats.sample_text(path), tag_map)
    except Exception:
        return False


def _move_unique(src, dest):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.exists(dest):
        dest = common.unique_path(dest)
    os.replace(src, dest)
    return dest


@app.route("/api/upload_files", methods=["POST"])
def api_upload_files():
    files = request.files.getlist("files") or request.files.getlist("file")
    if not files:
        return jsonify({"status": "error", "message": _L("Nessun file selezionato.", "No file selected.")}), 400
    rel_paths = request.form.getlist("paths")
    cfg = common.load_config()
    tag_map = vault_reader.tag_map() if cfg.get("enable_deanonymize", True) else {}
    saved, restored, errors = [], [], []
    os.makedirs(common.UPLOAD_DIR, exist_ok=True)
    for i, f in enumerate(files):
        if not f or not f.filename:
            continue
        rel = common.safe_relpath(rel_paths[i] if i < len(rel_paths) and rel_paths[i] else f.filename)
        if not rel:
            continue
        staged = os.path.join(common.UPLOAD_DIR, uuid.uuid4().hex[:10] + "_" + os.path.basename(rel))
        f.save(staged)
        try:
            if _is_return_file(staged, tag_map):
                rel_dir, base = os.path.split(rel)
                out_rel = os.path.join(rel_dir, base if base.startswith("ripristinato_") else "ripristinato_" + base)
                tmp_out = os.path.join(common.UPLOAD_DIR, uuid.uuid4().hex[:10] + "_" + os.path.basename(out_rel))
                real = _restore_file_locally(staged, tmp_out, tag_map)
                final = _move_unique(real, os.path.join(common.OUTPUT_DIR, _restored_name(out_rel, tmp_out, real)))
                _move_unique(staged, os.path.join(common.PROCESSED_DIR, rel))
                name = os.path.relpath(final, common.OUTPUT_DIR).replace("\\", "/")
                restored.append({"name": name, "download_url": "/api/download/output/" + requests.utils.quote(name)})
            else:
                dest = _move_unique(staged, os.path.join(common.INPUT_DIR, rel))
                saved.append(os.path.relpath(dest, common.INPUT_DIR).replace("\\", "/"))
        except Exception as e:
            errors.append(f"{rel}: {e}")
            common.remove_quietly(staged)
    _cache.pop("stats", None)
    _cache.pop("files", None)
    return jsonify({"status": "success", "saved_count": len(saved), "files": saved,
                    "auto_restored_count": len(restored), "auto_restored_files": restored, "errors": errors})


@app.route("/api/files", methods=["GET"])
def api_files():
    def build():
        reasons = common.read_json(common.FAILED_REASONS_FILE, {}) or {}
        outputs = common.read_json(common.OUTPUTS_FILE, {}) or {}
        result, totals = {}, {}
        for name in ("output", "input", "failed", "processed"):
            folder = common.WORK_FOLDERS[name]
            items = []
            for root, _dirs, files in os.walk(folder):
                for f in files:
                    if not _is_document(root, f):
                        continue
                    full = os.path.join(root, f)
                    rel = os.path.relpath(full, folder).replace("\\", "/")
                    try:
                        st = os.stat(full)
                    except OSError:
                        continue
                    item = {"name": rel, "size": st.st_size, "mtime": st.st_mtime}
                    if name == "failed" and rel in reasons:
                        item["reason"] = reasons[rel].get("reason")
                    elif name == "output" and isinstance(outputs.get(rel), dict):
                        info = outputs[rel]
                        item.update(mode=info.get("mode"), entities=info.get("entities"), notes=info.get("notes"))
                    items.append(item)
            items.sort(key=lambda x: x["mtime"], reverse=True)
            totals[name] = len(items)
            result[name] = items[:500]
        result["totals"] = totals
        return result
    return jsonify(cached("files", 1.5, build))


# Tipi di file che la Dashboard può aprire con il programma predefinito di Windows. Mai eseguibili o script
# (.exe, .bat, .ps1, .js...): per quelli resta solo "Mostra nella cartella".
OPENABLE_EXTS = {
    ".pdf", ".rtf", ".txt", ".csv", ".tsv", ".md", ".log", ".json", ".jsonl", ".xml", ".html", ".htm", ".eml",
    ".doc", ".docx", ".docm", ".dotx", ".xls", ".xlsx", ".xlsm", ".xltx", ".ppt", ".pptx", ".pptm", ".potx",
    ".ppsx", ".odt", ".ods", ".odp", ".png", ".jpg", ".jpeg", ".jfif", ".bmp", ".tif", ".tiff", ".webp", ".gif",
    ".zip", ".p7m",
    # v0.80: archivi (si aprono con il gestore di archivi del sistema) e audio (lettore predefinito)
    ".7z", ".rar", ".tar", ".gz", ".tgz", ".bz2", ".xz",
    ".mp3", ".wav", ".m4a", ".ogg", ".oga", ".opus", ".flac", ".aac", ".wma", ".amr",
}


def _work_file(folder, name):
    """Percorso di un file dentro una cartella di lavoro (None se inesistente o fuori dalla cartella)."""
    if folder not in common.WORK_FOLDERS or not isinstance(name, str) or not name:
        return None
    base = os.path.normcase(os.path.realpath(common.WORK_FOLDERS[folder]))
    target = os.path.realpath(os.path.join(base, name))
    try:
        inside = os.path.commonpath([base, os.path.normcase(target)]) == base
    except ValueError:
        inside = False
    if not inside or not os.path.isfile(target):
        return None
    return target


def _remove_empty_dirs(base):
    for root, _dirs, _files in os.walk(base, topdown=False):
        if os.path.abspath(root) != os.path.abspath(base):
            try:
                os.rmdir(root)  # riesce solo se la cartella è vuota
            except OSError:
                pass


@app.route("/api/folders", methods=["GET"])
def api_folders():
    return jsonify({name: path for name, path in common.WORK_FOLDERS.items()})


@app.route("/api/file_action", methods=["POST"])
def api_file_action():
    data = request.get_json(silent=True) or {}
    path = _work_file(data.get("folder"), data.get("name"))
    if not path:
        return jsonify({"status": "error", "message": _L("File non trovato.", "File not found.")}), 404
    action = data.get("action")
    try:
        if action == "reveal":
            _open_in_os(path, reveal=True)
        elif action == "open":
            if os.path.splitext(path)[1].lower() not in OPENABLE_EXTS:
                return jsonify({"status": "error", "message": _L(
                    "Per sicurezza questo tipo di file non viene aperto direttamente: usa «Mostra nella cartella».",
                    "For security this type of file is not opened directly: use «Show in folder».")}), 400
            _open_in_os(path)
        else:
            return jsonify({"status": "error", "message": _L("Azione non valida.", "Invalid action.")}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500
    return jsonify({"status": "success"})


@app.route("/api/retry_failed", methods=["POST"])
def api_retry_failed():
    """Rimette in coda (cartella input) i documenti non riusciti, con lo stesso percorso relativo."""
    data = request.get_json(silent=True) or {}
    base = os.path.abspath(common.FAILED_DIR)
    if data.get("all"):
        names = [os.path.relpath(os.path.join(root, f), base) for root, _dirs, files in os.walk(base)
                 for f in files if _is_document(root, f)]
    else:
        names = [n for n in (data.get("names") or []) if isinstance(n, str)]
    moved, errors = [], []
    for name in names:
        src = _work_file("failed", name)
        if not src:
            errors.append(f"{name}: " + _L("file non trovato", "file not found"))
            continue
        rel = os.path.relpath(src, base)
        try:
            dest = _move_unique(src, os.path.join(common.INPUT_DIR, rel))
            moved.append(os.path.relpath(dest, common.INPUT_DIR).replace("\\", "/"))
        except Exception as e:
            errors.append(f"{rel}: {e}")
    _remove_empty_dirs(base)
    _cache.pop("stats", None)
    _cache.pop("files", None)
    return jsonify({"status": "success", "moved": moved, "errors": errors})


@app.route("/api/download/<folder>/<path:filename>", methods=["GET"])
def api_download(folder, filename):
    if folder not in ("output", "extracted", "processed", "failed"):
        return jsonify({"error": _L("Cartella non autorizzata", "Folder not allowed")}), 403
    target = _work_file(folder, filename)
    if not target:
        return jsonify({"error": _L("File non trovato", "File not found")}), 404
    return send_file(target, as_attachment=True, download_name=os.path.basename(target))


@app.route("/api/clear_logs", methods=["POST"])
def api_clear_logs():
    try:
        with open(common.LOG_FILE, "w", encoding="utf-8") as f:
            f.write(f"[{common.ts()}] Registro pulito dall'utente.\n")
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/logs")
def api_logs():
    try:
        with open(common.LOG_FILE, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - 96 * 1024))
            data = f.read().decode("utf-8", errors="replace")
        lines = data.splitlines(keepends=True)
        if size > 96 * 1024 and lines:
            lines = lines[1:]
        return jsonify({"logs": lines[-150:]})
    except FileNotFoundError:
        return jsonify({"logs": []})
    except Exception as e:
        return jsonify({"logs": [_L(f"Errore lettura registro: {e}", f"Cannot read the log: {e}")]})


@app.route("/api/vault", methods=["GET"])
def api_vault():
    items = [{"tag": k, "value": v} for k, v in vault_reader.items()]
    return jsonify({"status": "success", "count": len(items), "items": items})


@app.route("/api/session_log", methods=["GET"])
def api_session_log():
    """Registro delle sessioni in chiaro (i file sul disco sono cifrati): elenco dei giorni, oppure le righe di un
    giorno con ?day=AAAA-MM-GG. Solo da questo computer, come /api/vault."""
    day = request.args.get("day")
    if day:
        return jsonify({"status": "success", "day": day, "entries": gsessionlog.read(day)})
    cfg = common.load_config()
    return jsonify({"status": "success", "enabled": bool(cfg.get("save_proxy_logs", False)),
                    "days_kept": int(cfg.get("proxy_log_days", 30)), "days": gsessionlog.days()})


@app.route("/api/vault/export", methods=["GET"])
def api_vault_export():
    """Vault completo IN CHIARO nel formato JSON di sempre: per portarlo su un altro computer (la copia sul disco e'
    cifrata per questo utente) o per tornare a una versione precedente. Solo da questo computer."""
    items = dict(vault_reader.items())
    from germano.vault import _word_key
    word_to_tag, counters = {}, {}
    for tag, word in items.items():
        wk = _word_key(tag, word)
        if wk:
            word_to_tag.setdefault(wk, tag)
            base = wk.split("::", 1)[0]
            try:
                counters[base] = max(counters.get(base, 0), int(tag.rsplit("_", 1)[1].rstrip("]")))
            except (ValueError, IndexError):
                pass
    resp = jsonify({"tag_to_word": items, "word_to_tag": word_to_tag, "counters": counters})
    resp.headers["Content-Disposition"] = 'attachment; filename="deanonymize_vault.json"'
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/api/clear_vault", methods=["POST"])
def api_clear_vault():
    try:
        if daemon_ready():
            r = daemon_call("/internal/vault/clear", timeout=30)
            if r.status_code == 409:
                return jsonify({"status": "error", "message": _daemon_error(r) or _L(
                    "Elaborazione in corso: attendi la fine prima di svuotare il Vault.",
                    "Processing in progress: wait until it finishes before clearing the Vault.")}), 409
            if r.status_code != 200:
                raise RuntimeError(r.text)
        else:
            from germano.vault import Vault
            Vault().clear()
        _cache.pop("stats", None)
        gint.SCOPES.clear()       # le etichette ripartono da 1: gli ambiti di ripristino precedenti non valgono piu'
        gglass.clear_caches()     # le etichette ripartono da 1: i testi protetti in cache non valgono piu'
        gsessionlog.clear()       # 2.00 (SIS-07): il registro delle sessioni contiene gli stessi dati del Vault
        return jsonify({"status": "success", "message": _L("Archivio corrispondenze azzerato.", "Mapping archive cleared.")})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/check_orphans")
def api_check_orphans():
    try:
        return jsonify({"orphans": len(_orphans())})
    except Exception:
        return jsonify({"orphans": 0})


@app.route("/api/kill_orphans", methods=["POST"])
def api_kill_orphans():
    killed = 0
    for p in _orphans():
        try:
            p.terminate()
            killed += 1
        except Exception:
            pass
    return jsonify({"status": "success", "killed": killed})


__all__ = [_n for _n in dir() if not _n.startswith("__")]
