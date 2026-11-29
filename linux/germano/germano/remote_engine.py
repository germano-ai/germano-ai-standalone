"""Motore remoto: delega l'inferenza (modelli NER, OCR, visione) a un Germano Server della rete locale.

Vault, etichette, file e ripristino restano su QUESTO computer: al server si inviano solo i testi e le
immagini da analizzare e si ricevono soltanto posizioni, categorie e punteggi dei dati trovati. Il server
esegue lo stesso codice del motore locale con le impostazioni di questo computer (modelli e soglia), quindi i
risultati coincidono con quelli che si avrebbero in locale.

Interfaccia identica a germano.engine.Engine (load, classify_many, ocr, detect_faces, detect_signatures,
detect_plates, clear_cache, info, ocr_reader): il resto del programma non sa se il motore e' locale o remoto.
"""
import hashlib
import http.client
import io
import json
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict

from . import common
from .engine import NO_CANCEL

API_PATH = "/api/engine/v1"
# Versione del protocollo (resta 1: i client 1.00 e 1.10 accettano solo «api == 1») e sua revisione. Dalla revisione 2
# (2.00, SIS-06) il server pubblica in /info le impostazioni che comprende («settings»), la propria politica
# («policy») e i limiti («limits»): un client rifiuta il server se una impostazione attiva non e' fra quelle comprese,
# invece di vedersela ignorare in silenzio (un server 1.00 ignorava GLiNER2 e le categorie personalizzate).
API_VERSION = 1
API_REVISION = 2
# Impostazioni che influiscono sull'analisi del testo (dal registro unico di common.py): le altre si applicano
# comunque su questo computer.
TEXT_SETTINGS = common.ENGINE_TEXT_KEYS
# Cio' che comprende un server che non pubblica «settings» (1.00; la 1.10 dichiara in piu' «gliner2_pii» in /info)
LEGACY_TEXT_SETTINGS = ("enable_model_velvet", "enable_model_italian_ner", "ai_threshold")
LEGACY_110_TEXT_SETTINGS = ("enable_model_gliner2", "custom_pii_labels")
_MAX_BATCH_TEXTS = 64
_MAX_BATCH_CHARS = 200_000
# Prova di funzionamento (turno 26, rilievo del turno 25): all'aggancio e poi ogni 10 minuti il client manda al server
# una frase di controllo con dati FINTI scelti a caso; se il server non riconosce il nome, il client smette di usarlo
# (una risposta «nessun dato trovato» lascerebbe in chiaro tutto cio' che solo i modelli riconoscono).
SELF_TEST_EVERY_S = 600
_NAMES = ("Mario", "Giulia", "Luca", "Francesca", "Paolo", "Chiara", "Marco", "Elena", "Andrea", "Sara")
_SURNAMES = ("Rossi", "Bianchi", "Esposito", "Romano", "Colombo", "Ricci", "Marino", "Greco", "Bruno", "Gallo")
_CITIES = ("Milano", "Torino", "Bologna", "Firenze", "Bari", "Padova", "Verona", "Genova")


class EngineUnavailable(RuntimeError):
    """Il motore remoto non risponde o rifiuta la richiesta. Nessun dato e' stato inoltrato al cloud:
    l'operazione va ripetuta piu' tardi (i documenti in coda restano nella cartella input)."""


