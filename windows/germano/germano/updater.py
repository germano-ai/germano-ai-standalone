"""Aggiornamenti silenziosi di Germano AI, come Google Chrome.

Unica fonte: https://download.germano.ai/ (nessun servizio di terzi). Il server pubblica gli installer in un solo
file e un piccolo indice:
- https://download.germano.ai/version.json
      {"version": "0.71", "notes": "...", "files": {"windows": {"file": "germano-0.71.exe", "size": 123},
       "macos": {...}, "linux": {...}, "windows-client": {...}, ...}}
  (i nomi dei file sono relativi a download.germano.ai; sono accettati anche indirizzi completi);
- https://download.germano.ai/germano-<versione>.exe (.pkg per macOS, .deb per Linux).
Se version.json mancasse, si legge l'elenco dei file della pagina https://download.germano.ai/ e si sceglie
l'installer con la versione più alta.

Comportamento predefinito (check_updates e auto_update attivi), senza finestre né avvisi che interrompono:
1. controllo in background, solo se il sistema segnala una connessione a Internet (Windows: Network List Manager, lo
   stato già noto al sistema, nessuna connessione aperta per scoprirlo), 20 secondi dopo l'avvio e poi ogni 6 ore;
2. download a bassa priorità (il thread lavora in «modalità background» di Windows: processore, disco e memoria
   lasciati prima a tutto il resto), nella cartella tecnica dell'utente, con la verifica del pacchetto (dalla 0.80):
   - prima di scaricare, la dimensione dichiarata da version.json si confronta con quella che il server annuncia per
     il file (Content-Length): se l'indice non descrive il file pubblicato e non c'è un'impronta, non si scarica
     nulla (errore di pubblicazione: fino alla 0.70 si scaricavano ogni volta alcuni GB per poi scartarli);
   - durante il download si calcola l'impronta SHA-256; se version.json la dichiara («sha256» della voce) deve
     coincidere, ed è lei a decidere (una dimensione dichiarata sbagliata viene solo annotata nel registro);
   - senza impronta vale la dimensione dichiarata, come prima; in ogni caso il download deve essere completo e il
     file deve avere la struttura di un installer;
   - un pacchetto che non supera la verifica non viene riscaricato in automatico finché indice e file pubblicati
     restano gli stessi (failed_download.json); «Controlla ora» riprova comunque;
3. Windows: preparazione in background. L'installer scaricato copia la nuova versione accanto a quella in uso
   (germano-<v>.exe --update --silent --stage: cartella «Germano AI.nuovo», priorità minima, Germano resta aperto);
4. al successivo avvio di Germano (o con «Riavvia per aggiornare») la versione preparata prende il posto di quella in
   uso in pochi secondi, senza finestre (--apply-staged), e Germano si riapre da solo. Cartelle di lavoro, Vault e
   impostazioni restano intatti; l'esito (install_result.json) compare solo nelle Impostazioni › Aggiornamenti.
macOS e Linux: il pacchetto nuovo viene scaricato allo stesso modo, in silenzio; l'installazione richiede il sistema
(Installer di macOS, gestore dei pacchetti di Linux con la password di amministratore), quindi la Dashboard mostra
solo un indicatore discreto «Aggiornamento pronto» che apre il pacchetto quando lo decide l'utente.
Se un aggiornamento automatico non va a buon fine non viene ripetuto a ogni avvio: si può riprovare dalle Impostazioni.
"""
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import urllib.parse

from . import common

from . import update_keys

DOWNLOAD_BASE = "https://download.germano.ai/"   # unica fonte degli aggiornamenti
INDEX_FILE = "version.json"
OFFICIAL_HOSTS = ("download.germano.ai",)         # solo l'host esatto di download ufficiale
MAX_REDIRECTS = 5
MAX_SIZE = 10 * 1024 ** 3       # tetto di sicurezza sullo stream di download (10 GB)
FIRST_CHECK_DELAY = 20          # secondi dopo l'avvio
CHECK_INTERVAL = 6 * 3600       # controllo periodico
SIZE_ESTIMATE = 3 * 1024 ** 3   # se il server non indica la dimensione: stima prudente per lo spazio su disco
INSTALL_SPACE = 8 * 1024 ** 3   # spazio per la nuova copia del programma preparata accanto a quella in uso
STAGE_TIMEOUT = 90 * 60         # preparazione in background: oltre si rinuncia (si riprova al controllo successivo)
SFX_MAGIC = b"GERMANO.SFX.0001"
SFX_TRAILER = struct.Struct("<16sQQQQ")
INSTALLER_RE = re.compile(r"^germano-(\d+(?:\.\d+)+(?:-[A-Za-z]+\d*)?)\.(exe|pkg|deb)$", re.IGNORECASE)
NLM_CLSID = "{DCB00C01-570F-4A9B-8D69-199FDBA5723B}"  # Network List Manager di Windows
IDLE_PRIORITY_CLASS = 0x00000040
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_NO_WINDOW = 0x08000000


def _update_dir():
    """Cartella degli aggiornamenti: quella tecnica dell'utente se Germano è installato (indicata dal launcher con
    GERMANO_TECH_DIR, oppure in germano_install.json), altrimenti update/ accanto al programma (copia portatile)."""
    if os.environ.get("GERMANO_TECH_DIR"):
        return os.path.join(os.environ["GERMANO_TECH_DIR"], "update")
    info = common.read_json(os.path.join(common.BASE_DIR, "germano_install.json"), None)
    if isinstance(info, dict) and info.get("tech_dir"):
        return os.path.join(info["tech_dir"], "update")
    return os.path.join(common.BASE_DIR, "update")


