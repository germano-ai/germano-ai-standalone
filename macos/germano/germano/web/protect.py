"""germano.web.protect - protezione di prompt e allegati prima dell'invio a un'AI.

Generato da server.py (2.00) senza modificarne la logica: le sezioni del file unico sono diventate moduli,
nello stesso ordine. Ogni modulo riceve tutti i nomi del precedente; i riferimenti a nomi definiti piu' avanti
vengono collegati da germano/web/__init__.py dopo il caricamento. Stato riassegnabile: oggetto LIVE (state.py)."""
from .bp_rest_legacy import *  # noqa: F401,F403

# ------------------------------------------------------------------------------------------------
# Studio AI: protezione di prompt e allegati prima dell'invio a un'AI
# ------------------------------------------------------------------------------------------------
STUDIO_MAX_PROMPT = 400_000      # caratteri del prompt
STUDIO_MAX_ATTACH = ATTACH_MAX_COUNT             # numero di allegati per invio
STUDIO_ATTACH_CHARS = 200_000    # caratteri estratti per allegato
STUDIO_ENGINE_ATTACH_MAX = ATTACH_MAX_BYTES      # dimensione massima di un allegato (documenti, audio, archivi)


def _attachment_too_large():
    return _L("file troppo grande come allegato (massimo 150 MB): usa la scheda Sanitizzazione manuale",
              "file too large as an attachment (at most 150 MB): use the Manual Sanitization tab")


def _upload_size(f):
    """Dimensione di un file caricato senza leggerlo in memoria (oltre 500 KB Werkzeug lo ha gia' messo su disco)."""
    try:
        pos = f.stream.tell()
        f.stream.seek(0, os.SEEK_END)
        size = f.stream.tell()
        f.stream.seek(pos)
        return size
    except (AttributeError, OSError, ValueError):
        return None


def _attachment_data(f):
    """(contenuto, dimensione) di un allegato caricato; contenuto None se supera ATTACH_MAX_BYTES: in quel caso non
    viene letto in memoria (prima ogni allegato veniva letto per intero, fino al limite globale di 4 GB)."""
    size = _upload_size(f)
    if size is not None and size > ATTACH_MAX_BYTES:
        return None, size
    data = f.read(ATTACH_MAX_BYTES + 1)
    if len(data) > ATTACH_MAX_BYTES:
        return None, max(size or 0, len(data))
    return data, len(data)


def _engine_attachment_text(name, data, op=None):
    """Allegati che richiedono il motore: i file audio (trascrizione offline del parlato) e gli archivi compressi
    (aperti in sicurezza, con gli eventuali audio interni). Restituisce (testo, motivo se non e' stato possibile).
    Il testo non e' ancora protetto: viene anonimizzato subito dopo, prima di mostrarlo o inviarlo."""
    if len(data) > STUDIO_ENGINE_ATTACH_MAX:
        return "", _attachment_too_large()
    staged = _stage_bytes(data, name)
    payload = {"filename": name, "src_path": staged, "max_chars": STUDIO_ATTACH_CHARS}
    if op:
        payload["op"] = op
    try:
        r = daemon_call("/internal/extract_text", payload, timeout=6 * 3600)
    except Exception:
        return "", _L("motore IA non raggiungibile", "AI engine unreachable")
    finally:
        common.remove_quietly(staged)
    if r.status_code != 200:
        return "", _daemon_error(r) or _L("lettura non riuscita", "could not be read")
    res = r.json()
    return res.get("text") or "", (res.get("error") or "")


def _studio_attachment_text(filename, data, op=None, why=None):
    """Estrae il testo di un allegato (per usarlo come contesto del prompt). Offline: nel processo server per i
    documenti, nel motore per i file audio (trascrizione) e gli archivi compressi.
    Restituisce '' per i contenuti non testuali (es. immagini: vanno elaborate come file, non come testo);
    `why` (lista) riceve il motivo quando un audio o un archivio non ha dato testo."""
    from germano import formats
    name = common.safe_filename(filename or "allegato")
    ext = os.path.splitext(name)[1].lower()
    if data is None:                 # allegato oltre ATTACH_MAX_BYTES: mai letto in memoria (_attachment_data)
        if why is not None:
            why.append(_attachment_too_large())
        return ""
    if ext in formats.AUDIO_EXTS or ext in formats.ARCHIVE_EXTS:
        text, reason = _engine_attachment_text(name, data, op)
        if why is not None and not text.strip():
            why.append(reason or (_L("nessun parlato riconosciuto", "no speech recognized") if ext in formats.AUDIO_EXTS
                                  else _L("nessun testo leggibile nell'archivio", "no readable text in the archive")))
        return text
    os.makedirs(common.UPLOAD_DIR, exist_ok=True)
    staged = os.path.join(common.UPLOAD_DIR, uuid.uuid4().hex[:10] + "_" + name)
    try:
        with open(staged, "wb") as f:
            f.write(data)
        return formats.sample_text(staged, max_chars=STUDIO_ATTACH_CHARS) or ""
    except Exception:
        return ""
    finally:
        common.remove_quietly(staged)


