"""Percorsi, configurazione, I/O atomico e utilita' condivise tra server e demone.

Questo modulo non ha effetti collaterali all'import (nessun chdir, nessun atexit):
puo' essere importato sia dal server web sia dal demone IA.
"""
import json
import os
import re
import sys
import tempfile
import threading
import time
import unicodedata

from . import custom_labels as _custom_labels

BASE_DIR =os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Cartella dei DATI (configurazione, stato, Vault, cartelle di lavoro, registro). Di norma coincide con la
# cartella del programma; GERMANO_DATA_DIR permette di avviare una seconda istanza con dati separati usando
# la stessa installazione (programma, runtime e modelli condivisi), ad esempio per provare Server e Client
# sullo stesso computer senza copiare l'applicazione.
DATA_DIR = os.path.abspath(os.environ.get("GERMANO_DATA_DIR") or BASE_DIR)

INPUT_DIR = os.path.join(DATA_DIR, "input")
OUTPUT_DIR = os.path.join(DATA_DIR, "output")
PROCESSED_DIR = os.path.join(DATA_DIR, "processed")
FAILED_DIR = os.path.join(DATA_DIR, "failed")
EXTRACTED_DIR = os.path.join(DATA_DIR, "extracted")
WORK_FOLDERS = {
    "input": INPUT_DIR,
    "output": OUTPUT_DIR,
    "processed": PROCESSED_DIR,
    "failed": FAILED_DIR,
    "extracted": EXTRACTED_DIR,
}

STATE_DIR = os.path.join(DATA_DIR, "state")
# Cache dei modelli e delle librerie: accanto al programma nella copia portatile; nei programmi installati (cartella
# del programma da non modificare o non scrivibile, es. /opt o /Applications) il launcher indica una cartella
# dell'utente con GERMANO_CACHE_DIR.
CACHE_DIR = os.path.abspath(os.environ.get("GERMANO_CACHE_DIR") or os.path.join(BASE_DIR, "cache"))
UPLOAD_DIR = os.path.join(STATE_DIR, "uploads")
WORK_TMP_DIR = os.path.join(STATE_DIR, "tmp")
_OS_FOLDER = "windows" if os.name == "nt" else ("macos" if sys.platform == "darwin" else "linux")


def _program_or_release(env, installed, *release):
    """Cartella del programma installato (o indicata da una variabile d'ambiente); eseguendo dai sorgenti della
    release (sorgenti/<sistema>/germano) la cartella corrispondente della release stessa, senza copie."""
    if os.environ.get(env):
        return os.path.abspath(os.environ[env])
    inst = os.path.join(BASE_DIR, *installed)
    if os.path.isdir(inst):
        return os.path.abspath(inst)
    rel = os.path.abspath(os.path.join(BASE_DIR, "..", "..", "..", *release))
    return rel if os.path.isdir(rel) else os.path.abspath(inst)


# Modelli IA accanto al programma (models/); dai sorgenti la cartella modelli/ della release
MODELS_DIR = _program_or_release("GERMANO_MODELS_DIR", ("models",), "modelli")
# Server di llama.cpp per il Sistema 2 (runtime/llama); dai sorgenti dipendenze/<sistema>/llama-server
LLAMA_DIR = _program_or_release("GERMANO_LLAMA_DIR", ("runtime", "llama"), "dipendenze", _OS_FOLDER, "llama-server")
# Console di 7-Zip per gli archivi 7Z e RAR (runtime/7zip); dai sorgenti dipendenze/<sistema>/7zip
SEVENZIP_DIR = _program_or_release("GERMANO_7ZIP_DIR", ("runtime", "7zip"), "dipendenze", _OS_FOLDER, "7zip")

CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
VERSION_FILE = os.path.join(BASE_DIR, "VERSION")
LOG_FILE = os.path.join(DATA_DIR, "daemon.log")
VAULT_FILE = os.path.join(EXTRACTED_DIR, "deanonymize_vault.json")

DAEMON_STATE_FILE = os.path.join(STATE_DIR, "daemon.json")
READY_FLAG = os.path.join(STATE_DIR, "ready.flag")
STOP_FLAG = os.path.join(STATE_DIR, "stop.flag")
STATUS_FILE = os.path.join(STATE_DIR, "status.json")
LAST_ERROR_FILE = os.path.join(STATE_DIR, "last_error.json")
FAILED_REASONS_FILE = os.path.join(STATE_DIR, "failed_reasons.json")
OUTPUTS_FILE = os.path.join(STATE_DIR, "outputs.json")  # documento pronto -> esito (per la Dashboard)

# Prefisso breve: i file temporanei di output non devono allungare troppo i percorsi (limite 260 caratteri)
TMP_PREFIX = "~gtmp_"

# ----------------------------------------------------------------------------------------
# Registro unico delle impostazioni (2.00)
# ----------------------------------------------------------------------------------------
# Fino alla 1.10 l'elenco delle «impostazioni che contano» esisteva in sei posti aggiornati a mano (valori predefiniti,
# tipi, opzioni dei client, impostazioni del motore condiviso, impronta della cache di Proxy e Harness, profilo PA):
# la 1.10 ne ha dimenticato uno e la cache ha ignorato le categorie personalizzate (rilievo SIS-01).
# Ora ogni impostazione e' UNA riga di SETTINGS e tutto il resto ne deriva:
#   kind            tipo: bool | enum | float | int | url | host | str | token | labels
#   default         valore predefinito (DEFAULT_SETTINGS)
#   choices/lo/hi/max_len   limiti per la validazione (_validate_value)
#   affects_output  cambia il risultato del motore: entra nell'impronta delle cache (settings_signature).
#                   PREDEFINITO True: un'impostazione nuova entra nell'impronta finche' non la si dichiara ininfluente
#                   (impronta «per esclusione»: dimenticarsene costa solo qualche risultato ricalcolato, mai un dato
#                   uscito con le impostazioni vecchie)
#   client          opzione che un client della rete puo' scegliere per le proprie richieste (CLIENT_OPTION_KEYS)
#   engine_text     impostazione del testo inviata al motore condiviso di un Germano Server (ENGINE_TEXT_KEYS)
#   server_limit    nel motore condiviso il server applica il valore PIU' PRUDENTE fra il proprio e quello del client
#   pa              valore imposto dal profilo PA (PA_ENFORCED); None = PA non lo impone
#   restart         serve il riavvio (del motore o del programma) perche' abbia effetto
#   unlocked        modificabile anche con lock_settings (preferenze dell'interfaccia)
#   group, label    per le interfacce (settings_schema)
class Setting:
    __slots__ = ("key", "kind", "default", "choices", "lo", "hi", "max_len", "affects_output", "client",
                 "engine_text", "server_limit", "pa", "restart", "unlocked", "group", "label")

    def __init__(self, key, kind, default, choices=None, lo=None, hi=None, max_len=None, affects_output=True,
                 client=False, engine_text=False, server_limit=None, pa=None, restart=False, unlocked=False,
                 group="generale", label=""):
        self.key, self.kind, self.default = key, kind, default
        self.choices, self.lo, self.hi, self.max_len = choices, lo, hi, max_len
        self.affects_output, self.client, self.engine_text = affects_output, client, engine_text
        self.server_limit, self.pa, self.restart, self.unlocked = server_limit, pa, restart, unlocked
        self.group, self.label = group, label

    def describe(self):
        d = {"key": self.key, "type": self.kind, "default": self.default, "affects_output": self.affects_output,
             "client_override": self.client, "enforced_by_pa": self.pa is not None, "requires_restart": self.restart,
             "group": self.group, "label": self.label}
        if self.pa is not None:
            d["pa_value"] = self.pa
        if self.choices:
            d["choices"] = list(self.choices)
        if self.lo is not None:
            d["min"], d["max"] = self.lo, self.hi
        if self.max_len:
            d["max_length"] = self.max_len
        return d