UPDATE_DIR = _update_dir()
READY_FILE = os.path.join(UPDATE_DIR, "ready.json")
RESULT_FILE = os.path.join(UPDATE_DIR, "install_result.json")
STAGE_FILE = os.path.join(UPDATE_DIR, "stage_result.json")   # esito della preparazione in background (Windows)
REJECTED_FILE = os.path.join(UPDATE_DIR, "rejected.json")    # versione annunciata ma con un installer diverso
FAILED_FILE = os.path.join(UPDATE_DIR, "failed_download.json")   # pacchetto pubblicato che non supera la verifica
LOG_FILE = os.path.join(UPDATE_DIR, "update.log")
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
# Resti del meccanismo precedente alla 0.60 (ZIP estratto e sostituzione file per file).
LEGACY_DIRS = [os.path.join(common.BASE_DIR, "update", d) for d in ("download", "new", "old", "installer")]


class UpdateError(Exception):
    pass


# ------------------------------------------------------------------------------------------------ utilità
def ulog(msg):
    try:
        os.makedirs(UPDATE_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except OSError:
        pass


def background_priority():
    """Il thread che chiama lavora a bassa priorità: su Windows «modalità background» (processore, disco e memoria);
    su Linux un valore nice alto per il solo thread. Mai un errore se non è possibile."""
    try:
        if os.name == "nt":
            import ctypes
            k32 = ctypes.windll.kernel32
            k32.GetCurrentThread.restype = ctypes.c_void_p
            k32.SetThreadPriority.argtypes = [ctypes.c_void_p, ctypes.c_int]
            k32.SetThreadPriority(k32.GetCurrentThread(), 0x00010000)   # THREAD_MODE_BACKGROUND_BEGIN
        elif sys.platform.startswith("linux") and hasattr(os, "setpriority"):
            os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 15)
    except Exception:
        pass


def parse_version(v):
    """'0.51-alpha' -> tupla confrontabile; una versione stabile vale più della stessa alpha/beta/rc."""
    m = re.match(r"^\s*v?(\d+(?:\.\d+)*)(?:[-.]?([A-Za-z]+)\.?(\d*))?\s*$", str(v or ""))
    if not m:
        return None
    nums = tuple(int(x) for x in m.group(1).split("."))[:4]
    nums += (0,) * (4 - len(nums))
    tag = (m.group(2) or "").lower()
    rank = {"alpha": 0, "a": 0, "beta": 1, "b": 1, "rc": 2}.get(tag, 3 if not tag else 0)
    return nums + (rank, int(m.group(3) or 0))


def is_newer(remote, local):
    r, l = parse_version(remote), parse_version(local)
    return r is not None and l is not None and r > l


def platform_key():
    if os.name == "nt":
        return "windows"
    return "macos" if sys.platform == "darwin" else "linux"


PLATFORM_EXT = {"windows": "exe", "macos": "pkg", "linux": "deb"}


def windows_reports_online():
    """True solo se il sistema indica una connessione a Internet attiva. Non apre connessioni.
    Windows: Network List Manager. macOS e Linux: si considera in linea (il controllo resta silenzioso e fallisce
    senza conseguenze se la rete non c'è)."""
    if os.environ.get("GERMANO_OFFLINE") == "1":
        return False
    if os.name != "nt":
        return True
    try:
        import pythoncom
        import win32com.client
    except Exception:
        return False
    try:
        pythoncom.CoInitialize()
    except Exception:
        pass
    try:
        nlm = win32com.client.Dispatch(NLM_CLSID)
        try:
            return bool(nlm.IsConnectedToInternet)
        finally:
            del nlm
    except Exception:
        return False
    finally:
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def source():
    """(indirizzo base, host ammessi, https obbligatorio). GERMANO_UPDATE_URL permette un mirror interno o un
    server di collaudo; in quel caso HTTP è ammesso solo verso questo stesso computer."""
    custom = os.environ.get("GERMANO_UPDATE_URL")
    if custom:
        base = custom if custom.endswith("/") else custom + "/"
        host = (urllib.parse.urlparse(base).hostname or "").lower()
        if not host or host.endswith("."):
            return base, (), True
        return base, (host,), host not in ("127.0.0.1", "localhost", "::1")
    return DOWNLOAD_BASE, OFFICIAL_HOSTS, True


def allowed(url):
    _base, hosts, https = source()
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        return False
    if parsed.scheme != "https" and (https or parsed.scheme != "http"):
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    host = (parsed.hostname or "").lower()
    if not host or host.endswith("."):
        return False
    return host in hosts


