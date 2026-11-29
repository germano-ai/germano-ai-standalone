"""Registro delle sessioni (extracted/proxy_sessions): per ogni richiesta protetta di Proxy, Harness, Studio, Remote
Control e integrazioni, la mappa etichetta -> valore originale. Serve a chi deve ricostruire che cosa e' stato
sostituito in una conversazione; contiene dati personali veri.

Dalla 2.00 (rilievi SIS-07 e INT-08) il registro:
- e' SPENTO di serie («save_proxy_logs»: false) e ha un interruttore nelle Impostazioni;
- ha una scadenza («proxy_log_days», 30 giorni di serie): i file piu' vecchi vengono eliminati all'avvio e alla prima
  scrittura di ogni giorno;
- viene eliminato insieme al Vault («Svuota Vault»);
- non registra le sostituzioni irreversibili (etichette generiche come [PERSONA] o ████): solo le etichette numerate,
  le uniche che servono al ripristino;
- e' cifrato a riposo come il Vault (una riga sigillata per richiesta, secretbox); si legge dalla Dashboard
  (GET /api/session_log) o con read().
Prima era attivo di serie, in chiaro, senza scadenza, e sopravviveva allo svuotamento del Vault.
"""
import json
import os
import re
import threading
import time

from . import common, secretbox

FOLDER = "proxy_sessions"
_NUMBERED_RE = re.compile(r"^\[.+_\d{1,7}\]$", re.S)
_DAY_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.jsonl$")
_lock = threading.Lock()
_purged_day = [None]


def folder():
    return os.path.join(common.EXTRACTED_DIR, FOLDER)


def _key(create):
    if not secretbox.enabled():
        return None
    return secretbox.load_key(common.EXTRACTED_DIR, create=create)


def purge(days=None, now=None):
    """Elimina i file piu' vecchi di `days` giorni (predefinito: proxy_log_days). Restituisce quanti ne ha tolti."""
    if days is None:
        days = int(common.load_config().get("proxy_log_days", 30) or 30)
    limit = time.strftime("%Y-%m-%d", time.localtime((now or time.time()) - max(1, days) * 86400))
    removed = 0
    try:
        names = os.listdir(folder())
    except OSError:
        return 0
    for name in names:
        m = _DAY_RE.match(name)
        if m and m.group(1) < limit:
            common.remove_quietly(os.path.join(folder(), name))
            removed += 1
    return removed


def clear():
    """Elimina tutto il registro (con «Svuota Vault»)."""
    removed = 0
    try:
        names = os.listdir(folder())
    except OSError:
        return 0
    for name in names:
        if _DAY_RE.match(name):
            path = os.path.join(folder(), name)
            try:                                   # i valori non devono restare nei blocchi liberati
                size = os.path.getsize(path)
                with open(path, "r+b") as f:
                    f.write(b"\0" * size)
                    f.flush()
                    os.fsync(f.fileno())
            except OSError:
                pass
            common.remove_quietly(path)
            removed += 1
    return removed


def write(entities, path, cfg=None):
    """Aggiunge la mappa della richiesta, se il registro e' attivo. Mai eccezioni: il registro non deve fermare una
    richiesta gia' protetta. Restituisce True se ha scritto una riga."""
    try:
        cfg = cfg or common.load_config()
        if not entities or not cfg.get("save_proxy_logs", False):
            return False
        mapping = {e["label"]: e["word"] for e in entities
                   if isinstance(e, dict) and isinstance(e.get("label"), str) and isinstance(e.get("word"), str)
                   and _NUMBERED_RE.match(e["label"])}
        if not mapping:                            # solo sostituzioni irreversibili: niente da registrare
            return False
        day = time.strftime("%Y-%m-%d")
        line = json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "path": str(path or ""), "map": mapping},
                          ensure_ascii=False)
        key = _key(create=True)
        if key is not None:
            line = secretbox.seal_text(key, line, b"session-log")
        with _lock:
            os.makedirs(folder(), exist_ok=True)
            secretbox.protect_folder(folder())
            if _purged_day[0] != day:
                _purged_day[0] = day
                purge(int(cfg.get("proxy_log_days", 30) or 30))
            target = os.path.join(folder(), day + ".jsonl")
            with open(target, "a", encoding="utf-8") as f:
                f.write(line + "\n")
            secretbox.protect_file(target)
        return True
    except Exception:
        return False


def days():
    try:
        return sorted(m.group(1) for m in (_DAY_RE.match(n) for n in os.listdir(folder())) if m)
    except OSError:
        return []


def read(day):
    """Righe in chiaro del registro di un giorno (AAAA-MM-GG). Le righe non apribili (altra chiave) sono segnalate."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(day or "")):
        return []
    out = []
    try:
        key = _key(create=False)
    except secretbox.KeyUnavailable:
        key = None
    try:
        with open(os.path.join(folder(), day + ".jsonl"), "r", encoding="utf-8") as f:
            for raw in f:
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    out.append(json.loads(secretbox.open_text(key, raw, b"session-log")))
                except Exception:
                    out.append({"time": "", "path": "", "map": {}, "unreadable": True})
    except OSError:
        pass
    return out