OPERATING_MODES = ("standalone", "server", "client", "server+client")
# Lingue del parlato selezionabili (codici di Whisper); «auto» = riconoscimento automatico
SPEECH_LANGUAGES = ("auto", "it", "en", "fr", "de", "es", "pt", "nl", "ro", "pl", "sq", "uk", "ru", "ar", "zh")
# OCR (2.00): ensemble di due motori ONNX. «easyocr» resta accettato in config.json per compatibilita' con la 1.10 e
# vale come «secondario» (il secondo motore dell'ensemble, che nella 2.00 non e' piu' EasyOCR).
OCR_MODES = ("ensemble", "rapidocr", "secondario")
_ENUM_ALIASES = {"ocr_mode": {"easyocr": "secondario"}}
SPEECH_ENGINES = ("ensemble", "parakeet", "whisper")
LOCAL_SESSION_MODES = ("off", "on")

_FEATURES = (
    # (chiave, etichetta, client, engine_text)
    ("enable_model_velvet", "Privacy Filter 1.5B", True, True),
    ("enable_model_italian_ner", "Italian NER XXL", True, True),
    ("enable_model_gliner2", "GLiNER2-PII", False, True),
    ("enable_ocr", "OCR delle immagini e delle scansioni", False, False),
    ("enable_faces", "Volti", False, False),
    ("enable_signatures", "Firme", False, False),
    ("enable_plate_vision", "Targhe nelle immagini", False, False),
    ("enable_regex", "Regole validate (codice fiscale, IBAN, carte...)", True, False),
    ("censor_person", "Persone", True, False), ("censor_profession", "Professioni", True, False),
    ("censor_address", "Indirizzi", True, False), ("censor_cadastre", "Dati catastali", True, False),
    ("censor_email", "Email", True, False), ("censor_phone", "Telefoni", True, False),
    ("censor_account", "Conti e carte", True, False), ("censor_financial", "Dati finanziari", True, False),
    ("censor_url", "URL e indirizzi IP", True, False), ("censor_date", "Date", True, False),
    ("censor_secret", "Password e chiavi", True, False), ("censor_cf_iva", "Codice fiscale e partita IVA", True, False),
    ("censor_org", "Aziende ed enti", True, False), ("censor_plates_docs", "Targhe e documenti", True, False),
    ("censor_medical", "Dati sanitari", True, False), ("censor_medicine", "Farmaci", True, False),
    ("censor_legal", "Dati giudiziari", True, False), ("censor_civil_status", "Stato civile", True, False),
    ("censor_custom", "Categorie personalizzate", True, False),
)
FEATURE_KEYS = [f[0] for f in _FEATURES]