def index_entry(data, key, default_name):
    """(nome o indirizzo, dimensione | None, sha256 | None | 'INVALID') di una voce di version.json."""
    files = data.get("files") if isinstance(data.get("files"), dict) else {}
    entry = files.get(key, data.get(key))
    size = digest = None
    if isinstance(entry, dict):
        size, digest = entry.get("size"), entry.get("sha256")
        entry = entry.get("url") or entry.get("file")
    if not entry:
        entry = default_name
    name = os.path.basename(urllib.parse.urlparse(str(entry)).path)
    for table, current in (("sha256", digest), ("sizes", size)):
        extra = data.get(table)
        if current in (None, "") and isinstance(extra, dict) and extra.get(name) not in (None, ""):
            if table == "sha256":
                digest = extra[name]
            elif not size:
                size = extra[name]
    try:
        size = int(size) if size else None
    except (TypeError, ValueError):
        size = None
    if digest is not None and str(digest).strip() != "":
        d = str(digest).strip().lower()
        digest = d if SHA256_RE.match(d) else "INVALID"
    else:
        digest = None
    return str(entry), size, digest


def parse_index(data, base):
    """Voce di version.json per questa piattaforma: {version, url, name, size, sha256, notes} oppure None."""
    if not isinstance(data, dict):
        return None
    ver = str(data.get("version") or "").strip()
    if not parse_version(ver):
        return None
    key = platform_key()
    entry, size, digest = index_entry(data, key, f"germano-{ver}.{PLATFORM_EXT[key]}")   # convenzione dei nomi
    if digest == "INVALID":
        return None
    url = urllib.parse.urljoin(base, entry)
    name = os.path.basename(urllib.parse.urlparse(url).path)
    m = INSTALLER_RE.match(name)
    if not m or m.group(2).lower() != PLATFORM_EXT[key]:
        return None
    return {"version": ver, "url": url, "name": name, "size": size, "sha256": digest, "notes": data.get("notes")}


def publication_signature(release, headers):
    """Che cosa è pubblicato in questo momento per una versione: voce dell'indice + file sul server. Se un pacchetto
    non supera la verifica non lo si riscarica finché questa firma resta la stessa."""
    return {"version": release.get("version"), "url": release.get("url"), "size": release.get("size"),
            "sha256": release.get("sha256"), "server_length": headers.get("Content-Length"),
            "server_modified": headers.get("Last-Modified"), "server_etag": headers.get("ETag")}


def verify_download(release, done, content_length, digest):
    """Esito della verifica di un pacchetto scaricato: None se valido, altrimenti il motivo (per l'utente).
    Su host ufficiali/HTTPS l'impronta SHA-256 è obbligatoria."""
    if content_length and done != content_length:
        return f"Download incompleto ({done} byte su {content_length}): riprova più tardi."
    declared, expected = release.get("size"), release.get("sha256")
    if expected:
        if not SHA256_RE.match(str(expected)) or digest != str(expected).lower():
            return ("Il pacchetto scaricato non corrisponde all'impronta SHA-256 dichiarata da version.json: non "
                    "viene installato. Va corretto su download.germano.ai.")
        return None
    if source()[2]:
        return ("version.json non dichiara un'impronta SHA-256 valida per questo pacchetto: non viene installato. "
                "Va corretto su download.germano.ai.")
    if declared and done != declared:
        return (f"Il pacchetto scaricato ha una dimensione diversa da quella dichiarata da version.json ({done} byte "
                f"invece di {declared}): non viene installato. Va corretto su download.germano.ai.")
    return None


def check_installer(path):
    """Completezza dell'installer Windows scaricato (non è un controllo crittografico): eseguibile Windows con la
    coda dell'installer in un solo file e l'archivio per intero."""
    try:
        with open(path, "rb") as f:
            if f.read(2) != b"MZ":
                return False
            size = f.seek(0, 2)
            if size < SFX_TRAILER.size + 1024:
                return False
            f.seek(size - SFX_TRAILER.size)
            magic, ko, kl, po, pl = SFX_TRAILER.unpack(f.read(SFX_TRAILER.size))
        return magic == SFX_MAGIC and 0 < ko and ko + kl <= po and po + pl == size - SFX_TRAILER.size
    except OSError:
        return False


def check_package(path, platform=None):
    """Completezza del pacchetto scaricato: installer Windows in un solo file, pacchetto macOS (archivio xar) o
    pacchetto Debian (archivio ar)."""
    platform = platform or platform_key()
    if platform == "windows":
        return check_installer(path)
    magic = {"macos": b"xar!", "linux": b"!<arch>\n"}[platform]
    try:
        with open(path, "rb") as f:
            return f.read(len(magic)) == magic and os.path.getsize(path) > 1024
    except OSError:
        return False


def _inside_dir(path, root):
    try:
        rp = os.path.normcase(os.path.realpath(path))
        rr = os.path.normcase(os.path.realpath(root))
        return rp != rr and os.path.commonpath([rp, rr]) == rr
    except (OSError, ValueError):
        return False


def _file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def _replace_retry(src, dst):
    for attempt in range(10):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.05 * (attempt + 1))


def _verify_ready_package(ready):
    """Ri-verifica contenimento percorso, formato e SHA-256 dell'installer subito prima di eseguirlo."""
    inst = str((ready or {}).get("installer") or "")
    if not inst or not _inside_dir(inst, UPDATE_DIR) or not os.path.isfile(inst):
        raise UpdateError("Percorso dell'installer di aggiornamento non valido o fuori dalla cartella degli aggiornamenti.")
    m = INSTALLER_RE.match(os.path.basename(inst))
    if not m or m.group(2).lower() != PLATFORM_EXT[platform_key()]:
        raise UpdateError("Nome dell'installer di aggiornamento non valido.")
    if not check_package(inst):
        raise UpdateError("L'installer scaricato non è integro.")
    expected = str(ready.get("sha256") or "").strip().lower()
    if expected:
        if not SHA256_RE.match(expected) or _file_sha256(inst) != expected:
            raise UpdateError("L'impronta SHA-256 dell'installer pronto non corrisponde più: esecuzione bloccata.")
    elif source()[2]:
        raise UpdateError("Impronta SHA-256 dell'aggiornamento mancante: esecuzione bloccata.")
    return inst