class RemoteRejected(Exception):
    """Il server ha rifiutato il contenuto inviato (non e' un problema di rete: riprovare non serve)."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _error_text(err):
    try:
        data = json.loads(err.read().decode("utf-8", errors="replace"))
        return str(data.get("error") or data.get("message") or err.reason)
    except Exception:
        return str(getattr(err, "reason", err))


def _network_problem(reason, base, timeout):
    """Messaggio comprensibile per i problemi di rete (gli stessi di Germano Client), invece del testo tecnico
    di Windows: dice cosa controllare."""
    import socket
    import urllib.parse
    u = urllib.parse.urlsplit(base)
    where = f"{u.hostname}:{u.port}" if u.port else (u.hostname or base)
    win = getattr(reason, "winerror", None)
    if isinstance(reason, (socket.timeout, TimeoutError)) or win == 10060:
        return (f"nessuna risposta da {where} entro {timeout:g} s: server spento o sovraccarico, firewall di Windows "
                "o indirizzo sbagliato")
    if isinstance(reason, ConnectionRefusedError) or win == 10061:
        return (f"{where} rifiuta la connessione: Germano non e' avviato su quel computer, non e' in modalita' Server "
                "o la porta e' sbagliata")
    if isinstance(reason, socket.gaierror):
        return f"il nome «{u.hostname}» non corrisponde a nessun computer raggiungibile"
    if isinstance(reason, ConnectionResetError) or win == 10054:
        return f"{where} ha interrotto la connessione"
    if win in (10051, 10065):
        return f"{where} non e' raggiungibile da questa rete"
    return f"collegamento a {where} non riuscito ({reason})"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class RemoteEngine:
    is_remote = True

    def __init__(self, base_url, token="", log=common.log, timeout=180, send_token=True):
        raw = (base_url or "").strip()
        url_token = None
        try:   # '192.168.1.10' -> http://192.168.1.10:8181; il Base URL '.../g/<token>/v1' porta con se' il token
            self.base, url_token = common.parse_server_url(raw)
        except ValueError:
            self.base = raw.rstrip("/")
        self.token = token or url_token or ""
        # 2.00 (SIS-02): il token si invia solo a un server scelto o confermato dall'utente (mai a uno appena
        # trovato dalla ricerca automatica e non ancora fissato)
        self.send_token = bool(send_token)
        self.instance_id = ""
        self.log = log
        self.timeout = timeout
        self.lock = threading.RLock()
        self.ocr_reader = None   # sentinella letta da formats/images.py: non None se il server ha l'OCR
        self.info = {"mode": "remote", "server": self.base, "ok": False}
        self._cache = OrderedDict()
        self._cache_max = 4000
        # In LAN non si passa mai dal proxy di sistema o aziendale, ne' si seguono redirect (niente leak di token).
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        self.latency_ms = None
        self.last_ok = 0.0
        self.last_error = ""
        self._untrusted = ""          # motivo per cui il server non ha superato la prova di funzionamento
        self._self_test_at = 0.0
        self._settings = {}

    # ------------------------------------------------------------------ HTTP
    def _call(self, path, payload=None, png=None, timeout=None, raw=None, rejected=()):
        """`raw`: corpo binario generico (file audio). `rejected`: codici HTTP con cui il server rifiuta QUEL
        contenuto (es. file non leggibile): diventano RemoteRejected invece di «motore non disponibile»."""
        headers = {"Accept": "application/json"}
        if self.token and self.send_token:
            headers["X-Germano-Auth"] = self.token
        data = None
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif png is not None:
            data = png
            headers["Content-Type"] = "image/png"
        elif raw is not None:
            data = raw
            headers["Content-Type"] = "application/octet-stream"
        req = urllib.request.Request(self.base + API_PATH + path, data=data, headers=headers,
                                     method="POST" if data is not None else "GET")
        t0 = time.perf_counter()
        try:
            with self._opener.open(req, timeout=timeout or self.timeout) as r:
                body = r.read()
        except urllib.error.HTTPError as e:
            msg = _error_text(e)
            if e.code in rejected:
                raise RemoteRejected(e.code, msg) from None
            self.last_error = msg
            if e.code in (401, 403):
                raise EngineUnavailable(f"Il Germano Server {self.base} ha rifiutato l'accesso ({e.code}): sul server "
                                        "e' attiva la gestione utenti, accedi con utente e password nelle "
                                        "Impostazioni (Modalita' e rete).") from None
            if e.code == 409:
                raise EngineUnavailable(f"Il Germano Server {self.base} delega a sua volta il motore a un altro "
                                        "server: scegline uno con il motore locale.") from None
            raise EngineUnavailable(f"Errore del Germano Server {self.base} ({e.code}): {msg}") from None
        except (urllib.error.URLError, OSError) as e:
            reason = getattr(e, "reason", e)
            self.last_error = str(reason)
            problem = _network_problem(reason, self.base, timeout or self.timeout)
            raise EngineUnavailable(f"Germano Server non raggiungibile: {problem}.") from None
        except http.client.HTTPException as e:   # risponde qualcosa che non e' un server web
            self.last_error = str(e)
            raise EngineUnavailable(f"{self.base} non risponde come un Germano Server ({e.__class__.__name__}).") from None
        try:
            out = json.loads(body.decode("utf-8"))
        except ValueError:
            raise EngineUnavailable(f"Risposta non valida dal Germano Server {self.base}.") from None
        self.latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        self.last_ok = time.time()
        self.last_error = ""
        return out

    # ------------------------------------------------------------------ ciclo di vita
    def load(self, settings=None):
        info = self._call("/info", timeout=10)
        if int(info.get("api") or 0) != API_VERSION:
            raise EngineUnavailable(f"Il Germano Server {self.base} usa una versione dell'API del motore non "
                                    "compatibile: aggiorna server e client alla stessa versione.")
        if info.get("engine_mode") == "remote":
            raise EngineUnavailable(f"Il Germano Server {self.base} delega a sua volta il motore a un altro "
                                    "server: scegline uno con il motore locale.")
        if not info.get("engine_ready"):
            raise EngineUnavailable(f"Il motore del Germano Server {self.base} non e' ancora pronto.")
        s = settings or {}
        self.instance_id = str(info.get("instance_id") or "")
        pin = str(s.get("remote_pin_id") or "")
        if pin and self.instance_id and self.instance_id != pin:
            raise EngineUnavailable(
                f"Il Germano Server {self.base} non e' quello confermato su questo computer (identificativo diverso): "
                "per sicurezza non viene usato. Se hai cambiato server, sceglilo di nuovo nelle Impostazioni "
                "(Modalita' e rete).")
        # Negoziazione delle capacita': ogni impostazione del testo ATTIVA qui deve essere compresa dal server
        supported = info.get("settings")
        if not isinstance(supported, list):
            supported = list(LEGACY_TEXT_SETTINGS) + (list(LEGACY_110_TEXT_SETTINGS) if "gliner2_pii" in info else [])
        unknown = []
        for k in TEXT_SETTINGS:
            if k in supported:
                continue
            spec = common.SETTINGS_BY_KEY[k]
            value = s.get(k, spec.default)
            if (spec.kind == "bool" and value) or (spec.kind == "labels" and str(value or "").strip()):
                unknown.append(spec.label or k)
        if unknown:
            raise EngineUnavailable(
                f"Il Germano Server {self.base} (versione {info.get('version') or 'precedente'}) non comprende: "
                + ", ".join(unknown) + ". Li ignorerebbe in silenzio: aggiorna il server alla stessa versione di "
                "questo computer oppure disattivali nelle Impostazioni (profilo PD).")
        self.ocr_reader = True if info.get("ocr") else None
        self.info = {
            "mode": "remote", "server": self.base, "server_name": info.get("name"),
            "server_version": info.get("version"), "device": info.get("device"), "precision": info.get("precision"),
            "privacy_filter": bool(info.get("privacy_filter")), "italian_ner": bool(info.get("italian_ner")),
            "gliner2_pii": bool(info.get("gliner2_pii")),
            "ocr": bool(info.get("ocr")), "ocr_rapidocr": bool(info.get("ocr_rapidocr")),
            "ocr_easyocr": bool(info.get("ocr_easyocr")), "latency_ms": self.latency_ms, "ok": True, "error": "",
            # 2.00: stato dell'ensemble OCR e dei rilevatori del server (None = server precedente, stato non dichiarato)
            "ocr_second": info.get("ocr_second"), "ocr_verify": info.get("ocr_verify"),
            "ocr_ensemble": info.get("ocr_ensemble"), "ocr_ensemble_reason": info.get("ocr_ensemble_reason") or "",
            "faces": info.get("faces"), "signatures": info.get("signatures"), "plates": info.get("plates"),
            "api_revision": int(info.get("api_revision") or 1), "server_policy": info.get("policy") or {},
            "instance_id": self.instance_id,
            # trascrizione audio del server (dalla 0.80): {"available": bool, "model": ...}
            "speech": info.get("speech") if isinstance(info.get("speech"), dict) else {"available": False},
        }
        self._settings = dict(settings or {})
        self.self_test()
        return self.info

    def self_test(self):
        """Prova di funzionamento: il server deve riconoscere il nome in una frase con dati finti casuali. Solleva
        EngineUnavailable (e blocca le richieste successive) se non lo riconosce. Saltata se nelle impostazioni di
        questo computer tutti i modelli del testo sono spenti (allora il server non deve trovare nulla)."""
        import random
        s = self._settings or {}
        if not (s.get("enable_model_velvet", True) or s.get("enable_model_italian_ner", True)
                or s.get("enable_model_gliner2", True)):
            return
        rnd = random.SystemRandom()
        name, surname, city = rnd.choice(_NAMES), rnd.choice(_SURNAMES), rnd.choice(_CITIES)
        text = (f"Il signor {name} {surname} abita in via Garibaldi {rnd.randint(2, 98)} a {city} e chiede il "
                f"rimborso della pratica {rnd.randint(100, 999)}.")
        a = text.index(surname)
        b = a + len(surname)
        sub = {k: s.get(k, common.DEFAULT_SETTINGS.get(k)) for k in TEXT_SETTINGS}
        out = self._call("/classify", {"texts": [text], "settings": sub}, timeout=120)
        res = out.get("results") if isinstance(out, dict) else None
        spans = res[0] if isinstance(res, list) and res and isinstance(res[0], list) else []
        try:
            found = any(int(sp[0]) < b and int(sp[1]) > a for sp in spans if isinstance(sp, list) and len(sp) >= 2)
        except (TypeError, ValueError):
            found = False                              # risposta malformata: prova non superata
        self._self_test_at = time.time()
        if found:
            self._untrusted = ""                       # solo una prova superata riabilita il server
        else:
            self._untrusted = (f"il Germano Server {self.base} non ha superato la prova di funzionamento (non riconosce "
                               "un nome evidente in una frase di controllo con dati finti): per sicurezza non viene usato")
            self.info.update(ok=False, error=self._untrusted)
            raise EngineUnavailable(self._untrusted[0].upper() + self._untrusted[1:] + ".")

    def ping(self):
        """Controllo periodico (non solleva eccezioni): aggiorna latenza e raggiungibilita' del server e, ogni
        SELF_TEST_EVERY_S secondi (o se l'ultima e' fallita), ripete la prova di funzionamento."""
        try:
            self._call("/info", timeout=5)
            if self._untrusted or time.time() - self._self_test_at > SELF_TEST_EVERY_S:
                self.self_test()
            self.info.update(ok=True, latency_ms=self.latency_ms, error="")
        except EngineUnavailable as e:
            self.info.update(ok=False, error=str(e))
        return bool(self.info.get("ok"))

    def _check_trusted(self):
        if self._untrusted:
            raise EngineUnavailable(self._untrusted[0].upper() + self._untrusted[1:] + ".")

    def clear_cache(self):
        with self.lock:
            self._cache.clear()

    # ------------------------------------------------------------------ testo
    def classify_many(self, texts, settings, cancel=None):
        """Come Engine.classify_many: per ogni testo gli span grezzi [(start, end, gruppo, score)]."""
        self._check_trusted()
        cancel = cancel or NO_CANCEL
        sub = {k: settings.get(k) for k in TEXT_SETTINGS}
        flags = json.dumps(sub, sort_keys=True)
        # un surrogato isolato non si puo' codificare nel JSON della richiesta (UnicodeEncodeError): stessa lunghezza
        texts = [common.no_lone_surrogates(t) if isinstance(t, str) else t for t in texts]
        results = [[] for _ in texts]
        pending = []
        for i, t in enumerate(texts):
            if not isinstance(t, str) or not t.strip():
                continue
            key = hashlib.sha1((flags + "\x00" + t).encode("utf-8", "surrogatepass")).hexdigest()
            with self.lock:
                hit = self._cache.get(key)
                if hit is not None:
                    self._cache.move_to_end(key)
            if hit is not None:
                results[i] = list(hit)
            else:
                pending.append((i, key))
        batch, size = [], 0
        for item in pending:
            tlen = len(texts[item[0]])
            if batch and (len(batch) >= _MAX_BATCH_TEXTS or size + tlen > _MAX_BATCH_CHARS):
                self._classify_batch(texts, batch, size, sub, results, cancel)
                batch, size = [], 0
            batch.append(item)
            size += tlen
        if batch:
            self._classify_batch(texts, batch, size, sub, results, cancel)
        return results

    def _classify_batch(self, texts, batch, size, sub, results, cancel):
        cancel.check()
        timeout = min(3600, max(60, size / 400))   # su CPU circa 400 token/s: margine ampio
        if getattr(cancel, "deadline", None):
            timeout = max(5, min(timeout, cancel.deadline - time.time()))
        out = self._call("/classify", {"texts": [texts[i] for i, _ in batch], "settings": sub}, timeout=timeout)
        res = out.get("results")
        if not isinstance(res, list) or len(res) != len(batch):
            raise EngineUnavailable("Risposta incompleta dal motore remoto.")
        for (i, key), spans in zip(batch, res):
            clean = tuple((int(s[0]), int(s[1]), str(s[2]), float(s[3])) for s in spans or [])
            results[i] = list(clean)
            with self.lock:
                self._cache[key] = clean
                if len(self._cache) > self._cache_max:
                    self._cache.popitem(last=False)

    # ------------------------------------------------------------------ audio
    def transcribe(self, path, settings=None, cancel=None, progress=None, extend=None):
        """Come Engine.transcribe: il file audio viene trascritto dal Germano Server (che non lo conserva); testo,
        Vault ed etichette restano su questo computer."""
        import os
        import urllib.parse
        from .speech import SpeechError
        self._check_trusted()
        cancel = cancel or NO_CANCEL
        settings = settings or {}
        if not (self.info.get("speech") or {}).get("available"):
            raise SpeechError(f"Il Germano Server {self.base} non offre la trascrizione audio: serve la versione 0.80 "
                              "o successiva, con il modello vocale installato.")
        size = os.path.getsize(path)
        if size > 200 * 1024 * 1024:
            raise SpeechError("File audio troppo grande per il motore remoto (massimo 200 MB): dividilo in parti o "
                              "elaboralo sul computer del server.")
        cancel.check()
        with open(path, "rb") as f:
            data = f.read()
        if progress:
            progress(f"audio: trascrizione sul Germano Server ({size / 2**20:.1f} MB)")
        if extend:
            extend(4 * 3600)             # la durata si conosce solo sul server: tempo ampio, poi vale la risposta
        query = urllib.parse.urlencode({
            "name": os.path.basename(path)[-80:], "speech_language": settings.get("speech_language") or "auto",
            "speech_max_minutes": int(settings.get("speech_max_minutes") or 240),
            "speech_engine": settings.get("speech_engine") or "ensemble"})
        try:
            out = self._call("/transcribe?" + query, raw=data, timeout=4 * 3600, rejected=(400, 404, 413, 422))
        except RemoteRejected as e:
            if e.code == 404:
                raise SpeechError(f"Il Germano Server {self.base} non offre la trascrizione audio: aggiornalo alla "
                                  "versione 0.80 o successiva.") from None
            raise SpeechError(str(e) or "Trascrizione non riuscita sul Germano Server.") from None
        out["segments"] = [(float(s), float(e), str(t)) for s, e, t in out.get("segments") or []]
        if out.get("alt_segments"):
            out["alt_segments"] = [str(x or "") for x in out.get("alt_segments") or []]
        return out

    # ------------------------------------------------------------------ immagini
    @staticmethod
    def _png(img):
        from PIL import Image
        if not isinstance(img, Image.Image):
            img = Image.fromarray(img)
        buf = io.BytesIO()
        img.save(buf, format="PNG", compress_level=1)   # senza perdita: OCR e riquadri identici al locale
        return buf.getvalue()

    def ocr_status(self, mode="ensemble"):
        """Stato dell'ensemble OCR dichiarato dal server (i server precedenti alla 2.00 non lo dichiarano)."""
        if str(mode or "ensemble").lower() != "ensemble" or self.info.get("ocr_ensemble") != "ridotto":
            return {"complete": True, "reason": ""}
        return {"complete": False, "reason": (self.info.get("ocr_ensemble_reason") or "un motore non disponibile")
                + " sul Germano Server"}

    def ocr(self, img_rgb, mode="ensemble"):
        """Righe lette dal server: OcrResult [(riquadro a 4 punti, testo, confidenza)] con `rotation` (2.00: una
        pagina ruotata viene raddrizzata dal server, che lo dichiara; i server precedenti non lo fanno)."""
        import urllib.parse
        from .engine import OcrResult
        if self.ocr_reader is None:
            return OcrResult()
        self._check_trusted()
        q = urllib.parse.urlencode({"ocr_mode": str(mode or "ensemble")})
        out = self._call("/ocr?" + q, png=self._png(img_rgb), timeout=900)
        res = OcrResult(([[float(p[0]), float(p[1])] for p in box], str(text), float(conf))
                        for box, text, conf in out.get("results") or [])
        try:
            res.rotation = int(out.get("rotation") or 0) % 4
        except (TypeError, ValueError):
            res.rotation = 0
        return res

    def _boxes(self, path, img):
        self._check_trusted()
        out = self._call(path, png=self._png(img), timeout=600)
        return [tuple(float(v) for v in b[:5]) for b in out.get("results") or []]

    def detect_faces(self, img_rgb):
        return self._boxes("/faces", img_rgb)

    def detect_signatures(self, pil_img):
        return self._boxes("/signatures", pil_img)

    def detect_plates(self, pil_img):
        return self._boxes("/plates", pil_img)