SETTINGS = (
    Setting("target_api_url", "url", "https://api.openai.com/v1/chat/completions", affects_output=False, group="proxy"),
    Setting("target_anthropic_url", "url", "https://api.anthropic.com/v1", affects_output=False, group="proxy"),
    Setting("ui_mode", "enum", "simple", choices=("simple", "advanced"), affects_output=False, unlocked=True, group="interfaccia"),
    Setting("compliance_mode", "enum", "PA", choices=("PA", "PD"), group="profilo", label="Profilo di conformita'"),
    Setting("lock_settings", "bool", False, affects_output=False, group="profilo"),
    Setting("enable_deanonymize", "bool", True, group="motore", label="Etichette numerate ripristinabili"),
    Setting("ai_threshold", "float", 0.0, lo=0.0, hi=0.95, client=True, engine_text=True, pa=0.0, group="motore",
            label="Soglia dei modelli"),
    Setting("hardware_mode", "enum", "gpu_fallback", choices=("gpu_fallback", "cpu", "gpu"), affects_output=False,
            restart=True, group="prestazioni"),
    # «precision» riguardava il ripiego PyTorch del Privacy Filter (FP32/BF16), tolto nella 2.00: la chiave resta
    # accettata perche' i config.json esistenti la contengono, ma non ha piu' alcun effetto.
    Setting("precision", "enum", "auto", choices=("auto", "fp32", "bf16"), affects_output=False, group="prestazioni"),
    Setting("file_timeout_minutes", "int", 60, lo=5, hi=1440, affects_output=False, group="motore"),
    Setting("anonymize_filenames", "bool", False, group="motore"),
    # Registro delle sessioni (extracted/proxy_sessions: etichetta -> valore originale di ogni richiesta). 2.00
    # (SIS-07): spento di serie, con scadenza in giorni; cancellato insieme al Vault.
    Setting("save_proxy_logs", "bool", False, affects_output=False, group="registri", label="Registro delle sessioni"),
    Setting("proxy_log_days", "int", 30, lo=1, hi=3650, affects_output=False, group="registri",
            label="Giorni di conservazione del registro delle sessioni"),
    Setting("check_updates", "bool", True, affects_output=False, group="aggiornamenti"),
    # 2.00 (INT-03): l'installazione automatica e' spenta di serie; un aggiornamento viene comunque accettato solo se
    # l'indice version.json porta una firma Ed25519 valida per la chiave pubblica inclusa nel programma.
    Setting("auto_update", "bool", False, affects_output=False, group="aggiornamenti"),
    Setting("port", "int", 8181, lo=1024, hi=65535, affects_output=False, restart=True, group="rete"),
    # --- Server LAN (v0.52) ---
    Setting("bind_host", "host", "127.0.0.1", affects_output=False, restart=True, group="rete"),
    Setting("discovery_enabled", "bool", True, affects_output=False, group="rete"),
    Setting("discovery_port", "int", 8182, lo=1024, hi=65535, affects_output=False, restart=True, group="rete"),
    Setting("server_name", "str", "", max_len=48, affects_output=False, group="rete"),
    Setting("share_ai_tools", "bool", False, affects_output=False, group="rete"),
    # --- Remote Control e gestione utenti (v0.60) ---
    # False (predefinito): dalla rete locale si accede senza credenziali. True: servono utente e password (elenco
    # «users» in config.json, password solo come impronta PBKDF2-SHA256; si gestiscono dalla Dashboard del server).
    Setting("auth_enabled", "bool", False, affects_output=False, group="rete"),
    # --- Fiducia (2.00) ---
    # Segreto di sessione locale (SIS-03): «on» = anche chi arriva da 127.0.0.1 deve presentare il segreto dell'avvio
    # (cookie consegnato dal launcher alla finestra, intestazione per lo stdio MCP) oppure le credenziali valide dalla
    # rete; consigliato sui computer con piu' utenti (Windows Server, Desktop remoto). «off»: come nelle versioni
    # precedenti (tutti gli strumenti locali funzionano senza configurazione).
    Setting("local_session", "enum", "off", choices=LOCAL_SESSION_MODES, affects_output=False, restart=True, group="fiducia"),
    # Tetto alle connessioni contemporanee servite dai due listener (SIS-09); 0 = automatico (96).
    Setting("max_connections", "int", 0, lo=0, hi=4096, affects_output=False, restart=True, group="rete"),
    # --- Modalita' operativa (v0.52) ---
    Setting("operating_mode", "enum", "standalone", choices=OPERATING_MODES, restart=True, group="rete"),
    Setting("first_run_done", "bool", False, affects_output=False, unlocked=True, group="interfaccia"),
    Setting("remote_server", "url", "", group="rete"),
    Setting("remote_token", "token", "", max_len=128, affects_output=False, group="rete"),
    Setting("remote_user", "str", "", max_len=64, affects_output=False, group="rete"),
    # Server confermato dall'utente (2.00, SIS-02): identificativo dell'installazione e indirizzo fissati alla prima
    # scelta. Un server diverso (altro identificativo allo stesso indirizzo, o un altro indirizzo trovato dalla
    # ricerca automatica) non viene usato e non riceve il token finche' l'utente non lo conferma.
    Setting("remote_pin_id", "token", "", max_len=64, affects_output=False, group="rete"),
    Setting("remote_pin_addr", "str", "", max_len=200, affects_output=False, group="rete"),
    Setting("client_fallback_local", "bool", True, group="rete"),
    Setting("instance_id", "token", "", max_len=64, affects_output=False, group="rete"),
    Setting("instance_host", "str", "", max_len=128, affects_output=False, group="rete"),
    Setting("enable_tooltips", "bool", True, affects_output=False, unlocked=True, group="interfaccia"),
    # 2.00 (turno 42): assistente interattivo «Occhialoni» (aiuto contestuale e tour guidati); attivo di default
    Setting("enable_assistant", "bool", True, affects_output=False, unlocked=True, group="interfaccia",
            label="Assistente interattivo (Occhialoni)"),
    # --- Prestazioni (v0.60): 0 = automatico (processori disponibili, uno lasciato libero da 3 in su, massimo 16) ---
    Setting("cpu_threads", "int", 0, lo=0, hi=256, affects_output=False, restart=True, group="prestazioni"),
    # --- Sistema 2: i casi dubbi del Sistema 1 si decidono nel contesto con un modello linguistico locale (llama.cpp,
    # solo 127.0.0.1). Spento: tutti i dubbi restano oscurati. Il profilo PA non lo impone in nessuno dei due versi:
    # acceso lavora con la soglia PA (piu' severa), spento e' la scelta piu' prudente.
    Setting("enable_system2", "bool", True, group="motore", label="Sistema 2"),
    # --- Audio: trascrizione offline (Ensemble Parakeet TDT v3 + Whisper, solo Parakeet o solo Whisper). ---
    Setting("speech_language", "enum", "auto", choices=SPEECH_LANGUAGES, group="audio"),
    Setting("speech_engine", "enum", "ensemble", choices=SPEECH_ENGINES, pa="ensemble", group="audio"),
    Setting("speech_max_minutes", "int", 240, lo=1, hi=1440, server_limit="min", group="audio"),
    # --- OCR e categorie personalizzate zero-shot ---
    Setting("ocr_mode", "enum", "ensemble", choices=OCR_MODES, pa="ensemble", group="ocr"),
    # 2.00 (MOT-03, MOT-04, SIS-05): un ensemble (OCR o audio) ridotto a un solo motore e' un ERRORE del documento
    # invece di un avviso. Imposto dal profilo PA; in PD e' una scelta.
    Setting("ensemble_strict", "bool", False, pa=True, group="motore", label="Ensemble completi obbligatori"),
    Setting("custom_pii_labels", "labels", "", max_len=_custom_labels.MAX_FIELD_CHARS, engine_text=True,
            server_limit="labels", group="motore", label="Categorie personalizzate"),
    # --- Integrazioni MCP e UTCP (0.95): flussi di lavoro in ingresso e in uscita (germano/integrations.py) ---
    Setting("integration_token", "token", "", max_len=128, affects_output=False, group="integrazioni"),
    Setting("integrations_autostart_engine", "bool", True, affects_output=False, group="integrazioni"),
    # 2.00 (INT-02): ripristino dall'intero Vault per MCP e API v1 di questo computer. Spento di serie: serve
    # l'ambito della propria anonimizzazione (restore_scope) o una mappa esplicita, come dalla rete.
    Setting("mcp_restore_unscoped", "bool", False, affects_output=False, group="integrazioni"),
) + tuple(Setting(k, "bool", True, client=c, engine_text=e, pa=True, group="filtri", label=lab)
          for k, lab, c, e in _FEATURES)