def read_ready():
    """Aggiornamento scaricato e pronto da installare (più recente della versione in uso), oppure None."""
    data = common.read_json(READY_FILE, None)
    if not isinstance(data, dict) or not data.get("installer"):
        return None
    inst = str(data["installer"])
    if not _inside_dir(inst, UPDATE_DIR) or not os.path.isfile(inst):
        return None
    m = INSTALLER_RE.match(os.path.basename(inst))
    if not m or m.group(2).lower() != PLATFORM_EXT[platform_key()]:
        return None
    if not is_newer(data.get("version"), common.get_version()):
        return None
    return data


def staged_ok(ready):
    """La nuova versione è già stata copiata accanto a quella in uso (preparazione in background riuscita)?"""
    if not ready or not ready.get("staged") or not ready.get("staged_dir"):
        return False
    parent = os.path.dirname(os.path.realpath(common.BASE_DIR))
    if not _inside_dir(ready["staged_dir"], parent):
        return False
    marker = common.read_json(os.path.join(ready["staged_dir"], "germano_staged.json"), None)
    return isinstance(marker, dict) and marker.get("version") == ready.get("version")


def last_result():
    data = common.read_json(RESULT_FILE, None)
    return data if isinstance(data, dict) else None


def read_rejected():
    """Versione annunciata da version.json il cui installer conteneva un'altra versione (errore di pubblicazione)."""
    data = common.read_json(REJECTED_FILE, None)
    if not isinstance(data, dict) or not is_newer(data.get("version"), common.get_version()):
        return None
    return data


def rejected_message(rejected):
    return (f"Il server annuncia la versione {rejected['version']}, ma il suo installer contiene la versione "
            f"{rejected.get('found') or '?'}: l'aggiornamento non è stato applicato e non verrà riscaricato in "
            "automatico. Va corretto su download.germano.ai; puoi riprovare con «Controlla ora».")


def _kill_tree(proc):
    """Ferma l'avviatore dell'installer e l'installer Python avviato da lui (che tiene il blocco «installazione in
    corso»)."""
    try:
        import psutil
        parent = psutil.Process(proc.pid)
        for child in parent.children(recursive=True):
            try:
                child.kill()
            except Exception:
                pass
        parent.kill()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def open_package(path):
    """macOS e Linux: apre il pacchetto scaricato con il programma di installazione del sistema."""
    if sys.platform == "darwin":
        subprocess.Popen(["open", path], close_fds=True)
    else:
        subprocess.Popen(["xdg-open", path], close_fds=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)


