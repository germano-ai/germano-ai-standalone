"""Chiavi pubbliche e verifica della firma dell'indice degli aggiornamenti (2.00, rilievo INT-03).

Fino alla 1.10 un aggiornamento era accettato se la sua impronta SHA-256 coincideva con quella scritta in
`version.json`: ma indice e pacchetto arrivano dalla stessa origine, quindi chi otteneva le credenziali dell'hosting
poteva pubblicare un indice con la propria impronta e ogni installazione avrebbe scaricato ed eseguito quel pacchetto.

Ora `version.json` e' accompagnato da `version.json.sig`: una firma Ed25519 dei byte esatti dell'indice, fatta dal
fondatore con una chiave PRIVATA che non sta ne' nei sorgenti ne' sul server (build/firma_aggiornamenti.py). Il
programma contiene solo le chiavi PUBBLICHE qui sotto.
- Indice con firma valida: gli aggiornamenti seguono le impostazioni (controllo, download e installazione automatica).
- Indice senza firma, con firma non valida o di una chiave sconosciuta: l'aggiornamento viene solo SEGNALATO; non
  viene mai scaricato ne' installato in automatico. Resta possibile avviarlo a mano dalla Dashboard.
- UPDATE_PUBLIC_KEYS vuoto (nessuna chiave ancora generata): nessun indice puo' risultare firmato, quindi nessun
  aggiornamento automatico.

Formato di version.json.sig (JSON): {"alg": "ed25519", "key": "<chiave pubblica, 64 esadecimali>", "sig": "<128 esadecimali>"}
Per ruotare la chiave: aggiungere la nuova in UPDATE_PUBLIC_KEYS in una versione firmata con la vecchia, poi togliere
la vecchia nella versione successiva.
Questo file e' identico nella suite (germano/update_keys.py) e nel client (update_keys.py).
"""
import json

try:
    from . import ed25519
except ImportError:                      # client leggero: moduli nella stessa cartella
    import ed25519

SIGNATURE_FILE = "version.json.sig"
MAX_SIGNATURE_BYTES = 4096
# Chiavi pubbliche Ed25519 del fondatore (esadecimale, 64 caratteri). Le scrive «build/firma_aggiornamenti.py genera».
UPDATE_PUBLIC_KEYS = (
    "ee6da518889b146a09bfd54fd83d0325b0d8d26f6cf25eb9218bed6206615169",
)


def verify_index(index_bytes, signature_bytes, keys=None):
    """True solo se `signature_bytes` (contenuto di version.json.sig) e' una firma valida dei byte esatti di
    version.json per una delle chiavi pubbliche incluse nel programma. Qualsiasi errore = non firmato."""
    keys = UPDATE_PUBLIC_KEYS if keys is None else keys
    if not keys or not index_bytes or not signature_bytes or len(signature_bytes) > MAX_SIGNATURE_BYTES:
        return False
    try:
        doc = json.loads(signature_bytes.decode("utf-8-sig"))
        if not isinstance(doc, dict) or doc.get("alg") != "ed25519":
            return False
        key = str(doc.get("key") or "").strip().lower()
        if key not in {str(k).strip().lower() for k in keys}:
            return False
        return ed25519.verify(bytes.fromhex(key), bytes(index_bytes), bytes.fromhex(str(doc.get("sig") or "")))
    except Exception:
        return False


def signature_document(secret, index_bytes):
    """Contenuto di version.json.sig per i byte dell'indice (usato dallo strumento di firma)."""
    return json.dumps({"alg": "ed25519", "key": ed25519.public_from_secret(secret).hex(),
                       "sig": ed25519.sign(secret, bytes(index_bytes)).hex()}, indent=1).encode("utf-8")