def find_server(settings, timeout=1.5):
    """Germano Server della LAN che condivide un motore locale pronto, esclusa questa installazione.
    Restituisce (url | None, elenco_server_trovati).
    2.00 (SIS-02). Le risposte al rilevamento non sono autenticate: chiunque sulla rete puo' rispondere. Quindi
    (1) nessuna preferenza per cio' che il server dichiara di se' (prima vinceva chi diceva «cuda»): l'ordine e'
    quello stabile di nome e indirizzo; (2) dopo la prima scelta il server e' FISSATO (remote_pin_id e
    remote_pin_addr in config.json): la ricerca automatica restituisce solo quel server, allo stesso indirizzo.
    Un server diverso, o lo stesso identificativo da un altro indirizzo, non viene usato finche' l'utente non lo
    sceglie di nuovo nelle Impostazioni."""
    import ipaddress
    from . import discovery
    found = discovery.discover(timeout=timeout, port=common.discovery_port(settings), broadcasts=discovery.broadcast_addresses(),
                               exclude_instance=settings.get("instance_id") or None)
    usable = []
    for s in found:
        if not (s.get("engine_shared") and s.get("engine_ready")):
            continue
        try:
            ip = ipaddress.ip_address(str(s.get("ip") or ""))
            port = int(s.get("port") or 0)
            if ip.is_link_local or ip.is_unspecified or not 1 <= port <= 65535:
                continue
        except ValueError:
            continue
        usable.append(s)
    pin_id = str(settings.get("remote_pin_id") or "")
    pin_host = _host_of(settings.get("remote_pin_addr"))
    if pin_id:
        usable = [s for s in usable if str(s.get("instance_id") or "") == pin_id
                  and (not pin_host or str(s.get("ip")) == pin_host)]
    usable.sort(key=lambda s: (str(s.get("name") or ""), str(s.get("ip") or ""), int(s.get("port") or 0)))
    if not usable:
        return None, found
    s = usable[0]
    return f"http://{s['ip']}:{s['port']}", found


def _host_of(url):
    import urllib.parse
    try:
        return urllib.parse.urlsplit(str(url or "")).hostname or ""
    except ValueError:
        return ""


def pinned(settings, base):
    """True se `base` e' il server gia' confermato su questo computer (stesso indirizzo del server fissato)."""
    return bool(settings.get("remote_pin_id")) and _host_of(settings.get("remote_pin_addr")) == _host_of(base) != ""