# ------------------------------------------------------------------------------------------------ servizio
class Updater:
    """Controllo, download, preparazione e avvio degli aggiornamenti (vive nel processo del server)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.check_now = threading.Event()
        self.worker = None
        self._stage_proc = None
        self.state = {"state": "idle", "current": common.get_version(), "latest": None, "available": False,
                      "online": None, "checked_at": None, "error": None, "progress": None, "notes": None,
                      "url": None, "source": source()[0], "platform": platform_key(), "staged": False,
                      "manual": platform_key() != "windows", "silent": True}
        cleanup_after_install()
        ready = read_ready()
        rejected = read_rejected()
        if ready:
            self.state.update(state="ready", latest=ready.get("version"), available=True,
                              attempts=int(ready.get("attempts") or 0), staged=staged_ok(ready),
                              ready_since=ready.get("downloaded"))
        elif rejected:
            self.state.update(state="error", latest=rejected["version"], error=rejected_message(rejected))

    def _set(self, **kw):
        with self.lock:
            self.state.update(kw)

    def snapshot(self):
        with self.lock:
            snap = dict(self.state)
        result = last_result()
        if result:
            snap["last_install"] = result
        if snap.get("state") == "ready" and snap.get("manual"):
            ready = read_ready() or {}
            snap["package"] = os.path.basename(ready.get("installer") or "")
            if platform_key() == "linux" and snap["package"]:
                snap["install_command"] = f"sudo apt install ./{snap['package']}"
        return snap

    # -------------------------------------------------------------- controllo periodico
    def start_background(self):
        if self.worker and self.worker.is_alive():
            return

        def loop():
            background_priority()          # tutto il lavoro degli aggiornamenti a bassa priorità
            timeout = FIRST_CHECK_DELAY
            while not self.stop_event.is_set():
                self.check_now.wait(timeout)
                timeout = CHECK_INTERVAL
                if self.stop_event.is_set():
                    return
                manual = self.check_now.is_set()
                self.check_now.clear()
                cfg = common.load_config()
                if not (manual or cfg.get("check_updates", True)):
                    continue
                try:
                    # 2.00 (INT-03): l'installazione automatica e' spenta di serie e, anche accesa, vale solo per
                    # un indice con firma valida (vedi check)
                    self.check(manual=manual, auto_download=bool(cfg.get("auto_update", False)) or manual)
                except UpdateError as e:
                    self._set(state="error", error=str(e), progress=None)
                    ulog(f"Aggiornamento non riuscito: {e}")
                except Exception as e:  # mai bloccare il server per un aggiornamento
                    self._set(state="error", error=f"Errore imprevisto: {e}", progress=None)
                    ulog(f"Errore imprevisto: {e}")

        self.worker = threading.Thread(target=loop, daemon=True, name="updater")
        self.worker.start()

    def request_check(self):
        self.check_now.set()

    def busy(self):
        with self.lock:
            return self.state.get("state") in ("checking", "downloading", "staging", "installing")

    def check(self, manual=False, auto_download=True):
        if self.busy():
            return self.snapshot()
        ready = read_ready()
        if ready:
            # 2.00 (INT-12): un pacchetto pronto che non si installa non blocca piu' i controlli. Se l'indice offre
            # una versione piu' recente di quella pronta, il pacchetto vecchio viene scartato e si prosegue.
            newer = None
            if int(ready.get("attempts") or 0) >= 1 and (manual or windows_reports_online()):
                try:
                    newer = self.find_latest()
                except UpdateError:
                    newer = None
            if newer and is_newer(newer["version"], ready.get("version")):
                ulog(f"La versione pronta {ready.get('version')} non si e' installata ed e' superata dalla "
                     f"{newer['version']}: si scarta.")
                common.remove_quietly(ready.get("installer") or "")
                common.remove_quietly(READY_FILE)
                common.remove_quietly(STAGE_FILE)
            else:
                # già scaricato: su Windows si completa la preparazione in background se manca (es. Germano chiuso
                # mentre si preparava), poi si aspetta il riavvio
                if platform_key() == "windows" and not staged_ok(ready) and auto_download:
                    self.stage(ready)
                return self.snapshot()
        online = True if manual else windows_reports_online()
        self._set(online=online)
        if not online:
            self._set(state="idle", error=None)
            return self.snapshot()  # nessuna connessione: nessun tentativo di rete
        self._set(state="checking", error=None)
        latest = self.find_latest()
        current = common.get_version()
        self._set(checked_at=time.time(), latest=latest["version"] if latest else current,
                  notes=(latest or {}).get("notes"), url=(latest or {}).get("url"), checked_manual=manual)
        if not latest or not is_newer(latest["version"], current):
            self._set(state="uptodate", available=False)
            return self.snapshot()
        rejected = read_rejected()
        if rejected and rejected["version"] == latest["version"] and not manual:
            self._set(state="error", available=True, error=rejected_message(rejected))
            return self.snapshot()   # stesso installer sbagliato: niente nuovo download automatico (si riprova a mano)
        signed = bool(latest.get("signed"))
        self._set(state="available", available=True, signed=signed)
        ulog(f"Disponibile la versione {latest['version']} (installata {current}): {latest['url']} "
             f"(indice {'firmato' if signed else 'NON firmato'})")
        if not signed and not manual:
            # 2.00 (INT-03): senza una firma valida dell'indice l'aggiornamento viene solo segnalato
            self._set(error=None, unsigned_notice=True)
            ulog("Indice degli aggiornamenti senza firma valida: nessun download automatico. L'aggiornamento resta "
                 "disponibile su richiesta dalla Dashboard.")
            return self.snapshot()
        if auto_download:
            self.download(latest, manual=manual)
            if platform_key() == "windows":
                self.stage(read_ready())
        return self.snapshot()

    @staticmethod
    def _session():
        import requests
        s = requests.Session()
        s.headers["User-Agent"] = f"GermanoAI-Updater/{common.get_version()}"
        return s

    @staticmethod
    def _get(s, url, stream=False, timeout=30):
        """GET che segue i reindirizzamenti solo verso indirizzi ammessi (download.germano.ai, HTTPS)."""
        for _ in range(MAX_REDIRECTS + 1):
            if not allowed(url):
                raise UpdateError("Indirizzo di aggiornamento non ammesso: "
                                  f"{urllib.parse.urlparse(url).scheme}://{urllib.parse.urlparse(url).hostname}")
            try:
                r = s.get(url, allow_redirects=False, stream=stream, timeout=timeout)
            except Exception as e:
                raise UpdateError(f"{urllib.parse.urlparse(url).hostname} non raggiungibile: {e}") from None
            location = r.headers.get("Location")
            if r.status_code in (301, 302, 303, 307, 308) and location:
                r.close()
                url = urllib.parse.urljoin(url, location)
                continue
            return r
        raise UpdateError("Troppi reindirizzamenti dal server degli aggiornamenti.")

    def find_latest(self, s=None):
        """Legge esclusivamente version.json da download.germano.ai (nessun ripiego HTML privo di impronta SHA-256)."""
        s = s or self._session()
        base = source()[0]
        # L'indice si legge in flusso e al massimo per 1 MB: «r.content[:1 << 20]» scaricava prima TUTTA la risposta in
        # memoria (qualunque dimensione avesse) e solo dopo la tagliava.
        with self._get(s, urllib.parse.urljoin(base, INDEX_FILE), stream=True, timeout=15) as r:
            if r.status_code != 200:
                raise UpdateError(f"download.germano.ai ha risposto con il codice {r.status_code}.")
            try:
                body = r.raw.read((1 << 20) + 1, decode_content=True)
                release = parse_index(json.loads(body.decode("utf-8-sig")), base) if len(body) <= 1 << 20 else None
            except (ValueError, OSError):
                release = None
            except Exception as e:           # connessione caduta a meta' lettura (eccezioni di urllib3)
                raise UpdateError(f"Lettura dell'indice degli aggiornamenti interrotta: {type(e).__name__}") from None
        if not release:
            raise UpdateError("Indice degli aggiornamenti (version.json) non valido o incompleto.")
        release["signed"] = self._index_signed(s, base, body)
        return release

    def _index_signed(self, s, base, index_bytes):
        """True se version.json.sig e' una firma Ed25519 valida dei byte dell'indice appena letti (update_keys)."""
        if not update_keys.UPDATE_PUBLIC_KEYS:
            return False
        try:
            with self._get(s, urllib.parse.urljoin(base, update_keys.SIGNATURE_FILE), stream=True, timeout=15) as r:
                if r.status_code != 200:
                    return False
                sig = r.raw.read(update_keys.MAX_SIGNATURE_BYTES + 1, decode_content=True)
        except Exception:
            return False
        return update_keys.verify_index(index_bytes, sig)

    # -------------------------------------------------------------- download (in background, bassa priorità)
    def download(self, release, manual=False):
        version = release["version"]
        background_priority()
        declared, expected_sha = release.get("size"), release.get("sha256")
        if not expected_sha and source()[2]:
            raise UpdateError("version.json non dichiara un'impronta SHA-256 valida per questo pacchetto: "
                              "download annullato.")
        s = self._session()
        try:
            os.makedirs(UPDATE_DIR, exist_ok=True)
            free = shutil.disk_usage(UPDATE_DIR).free
        except OSError as e:
            raise UpdateError(f"La cartella degli aggiornamenti non è scrivibile: {e}") from None
        path = os.path.join(UPDATE_DIR, release["name"])
        if not _inside_dir(path, UPDATE_DIR):
            raise UpdateError("Nome del file di aggiornamento non valido.")
        part = path + ".part"
        self._set(state="downloading", progress={"done": 0, "total": release.get("size") or 0}, error=None)
        s.headers["Accept-Encoding"] = "identity"     # il pacchetto così com'è: Content-Length = byte del file
        with self._get(s, release["url"], stream=True, timeout=60) as r:
            if r.status_code != 200:
                raise UpdateError(f"Download non riuscito (codice {r.status_code}).")
            try:
                content_length = int(r.headers.get("Content-Length") or 0)
            except ValueError:
                content_length = 0
            if (r.headers.get("Content-Encoding") or "identity").lower() not in ("", "identity"):
                content_length = 0                        # trasferimento compresso: la lunghezza non è quella del file
            if content_length > MAX_SIZE:
                raise UpdateError("File di aggiornamento troppo grande.")
            signature = publication_signature(release, r.headers)
            failed = common.read_json(FAILED_FILE, None)
            if not manual and isinstance(failed, dict) and failed.get("signature") == signature:
                # stesso indice e stesso file della volta scorsa: riscaricarlo darebbe lo stesso esito
                raise UpdateError(str(failed.get("reason") or "Il pacchetto pubblicato non supera la verifica.")
                                  + " Non viene riscaricato in automatico finché non viene corretto.")
            if declared and content_length and declared != content_length:
                note = (f"version.json dichiara {declared} byte per {release['name']}, ma il file pubblicato ne ha "
                        f"{content_length} (differenza {content_length - declared:+d})")
                if not expected_sha:
                    # indice e file non corrispondono e non c'è un'impronta per decidere: nessun download inutile
                    reason = (f"{note[0].upper() + note[1:]}: l'indice degli aggiornamenti non descrive il file "
                              "pubblicato, quindi non è stato scaricato nulla. Va corretto su download.germano.ai.")
                    ulog(reason)
                    raise UpdateError(reason)
                ulog(f"Avviso: {note}; decide l'impronta SHA-256.")
            size = content_length or declared or 0
            space = (size or SIZE_ESTIMATE) + (INSTALL_SPACE if platform_key() == "windows" else 0)
            if free < space:
                raise UpdateError(f"Spazio insufficiente: servono circa {space / 1024 ** 3:.1f} GB liberi per scaricare e "
                                  "preparare l'aggiornamento.")
            ulog(f"Download di {release['url']} ({size or '?'} byte)...")
            done, last, digest = 0, 0.0, hashlib.sha256()
            try:
                with open(part, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        if self.stop_event.is_set():
                            raise UpdateError("Download interrotto.")
                        if not chunk:
                            continue
                        f.write(chunk)
                        digest.update(chunk)
                        done += len(chunk)
                        if done > MAX_SIZE:
                            raise UpdateError("File di aggiornamento troppo grande.")
                        if time.time() - last > 0.5:
                            last = time.time()
                            self._set(progress={"done": done, "total": size})
            except UpdateError:
                common.remove_quietly(part)
                raise
            except Exception as e:
                common.remove_quietly(part)
                raise UpdateError(f"Download interrotto: {e}") from None
        problem = verify_download(release, done, content_length, digest.hexdigest())
        if problem is None and not check_package(part):
            problem = "Il file scaricato non è un installer di Germano AI completo: riprova più tardi."
        if problem:
            common.remove_quietly(part)
            if not (content_length and done != content_length):
                # non è un'interruzione di rete: è il pacchetto pubblicato a non andare; lo si ricorda
                common.atomic_write_json(FAILED_FILE, {"signature": signature, "reason": problem, "time": time.time(),
                                                       "sha256_found": digest.hexdigest(), "bytes": done})
            ulog(f"Pacchetto {release['name']} scartato: {problem}")
            raise UpdateError(problem)
        _replace_retry(part, path)
        common.remove_quietly(FAILED_FILE)
        common.atomic_write_json(READY_FILE, {"version": version, "installer": path, "downloaded": time.time(),
                                              "signed": bool(release.get("signed")), "manual": bool(manual),
                                              "attempts": 0, "staged": False, "sha256": digest.hexdigest(),
                                              "verified": "sha256" if expected_sha else ("size" if declared else "structure")})
        common.remove_quietly(RESULT_FILE)   # l'esito di un tentativo precedente non vale per il nuovo download
        self._set(state="ready", progress=None, latest=version, available=True, attempts=0, staged=False,
                  ready_since=time.time())
        ulog(f"Installer {release['name']} scaricato e verificato ({done} byte, sha256 {digest.hexdigest()}"
             f"{', uguale a version.json' if expected_sha else ''}).")

    # -------------------------------------------------------------- preparazione accanto alla versione in uso
    def stage(self, ready):
        """Windows: l'installer copia la nuova versione in «<programma>.nuovo» con la priorità minima, mentre Germano
        resta aperto. Al riavvio la sostituzione richiede pochi secondi e nessuna finestra."""
        if platform_key() != "windows" or not ready:
            return False
        if staged_ok(ready):
            self._set(state="ready", staged=True)
            return True
        if not os.path.isfile(os.path.join(common.BASE_DIR, "germano_install.json")):
            ulog("Copia portatile (non installata): la preparazione in background non si usa.")
            return False
        try:
            inst = _verify_ready_package(ready)
        except UpdateError as e:
            self._set(state="error", staged=False, error=str(e))
            ulog(f"Preparazione bloccata: {e}")
            return False
        self._set(state="staging", progress=None, error=None)
        common.remove_quietly(STAGE_FILE)
        args = [inst, "--update", "--silent", "--stage", "--result", STAGE_FILE]
        ulog(f"Preparazione in background della versione {ready['version']}...")
        t0 = time.time()
        try:
            proc = subprocess.Popen(args, cwd=UPDATE_DIR, close_fds=True,
                                    creationflags=IDLE_PRIORITY_CLASS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW)
        except OSError as e:
            self._set(state="ready", staged=False, error=f"Preparazione non avviata: {e}")
            ulog(f"Preparazione non avviata: {e}")
            return False
        with self.lock:
            self._stage_proc = proc
        while proc.poll() is None:
            if self.stop_event.wait(1.0):
                return False
            if time.time() - t0 > STAGE_TIMEOUT:
                _kill_tree(proc)
                break
        with self.lock:
            if self._stage_proc is not proc:      # fermata per lasciare il posto all'installazione completa
                return False
            self._stage_proc = None
        res = common.read_json(STAGE_FILE, None) or {}
        if res.get("status") == "staged" and res.get("staging"):
            ready = dict(read_ready() or ready)
            ready.update(staged=True, staged_dir=res["staging"], staged_at=time.time())
            common.atomic_write_json(READY_FILE, ready)
            if staged_ok(ready):
                self._set(state="ready", staged=True, error=None)
                ulog(f"Versione {ready['version']} preparata in {round(time.time() - t0)} s: si applica al riavvio.")
                return True
        err = res.get("error") or f"codice {proc.returncode}"
        self._set(state="ready", staged=False, error=None, stage_error=str(err))
        ulog(f"Preparazione in background non riuscita ({err}): si installerà con la procedura completa.")
        return False

    # -------------------------------------------------------------- installazione
    def launch_install(self, user_initiated=False):
        """Avvia l'installazione e restituisce subito. Windows: con la versione preparata la sostituzione è
        silenziosa (pochi secondi, poi Germano si riapre); senza, solo se lo chiede l'utente, l'installer completo
        con la sua finestra di avanzamento. macOS e Linux: si apre il pacchetto con il programma del sistema."""
        ready = read_ready()
        if not ready:
            raise UpdateError("Nessun aggiornamento pronto da installare.")
        inst = _verify_ready_package(ready)
        if platform_key() != "windows":
            open_package(inst)
            ulog(f"Pacchetto {os.path.basename(inst)} aperto con il programma di installazione.")
            return "opened"
        staged = staged_ok(ready)
        if not staged and not user_initiated:
            raise UpdateError("La nuova versione non è ancora stata preparata.")
        with self.lock:
            proc, self._stage_proc = self._stage_proc, None
        if proc is not None:                      # preparazione ancora in corso: la si ferma, si installa per intero
            _kill_tree(proc)
            time.sleep(1.0)                       # il blocco «installazione in corso» si libera con il processo
        ready["attempts"] = int(ready.get("attempts") or 0) + 1
        ready["launched"] = time.time()
        common.atomic_write_json(READY_FILE, ready)
        common.remove_quietly(RESULT_FILE)
        args = [inst, "--update", "--result", RESULT_FILE]
        if staged:
            args += ["--silent", "--apply-staged"]
        subprocess.Popen(args, cwd=UPDATE_DIR, creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP,
                         close_fds=True)
        self._set(state="installing", progress=None, attempts=ready["attempts"])
        ulog(f"Installazione della versione {ready['version']} avviata ({'silenziosa, versione preparata' if staged else 'completa'}, "
             f"tentativo {ready['attempts']}).")
        return "staged" if staged else "full"


def should_auto_install():
    """All'avvio di Germano: si applica da sola solo la versione già preparata in background (Windows), al primo
    tentativo. Altrimenti Germano si apre normalmente e la preparazione riprende in background."""
    ready = read_ready()
    # 2.00 (INT-03): si applica da sola solo una versione arrivata da un indice firmato, oppure scaricata su richiesta
    # esplicita dell'utente dalla Dashboard
    return (platform_key() == "windows" and staged_ok(ready) and int(ready.get("attempts") or 0) == 0
            and bool(ready.get("signed") or ready.get("manual")))


ROLLBACK_FILE = "aggiornamento_da_confermare.json"     # scritto dall'installer (germano_install.py)
STARTED_FILE = "avvio_riuscito.json"


def confirm_started():
    """Chiamata dal server quando e' davvero in ascolto (2.00, INT-12): dichiara all'installer che questa versione si
    e' avviata e, se un aggiornamento aveva conservato la versione precedente («<programma>.vecchio»), la elimina.
    Restituisce True se c'era un aggiornamento da confermare."""
    info = common.read_json(os.path.join(common.BASE_DIR, "germano_install.json"), None) or {}
    tech = info.get("tech_dir") or os.path.dirname(UPDATE_DIR)
    if os.path.normcase(os.path.abspath(tech)) == os.path.normcase(os.path.abspath(common.BASE_DIR)):
        # Nessuna cartella tecnica (ne' GERMANO_TECH_DIR ne' germano_install.json): server avviato dai sorgenti o da
        # una copia senza installazione. Nessun installer attende la conferma e accanto al programma non si scrive
        # nulla: il file resterebbe nei sorgenti e da li' finirebbe nei pacchetti.
        return False
    try:
        os.makedirs(tech, exist_ok=True)
        common.atomic_write_json(os.path.join(tech, STARTED_FILE),
                                 {"version": common.get_version(), "time": time.time(), "pid": os.getpid()})
    except Exception:
        return False
    marker = os.path.join(tech, ROLLBACK_FILE)
    pending = common.read_json(marker, None)
    if not isinstance(pending, dict):
        return False
    old = str(pending.get("old_dir") or "")
    app = os.path.normcase(os.path.abspath(common.BASE_DIR))
    if old and os.path.normcase(os.path.abspath(old)) == app + ".vecchio" and os.path.isdir(old):
        def remove(path=old):
            time.sleep(20)                        # prima il programma finisce di avviarsi
            shutil.rmtree(path, ignore_errors=True)
            ulog(f"Aggiornamento confermato: eliminata la versione precedente ({os.path.basename(path)}).")
        threading.Thread(target=remove, daemon=True, name="aggiornamento-confermato").start()
    common.remove_quietly(marker)
    ulog(f"Versione {common.get_version()} avviata correttamente dopo l'aggiornamento da {pending.get('from')}.")
    return True