SETTINGS_BY_KEY = {s.key: s for s in SETTINGS}
DEFAULT_SETTINGS = {s.key: s.default for s in SETTINGS}
# Chiavi delle versioni precedenti senza piu' alcun uso: tolte da config.json al primo salvataggio.
# «lan_token» non e' usato dalla 0.60 (sostituito dalla gestione utenti).
OBSOLETE_KEYS = frozenset({"lan_token"})

_BOOL_KEYS = {s.key for s in SETTINGS if s.kind == "bool"}
_ENUM_KEYS = {s.key: s.choices for s in SETTINGS if s.kind == "enum"}
_FLOAT_KEYS = {s.key: (s.lo, s.hi) for s in SETTINGS if s.kind == "float"}
_INT_KEYS = {s.key: (s.lo, s.hi) for s in SETTINGS if s.kind == "int"}
_URL_KEYS = tuple(s.key for s in SETTINGS if s.kind == "url")
_HOST_KEYS = {s.key for s in SETTINGS if s.kind == "host"}
_STR_KEYS = {s.key: s.max_len for s in SETTINGS if s.kind in ("str", "token", "labels")}
_TOKEN_KEYS = {s.key for s in SETTINGS if s.kind == "token"}   # solo caratteri sicuri in URL e intestazioni
# Chiavi modificabili anche quando l'amministratore ha bloccato le impostazioni (preferenze dell'interfaccia).
# La modalita' operativa NO: decide se il computer si espone alla rete.
_UNLOCKED_KEYS = {s.key for s in SETTINGS if s.unlocked}
PA_ENFORCED = {s.key: s.pa for s in SETTINGS if s.pa is not None}
SIGNATURE_KEYS = tuple(sorted(s.key for s in SETTINGS if s.affects_output))
ENGINE_TEXT_KEYS = tuple(s.key for s in SETTINGS if s.engine_text)


def settings_schema():
    """Descrizione di tutte le impostazioni per le interfacce (GET /api/settings/schema)."""
    return [s.describe() for s in SETTINGS]


