"""Cifratura a riposo dei dati personali che Germano conserva (Vault, registro delle sessioni) - 2.00, rilievo INT-08.

Fino alla 1.10 il Vault (tutti i dati personali mai trattati, gia' classificati) stava in chiaro sul disco: bastava
una copia della cartella dati (portatile rubato senza cifratura del disco, backup, sincronizzazione nel cloud).

Come funziona
- Una chiave casuale da 32 byte per cartella dati, nel file «vault.key» accanto al Vault:
    Windows      protetta con DPAPI (CryptProtectData, ambito utente): il file e' inutilizzabile da un altro utente o
                 su un altro computer;
    Linux, macOS file con permessi 0600 in una cartella 0700 (protezione del sistema operativo: va abbinata alla
                 cifratura del disco, perche' la chiave sta accanto ai dati).
- I valori vengono sigillati uno per uno (cifratura autenticata) e scritti come testo «germano-enc:v1:<base64>», cosi'
  restano nelle stesse colonne del database e negli stessi file di prima. Un valore senza questo prefisso e' un valore
  in chiaro di una versione precedente: viene letto com'e' e riscritto cifrato (migrazione automatica).
- Le chiavi di ricerca (categoria + dato) diventano impronte HMAC: il database non contiene piu' il dato nemmeno li'.

Primitive. Il runtime di Germano non include librerie crittografiche di terze parti e questo modulo non ne aggiunge:
usa solo la libreria standard di Python (hashlib, hmac, secrets) e, su Windows, DPAPI.
- cifratura: flusso SHAKE-256 (SHA-3, FIPS 202) con chiave e nonce casuale da 16 byte, in XOR con il dato;
- autenticazione: HMAC-SHA256 su versione, nonce, dati associati e testo cifrato (encrypt-then-MAC), 16 byte;
- chiavi distinte per cifratura, autenticazione e impronte di ricerca, derivate dalla chiave con HMAC-SHA256.
Un valore alterato o cifrato con un'altra chiave non viene mai restituito: open() solleva BadData.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import sys

KEY_FILE = "vault.key"
PREFIX = "germano-enc:v1:"
LOOKUP_PREFIX = "h1:"
_MAGIC = b"G1"
_NONCE = 16
_TAG = 16


class KeyUnavailable(Exception):
    """La chiave del Vault non si puo' leggere (file della chiave di un altro utente o di un altro computer, profilo
    utente ripristinato, file danneggiato). I dati cifrati restano sul disco, intatti e illeggibili."""


class BadData(ValueError):
    """Valore cifrato alterato, troncato o sigillato con un'altra chiave."""


def enabled():
    """La cifratura e' attiva di serie; GERMANO_VAULT_ENCRYPTION=0 la disattiva (i dati gia' cifrati restano leggibili)."""
    return (os.environ.get("GERMANO_VAULT_ENCRYPTION") or "1").strip().lower() not in ("0", "off", "no", "false")


# ------------------------------------------------------------------------------------------------ DPAPI (Windows)
def _dpapi(data, protect):
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    buf = ctypes.create_string_buffer(data, len(data))
    src = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    dst = BLOB()
    flags = 0x1                                      # CRYPTPROTECT_UI_FORBIDDEN: mai finestre di dialogo
    if protect:
        ok = crypt32.CryptProtectData(ctypes.byref(src), "Germano AI Vault", None, None, None, flags, ctypes.byref(dst))
    else:
        ok = crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None, None, flags, ctypes.byref(dst))
    if not ok:
        raise OSError(ctypes.get_last_error(), "DPAPI: operazione non riuscita")
    try:
        return ctypes.string_at(dst.pbData, dst.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(dst.pbData, ctypes.c_void_p))


# ------------------------------------------------------------------------------------------------ chiave
class Key:
    __slots__ = ("enc", "mac", "lookup", "protection")

    def __init__(self, master, protection="memory"):
        if not isinstance(master, (bytes, bytearray)) or len(master) != 32:
            raise KeyUnavailable("chiave del Vault non valida")
        self.enc = hmac.new(master, b"germano vault v1 cifratura", hashlib.sha256).digest()
        self.mac = hmac.new(master, b"germano vault v1 autenticazione", hashlib.sha256).digest()
        self.lookup = hmac.new(master, b"germano vault v1 ricerca", hashlib.sha256).digest()
        self.protection = protection


def protect_folder(folder):
    """Linux e macOS: la cartella dei dati personali accessibile solo al proprietario (0700). Su Windows i permessi
    sono quelli del profilo utente e la chiave e' protetta da DPAPI."""
    if os.name != "nt":
        try:
            os.chmod(folder, 0o700)
        except OSError:
            pass


def protect_file(path):
    """Linux e macOS: file leggibile e scrivibile solo dal proprietario (0600)."""
    if os.name != "nt":
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def key_path(folder):
    return os.path.join(folder, KEY_FILE)