def cleanup_after_install():
    """All'avvio: elimina gli installer già usati o superati e i resti del meccanismo precedente alla 0.60."""
    for d in LEGACY_DIRS:
        shutil.rmtree(d, ignore_errors=True)
    for f in ("ready.json", "install_result.json", "update.log"):    # vecchia posizione accanto al programma
        legacy = os.path.join(common.BASE_DIR, "update", f)
        if os.path.normcase(legacy) != os.path.normcase(os.path.join(UPDATE_DIR, f)):
            common.remove_quietly(legacy)
    current = common.get_version()
    ready, result = read_ready(), last_result()
    if (ready and result and result.get("status") == "ok" and int(ready.get("attempts") or 0) >= 1
            and result.get("target") and result["target"] != ready.get("version")):
        # L'installer annunciato come nuova versione ne conteneva un'altra: si scarta (e non si riscarica da solo).
        common.atomic_write_json(REJECTED_FILE, {"version": ready["version"], "found": result["target"],
                                                 "time": time.time()})
        common.remove_quietly(ready["installer"])
        common.remove_quietly(READY_FILE)
        ulog(f"Scartato l'installer della versione {ready['version']}: conteneva la versione {result['target']}.")
    if not read_ready():
        common.remove_quietly(READY_FILE)
        common.remove_quietly(STAGE_FILE)
    if not read_rejected():
        common.remove_quietly(REJECTED_FILE)
    failed = common.read_json(FAILED_FILE, None)
    if not isinstance(failed, dict) or not is_newer((failed.get("signature") or {}).get("version"), current):
        common.remove_quietly(FAILED_FILE)     # riguarda una versione ormai raggiunta o superata
    if not os.path.isdir(UPDATE_DIR):
        return
    for name in os.listdir(UPDATE_DIR):
        m = INSTALLER_RE.match(name[:-5] if name.endswith(".part") else name)
        if m and (name.endswith(".part") or not is_newer(m.group(1), current)):
            common.remove_quietly(os.path.join(UPDATE_DIR, name))


def acknowledge_install():
    common.remove_quietly(RESULT_FILE)