def settings_signature(cfg, options=None):
    """Impronta delle impostazioni che cambiano il risultato del motore, per le cache dei testi e degli allegati gia'
    protetti (Proxy, Harness). Costruita PER ESCLUSIONE: tutte le impostazioni del registro tranne quelle dichiarate
    ininfluenti (affects_output=False), piu' la versione del programma."""
    import hashlib
    base = {k: cfg.get(k, DEFAULT_SETTINGS[k]) for k in SIGNATURE_KEYS}
    blob = json.dumps([get_version(), base, options or None], sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8", "replace")).hexdigest()[:24]


def apply_profile(cfg):
    """Profilo PA: impone TUTTI i valori dichiarati nel registro (modelli e categorie accesi, soglia 0, ensemble OCR
    e audio completi e obbligatori). E' l'unico punto in cui si decide che cosa garantisce PA (SIS-05)."""
    if cfg.get("compliance_mode") == "PA":
        cfg.update(PA_ENFORCED)
    return cfg


def pa_violations(cfg):
    """Impostazioni che, cosi' come sono, non rispettano il profilo PA (per passare da solo a PD al salvataggio)."""
    return [k for k, v in PA_ENFORCED.items() if cfg.get(k, DEFAULT_SETTINGS[k]) != v]


def mode_flags(mode):
    """(server, client) per una modalita' operativa: 'server+client' attiva entrambe le parti."""
    m = str(mode or "standalone").lower()
    return ("server" in m, "client" in m)


def effective_operating_mode(cfg=None):
    """Modalita' in vigore per QUESTO avvio. GERMANO_MODE (variabile d'ambiente) prevale sulla
    configurazione salvata; per compatibilita' GERMANO_HOST non di loopback attiva la parte Server."""
    forced = (os.environ.get("GERMANO_MODE") or "").strip().lower()
    if forced in OPERATING_MODES:
        return forced
    mode = (cfg or {}).get("operating_mode") or "standalone"
    if mode not in OPERATING_MODES:
        mode = "standalone"
    host = (os.environ.get("GERMANO_HOST") or "").strip()
    if host and host not in ("127.0.0.1", "localhost", "::1"):
        return "server+client" if mode_flags(mode)[1] else "server"
    return mode


def mode_forced_by():
    """Origine di un'eventuale modalita' imposta all'avvio (None se vale quella salvata)."""
    if (os.environ.get("GERMANO_MODE") or "").strip().lower() in OPERATING_MODES:
        return "GERMANO_MODE"
    host = (os.environ.get("GERMANO_HOST") or "").strip()
    if host and host not in ("127.0.0.1", "localhost", "::1"):
        return "GERMANO_HOST"
    return None


def discovery_port(cfg=None):
    """Porta UDP del rilevamento, uguale per chi risponde e per chi cerca: GERMANO_DISCOVERY_PORT prevale su
    config.json (come GERMANO_PORT per la porta HTTP)."""
    try:
        port = int(os.environ.get("GERMANO_DISCOVERY_PORT") or (cfg or {}).get("discovery_port") or 8182)
    except (TypeError, ValueError):
        return 8182
    return port if 1024 <= port <= 65535 else 8182


DEFAULT_SERVER_PORT = 8181
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")   # token di Germano Server: caratteri sicuri in URL e intestazioni


def parse_server_url(text, default_port=DEFAULT_SERVER_PORT):
    """Indirizzo di un Germano Server come lo scrive una persona: '192.168.1.10', '192.168.1.10:8181',
    'http://pc-server:8181/' oppure il Base URL copiato dalla Dashboard del server ('.../g/<token>/v1').
    Restituisce (base 'http://host:porta', token_trovato_nel_percorso | None); ValueError se non e' un indirizzo.
    Stesse regole di Germano Client (parse_server in client.py)."""
    import urllib.parse
    raw = (text or "").strip()
    if not raw or any(c.isspace() for c in raw):
        raise ValueError(raw)
    if "://" not in raw:
        raw = "http://" + raw
    u = urllib.parse.urlsplit(raw)
    try:
        port = u.port
    except ValueError:
        raise ValueError(raw) from None
    scheme = (u.scheme or "").lower()
    if scheme not in ("http", "https") or not u.hostname:
        raise ValueError(raw)
    host = f"[{u.hostname}]" if ":" in u.hostname else u.hostname
    base = f"{scheme}://{host}:{port or (443 if scheme == 'https' else default_port)}"
    m = re.match(r"^/g/([^/]+)", u.path or "")
    token = m.group(1) if m and TOKEN_RE.match(m.group(1)) else None
    return base, token


_config_lock = threading.RLock()


def ts():
    return time.strftime("%H:%M:%S")


def log(msg):
    """Stampa una riga di log con orario (stdout del demone viene rediretto su daemon.log)."""
    try:
        print(f"[{ts()}] {msg}", flush=True)
    except Exception:
        pass


def get_version():
    try:
        with open(VERSION_FILE, "r", encoding="utf-8") as f:
            v = f.read().strip()
            if v:
                return v
    except Exception:
        pass
    return "2.00"


def ensure_dirs():
    for d in list(WORK_FOLDERS.values()) + [STATE_DIR, CACHE_DIR, UPLOAD_DIR, WORK_TMP_DIR]:
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            pass


def setup_offline_env():
    """Variabili d'ambiente per un'esecuzione 100% offline e portatile (nessuna cache nel profilo utente)."""
    env = {
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_DATASETS_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1",
        "HF_HUB_DISABLE_PROGRESS_BARS": "1",
        "HF_HUB_DISABLE_UPDATE_CHECK": "1",
        "DO_NOT_TRACK": "1",
        "TRANSFORMERS_VERBOSITY": "error",
        "TRANSFORMERS_NO_ADVISORY_WARNINGS": "1",
        "OPENCV_LOG_LEVEL": "ERROR",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUTF8": "1",
        "EASYOCR_MODULE_PATH": os.path.join(MODELS_DIR, "easyocr"),
        "HF_HOME": os.path.join(CACHE_DIR, "huggingface"),
        "TORCH_HOME": os.path.join(CACHE_DIR, "torch"),
        "XDG_CACHE_HOME": CACHE_DIR,
        "MPLCONFIGDIR": os.path.join(CACHE_DIR, "matplotlib"),
    }
    for k, v in env.items():
        os.environ[k] = v
    if hasattr(os, "add_dll_directory"):
        runtime_dir = os.path.dirname(sys.executable)
        if os.path.isdir(runtime_dir):
            try:
                os.add_dll_directory(runtime_dir)
            except Exception:
                pass


def force_utf8_stdio():
    """Il runtime embedded (._pth) ignora PYTHONIOENCODING: forziamo UTF-8 su stdout/stderr
    per evitare UnicodeEncodeError con nomi di file non ANSI quando l'output e' rediretto su file."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


# ----------------------------------------------------------------------------------------
# Processore: thread dei modelli e macchina virtuale
# ----------------------------------------------------------------------------------------
MAX_AUTO_THREADS = 16   # oltre, su CPU l'inferenza non accelera (limite della memoria) e i server NUMA rallentano
_THREADS_CONFIGURED = []   # scelta fatta da configure_cpu_threads in questo processo (prima di importare torch)


def cpus_available():
    """Processori che il sistema concede a questo processo (vCPU di una VM, affinita' impostata
    dall'amministratore, quote dei container), non quelli fisici dell'host."""
    try:
        import psutil
        n = len(psutil.Process().cpu_affinity() or [])
        if n:
            return n
    except Exception:
        pass
    try:
        return max(1, len(os.sched_getaffinity(0)))
    except (AttributeError, OSError):
        return max(1, os.cpu_count() or 1)


def cpu_threads(settings=None):
    """(thread per i modelli, origine). Ordine: GERMANO_CPU_THREADS, «cpu_threads» in config.json, OMP_NUM_THREADS
    gia' impostata dall'amministratore, automatico: tutti i processori disponibili fino a 2, poi uno lasciato libero
    per il server web, il sistema e gli altri servizi della macchina (misurato su 4 core: -2% di velocita'), al
    massimo 16. Dopo configure_cpu_threads vale la scelta fatta allora (le librerie di calcolo l'hanno gia' letta)."""
    if _THREADS_CONFIGURED:
        return _THREADS_CONFIGURED[0]
    avail = cpus_available()
    for source, raw in (("GERMANO_CPU_THREADS", os.environ.get("GERMANO_CPU_THREADS")),
                        ("config.json", (settings or {}).get("cpu_threads")),
                        ("OMP_NUM_THREADS", os.environ.get("OMP_NUM_THREADS"))):
        try:
            n = int(str(raw).strip())
        except (TypeError, ValueError):
            continue
        if n > 0:
            return min(n, 256), source
    return (avail if avail <= 2 else min(MAX_AUTO_THREADS, avail - 1)), "automatico"


def configure_cpu_threads(settings=None):
    """Da chiamare PRIMA di importare torch/numpy (demone): le librerie di calcolo (OpenMP, MKL, OpenBLAS) creano i
    loro thread all'avvio con questi valori. Le variabili gia' impostate dall'amministratore restano."""
    del _THREADS_CONFIGURED[:]
    n, source = cpu_threads(settings)
    os.environ["OMP_NUM_THREADS"] = str(n)          # sempre quello scelto (PyTorch usa OpenMP)
    for var in ("MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ.setdefault(var, str(n))
    _THREADS_CONFIGURED.append((n, source))
    return n, source


_VM_CACHE = []


def virtual_machine():
    """Nome dell'ambiente virtuale (VMware, Hyper-V, KVM/Proxmox, VirtualBox, cloud...) o '' su una macchina fisica.
    Solo informativo (registro e Dashboard): Germano funziona allo stesso modo, sempre su CPU."""
    if _VM_CACHE:
        return _VM_CACHE[0]
    text = ""
    try:
        if os.name == "nt":
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\BIOS") as k:
                parts = []
                for name in ("SystemManufacturer", "SystemProductName", "BIOSVendor", "BaseBoardManufacturer"):
                    try:
                        parts.append(str(winreg.QueryValueEx(k, name)[0]))
                    except OSError:
                        pass
                text = " ".join(parts)
        elif sys.platform == "darwin":
            import subprocess
            out = subprocess.run(["sysctl", "-n", "kern.hv_vmm_present"], capture_output=True, text=True, timeout=5)
            text = "virtual machine (macOS)" if out.stdout.strip() == "1" else ""
        else:
            parts = []
            for name in ("sys_vendor", "product_name", "bios_vendor"):
                try:
                    with open(f"/sys/class/dmi/id/{name}", encoding="utf-8", errors="replace") as f:
                        parts.append(f.read().strip())
                except OSError:
                    pass
            text = " ".join(parts)
    except Exception:
        text = ""
    low = text.lower()
    rules = (("vmware", "VMware"), ("virtualbox", "VirtualBox"), ("innotek", "VirtualBox"),
             ("amazon ec2", "AWS EC2"), ("google compute engine", "Google Compute Engine"),
             ("proxmox", "Proxmox VE (KVM)"), ("qemu", "KVM/QEMU (es. Proxmox VE)"), ("kvm", "KVM/QEMU (es. Proxmox VE)"),
             ("openstack", "OpenStack"), ("nutanix", "Nutanix AHV"), ("xen", "Xen"), ("parallels", "Parallels"),
             ("bochs", "KVM/QEMU (es. Proxmox VE)"), ("virtual machine (macos)", "macchina virtuale"))
    name = next((label for key, label in rules if key in low), "")
    if not name and "microsoft corporation" in low and "virtual machine" in low:
        name = "Hyper-V (o Azure)"
    _VM_CACHE.append(name)
    return name


# ----------------------------------------------------------------------------------------
# Blocco della cartella dati: un solo motore per cartella, anche fra computer diversi
# ----------------------------------------------------------------------------------------
class DataFolderLock:
    """Blocco esclusivo del sistema operativo su state/daemon.lock: impedisce a due motori di scrivere lo stesso
    Vault, anche quando la cartella dati e' una condivisione di rete (SMB o NFS) usata da due computer. Il sistema lo
    rilascia da solo se il processo si chiude o termina in modo anomalo (nessun blocco «orfano»)."""

    def __init__(self, path=None):
        self.path = path or os.path.join(STATE_DIR, "daemon.lock")
        self.info_path = self.path + ".json"
        self._f = None

    def acquire(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        f = open(self.path, "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.lockf(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            return False
        self._f = f
        try:
            import socket
            atomic_write_json(self.info_path, {"host": socket.gethostname(), "pid": os.getpid(), "since": time.time()})
        except Exception:
            pass
        return True

    def holder(self):
        """Chi tiene il blocco (computer, PID), se l'ha annotato."""
        return read_json(self.info_path, {}) or {}

    def release(self):
        if self._f is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                self._f.seek(0)
                msvcrt.locking(self._f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.lockf(self._f, fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            self._f.close()
        finally:
            self._f = None


# ----------------------------------------------------------------------------------------
# I/O atomico (Windows: os.replace puo' fallire se il file e' aperto da un altro processo)
# ----------------------------------------------------------------------------------------

def atomic_write_bytes(path, data, retries=30):
    directory = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=TMP_PREFIX, dir=directory)
    last_err = None
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            try:
                os.fsync(f.fileno())
            except Exception:
                pass
        for i in range(retries):
            try:
                os.replace(tmp, path)
                return
            except PermissionError as e:
                last_err = e
                time.sleep(min(0.25, 0.03 * (i + 1)))
        raise last_err or PermissionError(f"Impossibile sostituire atomicamente {path}")
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except Exception:
                pass


def atomic_write_json(path, obj, indent=2):
    data = json.dumps(obj, indent=indent, ensure_ascii=False).encode("utf-8")
    atomic_write_bytes(path, data)


def read_json(path, default=None, retries=5):
    """Legge un JSON tollerando letture concorrenti (file momentaneamente bloccato o in scrittura).
    'utf-8-sig': accetta anche i file salvati con BOM (Blocco note, PowerShell 5)."""
    for i in range(retries):
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                return json.load(f)
        except FileNotFoundError:
            return default
        except (PermissionError, json.JSONDecodeError, UnicodeDecodeError):
            time.sleep(0.05 * (i + 1))
        except Exception:
            return default
    return default


def remove_quietly(path):
    try:
        if os.path.exists(path):
            os.remove(path)
    except Exception:
        pass


_LONE_SURROGATE_RE = re.compile("[\ud800-\udfff]")


def no_lone_surrogates(text):
    """Il testo con i surrogati isolati sostituiti da U+FFFD (stessa lunghezza: le posizioni non cambiano).

    Un surrogato isolato arriva da dati malformati ma reali: un'emoji spezzata in un JSON («\\ud83d» senza la sua
    meta'), un RTF, il nome di un file in un archivio TAR. Non e' codificabile in UTF-8: i tokenizer dei modelli
    rispondono «TextEncodeInput must be Union[...]» e l'invio al motore remoto fallisce nella codifica JSON, cosi'
    l'intero documento finiva tra i non riusciti. Va usato solo sul testo da ANALIZZARE, non su quello da scrivere."""
    try:
        text.encode("utf-8")
        return text
    except UnicodeEncodeError:
        return _LONE_SURROGATE_RE.sub("�", text)


# ----------------------------------------------------------------------------------------
# Configurazione
# ----------------------------------------------------------------------------------------

def _to_bool(v, default):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("1", "true", "yes", "si", "on"):
            return True
        if s in ("0", "false", "no", "off", ""):
            return False
    return default


def _validate_value(key, value, current):
    """Restituisce il valore validato oppure `current` se non valido."""
    if key in _BOOL_KEYS:
        return _to_bool(value, current)
    if key in _ENUM_KEYS:
        if isinstance(value, str):
            value = _ENUM_ALIASES.get(key, {}).get(value, value)   # nomi delle versioni precedenti
        return value if value in _ENUM_KEYS[key] else current
    if key in _FLOAT_KEYS:
        lo, hi = _FLOAT_KEYS[key]
        try:
            f = float(value)
        except (TypeError, ValueError):
            return current
        if f != f:  # NaN
            return current
        return round(min(max(f, lo), hi), 2)
    if key in _INT_KEYS:
        lo, hi = _INT_KEYS[key]
        try:
            n = int(float(value))
        except (TypeError, ValueError):
            return current
        return min(max(n, lo), hi)
    if key in _URL_KEYS:
        if isinstance(value, str):
            s = value.strip()
            if not s:
                return DEFAULT_SETTINGS[key]
            if len(s) <= 500 and not any(ch.isspace() for ch in s):
                import ipaddress
                import urllib.parse
                try:
                    u = urllib.parse.urlsplit(s)
                    port = u.port
                except ValueError:
                    return current
                host = (u.hostname or "").lower()
                if u.scheme not in ("http", "https") or not host or u.username or u.password or u.query or u.fragment:
                    return current
                if port is not None and not 1 <= port <= 65535:
                    return current
                try:
                    ip = ipaddress.ip_address(host)
                    if ip.is_link_local or ip.is_unspecified:
                        return current
                    if u.scheme == "http" and not (ip.is_loopback or ip.is_private):
                        return current
                except ValueError:
                    if u.scheme == "http" and host != "localhost" and key != "remote_server":
                        return current
                return s
        return current
    if key in _HOST_KEYS:
        if isinstance(value, str):
            s = value.strip()
            if s in ("0.0.0.0", "127.0.0.1", "localhost", "::", "::1"):
                return s
            try:
                import ipaddress
                ipaddress.ip_address(s)   # accetta solo un IP letterale (niente nomi di dominio)
                return s
            except ValueError:
                pass
        return current
    if key in _STR_KEYS:
        if SETTINGS_BY_KEY[key].kind == "labels":
            # Categorie personalizzate: elenco gia' normalizzato con le regole di custom_labels (stesse del motore).
            # Prima si separa (anche sugli «a capo» inviati dalle API), poi si puliscono le singole etichette: nessun
            # taglio a meta' di un'etichetta. Le etichette scartate si leggono con custom_labels.validate.
            if isinstance(value, (str, list, tuple)):
                return _custom_labels.normalize(value[: _STR_KEYS[key] * 4] if isinstance(value, str) else value)
            return current
        if isinstance(value, str):
            s = value.strip()[: _STR_KEYS[key]]
            if key in _TOKEN_KEYS:
                s = re.sub(r"[^A-Za-z0-9_\-]", "", s)   # token: solo caratteri sicuri in URL/header
            else:
                s = re.sub(r"[\x00-\x1f]", "", s)
            return s
        return current
    return current


def normalize_settings(raw):
    cfg = dict(DEFAULT_SETTINGS)
    if isinstance(raw, dict):
        for k, v in raw.items():
            if k in DEFAULT_SETTINGS:
                cfg[k] = _validate_value(k, v, DEFAULT_SETTINGS[k])
            elif k not in OBSOLETE_KEYS:
                cfg[k] = v  # chiavi sconosciute: preservate ma ignorate
    return apply_profile(cfg)


_last_good_cfg = None


def _read_config_strict(retries=6):
    """Legge CONFIG_FILE distinguendo FileNotFoundError da un file esistente ma illeggibile/bloccato.
    Restituisce (dict | None, reason: None | 'missing' | 'locked' | 'corrupt')."""
    last_err = None
    for i in range(retries):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data, None
            return None, "corrupt"
        except FileNotFoundError:
            return {}, "missing"
        except PermissionError as e:
            last_err = ("locked", e)
            time.sleep(min(0.2, 0.04 * (i + 1)))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            last_err = ("corrupt", e)
            time.sleep(min(0.2, 0.04 * (i + 1)))
        except OSError as e:
            last_err = ("locked", e)
            time.sleep(min(0.2, 0.04 * (i + 1)))
    return None, (last_err[0] if last_err else "corrupt")


def load_config():
    global _last_good_cfg
    with _config_lock:
        raw, err = _read_config_strict()
        if raw is not None:
            _last_good_cfg = dict(raw)
            return normalize_settings(raw)
        if _last_good_cfg is not None:
            return normalize_settings(_last_good_cfg)
        return normalize_settings({})


def _backup_unreadable_config():
    """Se config.json esiste ma non e' un JSON valido (es. modifica manuale errata) se ne conserva una copia."""
    if os.path.exists(CONFIG_FILE):
        backup = CONFIG_FILE + time.strftime(".illeggibile-%Y%m%d-%H%M%S")
        try:
            import shutil
            shutil.copy2(CONFIG_FILE, backup)
            log(f"ATTENZIONE: config.json non valido, copia salvata in {os.path.basename(backup)}")
        except Exception:
            pass


def save_config(updates, admin=False):
    """Aggiorna config.json. Restituisce (config, errore_o_None)."""
    global _last_good_cfg
    with _config_lock:
        raw, err = _read_config_strict()
        if raw is None:
            if err == "corrupt":
                _backup_unreadable_config()
            base = normalize_settings(_last_good_cfg or {})
            return base, "Impossibile leggere config.json (bloccato o danneggiato): salvataggio annullato per proteggere le impostazioni."
        cfg = normalize_settings(raw)
        if not isinstance(updates, dict):
            return cfg, None
        locked = bool(cfg.get("lock_settings")) and not admin
        # Passaggio esplicito a PA in questo salvataggio: vince sugli altri valori della stessa richiesta (una pagina
        # che invia l'istantanea completa non deve far tornare subito a PD il profilo appena scelto).
        to_pa = (not locked and cfg.get("compliance_mode") != "PA"
                 and _validate_value("compliance_mode", updates.get("compliance_mode"), None) == "PA")
        rejected = []
        for k, v in updates.items():
            if k not in DEFAULT_SETTINGS:
                continue
            if k == "lock_settings" and not admin:
                continue
            if locked and k not in _UNLOCKED_KEYS:
                if _validate_value(k, v, cfg[k]) != cfg[k]:
                    rejected.append(k)
                continue
            cfg[k] = _validate_value(k, v, cfg[k])
        if not locked and not to_pa:
            # Se l'utente cambia un valore garantito dal profilo PA (un filtro spento, la soglia alzata, un ensemble
            # ridotto a un solo motore), il profilo passa automaticamente a PD.
            if pa_violations(cfg):
                cfg["compliance_mode"] = "PD"
        cfg = normalize_settings(cfg)
        atomic_write_json(CONFIG_FILE, cfg, indent=4)
        _last_good_cfg = dict(cfg)
        err_msg = None
        if rejected:
            err_msg = "Impostazioni bloccate dall'amministratore (lock_settings): modifiche ignorate."
        return cfg, err_msg


# ----------------------------------------------------------------------------------------
# Opzioni scelte dai client della rete (Remote Control e Germano Client): valgono solo per le richieste di quel client,
# mai per la configurazione del server. Profilo PA o lock_settings: non si cambiano (Compliance Lock).
# ----------------------------------------------------------------------------------------
CENSOR_KEYS = tuple(k for k in FEATURE_KEYS if k.startswith("censor_"))
CLIENT_OPTION_KEYS = tuple(s.key for s in SETTINGS if s.client)     # dal registro: soglia, modelli, regole, categorie
# numbered: etichette numerate [PERSONA_1], ripristinabili; generic: [PERSONA], irreversibili; blackout: ████, irreversibile
MASKING_MODES = ("numbered", "generic", "blackout")
BLACKOUT_LABEL = "████"


def options_locked(cfg):
    """True se le opzioni di elaborazione dei client non si possono cambiare: profilo PA (protezione massima imposta)
    oppure impostazioni bloccate dall'amministratore (lock_settings)."""
    return cfg.get("compliance_mode") == "PA" or bool(cfg.get("lock_settings"))


def server_options(cfg):
    """Opzioni in vigore sul server, nel formato usato dai client."""
    out = {k: cfg.get(k, DEFAULT_SETTINGS[k]) for k in CLIENT_OPTION_KEYS}
    out["masking"] = "numbered" if cfg.get("enable_deanonymize", True) else "generic"
    return out


def validate_options(raw, cfg):
    """Opzioni inviate da un client, validate come config.json (valori non validi = quelli del server)."""
    base = server_options(cfg)
    if not isinstance(raw, dict):
        return base
    out = dict(base)
    for k in CLIENT_OPTION_KEYS:
        if k in raw:
            out[k] = _validate_value(k, raw[k], base[k])
    m = raw.get("masking")
    if m in MASKING_MODES:
        out["masking"] = m
    return out


def options_differ(opts, cfg):
    """True se le opzioni richieste cambiano qualcosa rispetto a quelle del server."""
    return validate_options(opts, cfg) != server_options(cfg)


def options_to_settings(opts):
    """Opzioni di un client -> impostazioni del motore per quella sola richiesta (+ etichetta sostitutiva)."""
    settings = {k: opts[k] for k in CLIENT_OPTION_KEYS if k in opts}
    masking = opts.get("masking", "numbered")
    settings["enable_deanonymize"] = masking == "numbered"
    return settings, (BLACKOUT_LABEL if masking == "blackout" else None)


def load_users():
    """Utenti per l'accesso dalla rete: [{"username", "pbkdf2": {...}, "created"}]. Mai restituiti alla rete."""
    global _last_good_cfg
    with _config_lock:
        raw, _err = _read_config_strict()
        if raw is not None:
            _last_good_cfg = dict(raw)
            src = raw
        elif _last_good_cfg is not None:
            src = _last_good_cfg
        else:
            return []
    users = src.get("users")
    if not isinstance(users, list):
        return []
    return [u for u in users if isinstance(u, dict) and isinstance(u.get("username"), str)
            and isinstance(u.get("pbkdf2"), dict)]


def save_users(users):
    """Scrive l'elenco degli utenti in config.json lasciando invariato tutto il resto."""
    global _last_good_cfg
    with _config_lock:
        raw, err = _read_config_strict()
        if raw is None:
            if err == "corrupt":
                _backup_unreadable_config()
            raise RuntimeError("Impossibile leggere config.json: aggiornamento utenti annullato per evitare la perdita delle impostazioni.")
        cfg = normalize_settings(raw)
        cfg["users"] = list(users)
        if not users:
            cfg["auth_enabled"] = False      # senza utenti l'accesso con password non avrebbe nessun ingresso
        atomic_write_json(CONFIG_FILE, cfg, indent=4)
        _last_good_cfg = dict(cfg)
        return cfg


# ----------------------------------------------------------------------------------------
# Nomi file
# ----------------------------------------------------------------------------------------

_WIN_RESERVED = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {f"COM{i}" for i in "123456789¹²³"} \
    | {f"LPT{i}" for i in "123456789¹²³"}
_INVALID_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_filename(name, max_len=150, fallback="file"):
    """Nome file sicuro per Windows che preserva lettere accentate e caratteri Unicode."""
    name = unicodedata.normalize("NFC", str(name or ""))
    name = name.replace("\\", "/").split("/")[-1]
    # spazi e punti in testa e in coda tolti INSIEME: «a. .» diventava «a.» (Windows toglie da solo il punto finale e
    # il file creato non ha il nome atteso)
    name = _INVALID_CHARS_RE.sub("_", name).strip(" .\t")
    if not name:
        name = fallback
    base, ext = os.path.splitext(name)
    # nome riservato anche se seguito da spazi («con .txt», «NUL  .log»): per Windows fino alla 10 e' la periferica
    if base.upper().split(".")[0].strip() in _WIN_RESERVED:
        base = "_" + base
    if len(ext) > 16:
        base, ext = base + ext, ""
    if len(base) + len(ext) > max_len:
        base = base[: max(1, max_len - len(ext))]
    return (base + ext).rstrip(" .") or fallback


def safe_relpath(rel, max_depth=12):
    """Percorso relativo sicuro (niente '..', unita', percorsi assoluti)."""
    parts = []
    for p in str(rel or "").replace("\\", "/").split("/"):
        p = p.strip()
        if not p or p in (".", ".."):
            continue
        parts.append(safe_filename(p))
    parts = parts[-max_depth:]
    return os.path.join(*parts) if parts else ""


IGNORED_NAMES = {"thumbs.db", "desktop.ini", ".ds_store", "ehthumbs.db", "ehthumbs_vista.db"}
IGNORED_SUFFIXES = (".tmp", ".temp", ".crdownload", ".part", ".partial", ".download", ".!ut", ".opdownload")
IGNORED_PREFIXES = ("~$", ".~lock.", "~wrl", "._", TMP_PREFIX)


def is_ignored_file(path):
    name = os.path.basename(path)
    low = name.lower()
    if low in IGNORED_NAMES or low.startswith(IGNORED_PREFIXES) or low.endswith(IGNORED_SUFFIXES):
        return True
    try:
        attrs = getattr(os.stat(path), "st_file_attributes", 0)
        # FILE_ATTRIBUTE_HIDDEN (0x2) | FILE_ATTRIBUTE_SYSTEM (0x4)
        if attrs & 0x6:
            return True
    except Exception:
        pass
    return False


def unique_path(path):
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    i = 2
    while True:
        cand = f"{base} ({i}){ext}"
        if not os.path.exists(cand):
            return cand
        i += 1


def same_file_content(a, b, chunk=1 << 20):
    try:
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        with open(a, "rb") as fa, open(b, "rb") as fb:
            while True:
                x = fa.read(chunk)
                y = fb.read(chunk)
                if x != y:
                    return False
                if not x:
                    return True
    except Exception:
        return False