def load_key(folder, create=True):
    """Chiave della cartella dati (creata al primo uso se create=True). None se non esiste e create=False.
    KeyUnavailable se il file c'e' ma non si puo' aprire con questo utente."""
    path = key_path(folder)
    try:
        with open(path, "r", encoding="utf-8") as f:
            doc = json.load(f)
    except FileNotFoundError:
        doc = None
    except (OSError, ValueError) as e:
        raise KeyUnavailable(f"file della chiave del Vault illeggibile ({type(e).__name__})") from None
    if doc is None:
        if not create:
            return None
        return _create_key(folder, path)
    try:
        blob = base64.b64decode(doc.get("key") or "", validate=True)
        protection = doc.get("protection")
        if protection == "dpapi":
            if os.name != "nt":
                raise KeyUnavailable("chiave del Vault protetta da Windows (DPAPI): non utilizzabile su questo sistema")
            master = _dpapi(blob, protect=False)
        elif protection == "file":
            master = blob
        else:
            raise KeyUnavailable("protezione della chiave del Vault sconosciuta")
    except KeyUnavailable:
        raise
    except Exception as e:
        raise KeyUnavailable("la chiave del Vault non si apre con questo utente su questo computer "
                             f"({type(e).__name__}): il Vault cifrato resta sul disco, illeggibile. Ripristina il "
                             "profilo utente originale oppure importa una copia in chiaro del Vault.") from None
    return Key(master, protection)


def _create_key(folder, path):
    os.makedirs(folder, exist_ok=True)
    protect_folder(folder)
    master = secrets.token_bytes(32)
    if os.name == "nt":
        doc = {"v": 1, "protection": "dpapi", "key": base64.b64encode(_dpapi(master, protect=True)).decode("ascii")}
    else:
        doc = {"v": 1, "protection": "file", "key": base64.b64encode(master).decode("ascii")}
    data = json.dumps(doc).encode("utf-8")
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:                           # un altro processo l'ha appena creata: si usa quella
        return load_key(folder, create=False)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
    except BaseException:
        try:
            os.remove(path)
        except OSError:
            pass
        raise
    protect_file(path)
    return Key(master, doc["protection"])


# ------------------------------------------------------------------------------------------------ sigillo
def seal(key, data, aad=b""):
    """Dato sigillato: versione (2) + nonce (16) + testo cifrato + autenticazione (16)."""
    nonce = secrets.token_bytes(_NONCE)
    stream = hashlib.shake_256(b"germano-flusso-v1" + key.enc + nonce).digest(len(data))
    ct = bytes(a ^ b for a, b in zip(data, stream)) if len(data) < 4096 else \
        (int.from_bytes(data, "big") ^ int.from_bytes(stream, "big")).to_bytes(len(data), "big")
    tag = hmac.new(key.mac, _MAGIC + nonce + len(aad).to_bytes(4, "big") + aad + ct, hashlib.sha256).digest()[:_TAG]
    return _MAGIC + nonce + ct + tag


def open_(key, blob, aad=b""):
    """Dato in chiaro di un sigillo; BadData se e' stato alterato o la chiave non e' quella."""
    if len(blob) < len(_MAGIC) + _NONCE + _TAG or blob[:2] != _MAGIC:
        raise BadData("sigillo non valido")
    nonce, ct, tag = blob[2:2 + _NONCE], blob[2 + _NONCE:-_TAG], blob[-_TAG:]
    good = hmac.new(key.mac, _MAGIC + nonce + len(aad).to_bytes(4, "big") + aad + ct, hashlib.sha256).digest()[:_TAG]
    if not hmac.compare_digest(tag, good):
        raise BadData("dato cifrato alterato o sigillato con un'altra chiave")
    stream = hashlib.shake_256(b"germano-flusso-v1" + key.enc + nonce).digest(len(ct))
    if len(ct) < 4096:
        return bytes(a ^ b for a, b in zip(ct, stream))
    return (int.from_bytes(ct, "big") ^ int.from_bytes(stream, "big")).to_bytes(len(ct), "big")


def is_sealed(text):
    return isinstance(text, str) and text.startswith(PREFIX)


def seal_text(key, text, aad=b""):
    return PREFIX + base64.b64encode(seal(key, text.encode("utf-8", "surrogatepass"), aad)).decode("ascii")


def open_text(key, text, aad=b""):
    """Testo in chiaro: un valore senza prefisso e' gia' in chiaro (versioni precedenti) e torna com'e'."""
    if not is_sealed(text):
        return text
    if key is None:
        raise KeyUnavailable("valore cifrato ma la chiave del Vault non c'e'")
    try:
        blob = base64.b64decode(text[len(PREFIX):], validate=True)
    except Exception:
        raise BadData("sigillo non valido") from None
    return open_(key, blob, aad).decode("utf-8", "surrogatepass")


def lookup(key, text):
    """Impronta di ricerca (HMAC-SHA256 con chiave): stessa stringa, stessa impronta; dall'impronta non si risale al dato."""
    return LOOKUP_PREFIX + hmac.new(key.lookup, text.encode("utf-8", "surrogatepass"), hashlib.sha256).hexdigest()[:48]


def self_test():
    """Prova interna (usata dalle suite): sigillo, apertura, rifiuto di un dato alterato."""
    k = Key(bytes(range(32)))
    for size in (0, 1, 31, 4096, 70000):
        data = secrets.token_bytes(size)
        box = seal(k, data, b"x")
        assert open_(k, box, b"x") == data
        for bad in (box[:-1] + bytes([box[-1] ^ 1]), box[:20] + bytes([box[20] ^ 1]) + box[21:] if size else box[:-2]):
            try:
                open_(k, bad, b"x")
                raise AssertionError("dato alterato accettato")
            except BadData:
                pass
        try:
            open_(k, box, b"y")
            raise AssertionError("dati associati diversi accettati")
        except BadData:
            pass
    assert open_text(k, seal_text(k, "Mario Rossi")) == "Mario Rossi" and open_text(k, "in chiaro") == "in chiaro"
    assert lookup(k, "a") == lookup(k, "a") != lookup(k, "b")
    return True


if __name__ == "__main__":
    print("secretbox:", "OK" if self_test() else "ERRORE", "-", sys.platform)