def _studio_compose(clean_prompt, clean_attachments):
    """Messaggio unico protetto: prompt + testo anonimizzato degli allegati."""
    out = clean_prompt or ""
    for a in clean_attachments:
        out += f"\n\n----- {a['name']} -----\n{a['anonymized']}"
    return out.strip()


class _Refused(Exception):
    """Richiesta non eseguibile: risposta JSON gia' pronta (stato HTTP, contenuto)."""

    def __init__(self, status, payload):
        super().__init__(payload.get("message") or payload.get("error"))
        self.status, self.payload = status, payload

    def response(self):
        return jsonify(self.payload), self.status


def _engine_blocked():
    return _Refused(503, {"status": "blocked", "code": "engine_not_ready", "message": _L(
        "Il motore IA non e' pronto: avvialo dalla Dashboard. Nessun dato lascia il computer.",
        "The AI engine is not ready: start it from the Dashboard. No data leaves the computer.")})


def _studio_attachments(files):
    """(elenco degli allegati per la risposta, [(nome, testo)] di quelli con testo)."""
    attachments, parts = [], []
    for f in files:
        name = common.safe_filename(f.filename)
        why = []
        data, _size = _attachment_data(f)
        text = _studio_attachment_text(f.filename, data, why=why)
        del data
        textual = bool(text.strip())
        attachments.append({"name": name, "chars": len(text), "textual": textual})
        if why:
            attachments[-1]["note"] = why[0]
        if textual:
            parts.append((name, text))
    return attachments, parts


def _anonymize_many(texts, options=None):
    """Anonimizza i testi con il motore locale (con le opzioni di un client, se indicate). [{anonymized, extracted_data}]"""
    payload = {"texts": texts}
    if options is not None:
        payload["options"] = options
    try:
        r = daemon_call("/internal/anonymize_texts", payload, timeout=1800)
    except Exception as e:
        raise _Refused(502, {"status": "error", "message": _L(f"Motore IA non raggiungibile: {e}",
                                                                f"AI engine unreachable: {e}")}) from None
    if r.status_code == 503:
        raise _Refused(503, {"status": "blocked", "message": _L(
            f"Motore IA non disponibile: {_daemon_error(r)}. Nessun dato lascia il computer.",
            f"AI engine not available: {_daemon_error(r)}. No data leaves the computer.")})
    if r.status_code != 200:
        raise _Refused(502, {"status": "error", "message": _L(f"Anonimizzazione non riuscita ({r.status_code}).",
                                                                f"Anonymization failed ({r.status_code}).")})
    results = r.json().get("results") or []
    if len(results) != len(texts):
        raise _Refused(502, {"status": "error", "message": _L("Risposta incompleta del motore IA.",
                                                                "Incomplete answer from the AI engine.")})
    return results


def _no_text_in_attachments():
    return _Refused(400, {"status": "error", "message": _L(
        "Gli allegati non contengono testo: usa l'anonimizzazione dei file (modalita' Anonimizza file).",
        "The attachments contain no text: use file anonymization (Anonymize files mode).")})


@app.route("/api/studio/send", methods=["POST"])
def api_studio_send():
    """Protegge il contenuto dello Studio: anonimizza prompt e allegati con il motore locale e restituisce il
    testo pronto da inoltrare a un'AI, con l'elenco dei dati oscurati. Nessun dato lascia il computer da qui:
    l'inoltro vero e proprio avviene tramite il Proxy (con la chiave dell'utente) o copiando il testo protetto."""
    prompt = (request.form.get("prompt") or "").strip()
    target = (request.form.get("target") or "clipboard").strip()
    files = [f for f in request.files.getlist("files") if f and f.filename][:STUDIO_MAX_ATTACH]
    if not prompt and not files:
        return jsonify({"status": "error", "message": _L("Scrivi un prompt o allega un file.",
                                                         "Write a prompt or attach a file.")}), 400
    if len(prompt) > STUDIO_MAX_PROMPT:
        return jsonify({"status": "error", "message": _L("Il prompt e' troppo lungo.", "The prompt is too long.")}), 413
    if not daemon_ready():
        return _engine_blocked().response()

    attachments, parts = _studio_attachments(files)
    texts = ([prompt] if prompt else []) + [t for _, t in parts]
    if not texts:
        return _no_text_in_attachments().response()
    try:
        results = _anonymize_many(texts)
    except _Refused as e:
        return e.response()

    idx = 0
    clean_prompt = ""
    entities = []
    if prompt:
        clean_prompt = results[0]["anonymized"]
        entities.extend(results[0].get("extracted_data") or [])
        idx = 1
    clean_attachments = []
    for (name, _), res in zip(parts, results[idx:]):
        clean_attachments.append({"name": name, "anonymized": res["anonymized"]})
        entities.extend(res.get("extracted_data") or [])

    _session_log(entities)
    return jsonify({
        "status": "success",
        "target": target,
        "clean_prompt": clean_prompt,
        "clean_attachments": clean_attachments,
        "composed": _studio_compose(clean_prompt, clean_attachments),
        "attachments": attachments,
        "entity_count": len(entities),
        "labels": sorted({e["label"] for e in entities if e.get("label")}),
        "vault_count": vault_reader.count(),
    })


__all__ = [_n for _n in dir() if not _n.startswith("__")]
