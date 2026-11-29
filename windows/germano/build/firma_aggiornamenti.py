"""Firma dell'indice degli aggiornamenti (version.json) con Ed25519 - Germano AI 2.00, rilievo INT-03.

Perche': fino alla 1.10 un aggiornamento era accettato se la sua impronta SHA-256 coincideva con quella scritta in
version.json, ma indice e pacchetto arrivano dalla stessa origine. Dalla 2.00 l'indice e' accompagnato da
version.json.sig, firma dei byte esatti dell'indice fatta con una chiave PRIVATA che resta solo al fondatore: non sta
nei sorgenti, non sta su GitHub, non sta sul server dei download. Suite e client contengono solo le chiavi PUBBLICHE
(germano/update_keys.py e germano-client/update_keys.py) e, senza una firma valida, segnalano l'aggiornamento ma non
lo scaricano ne' lo installano da soli.

Uso (solo libreria standard, con il Python di Germano o qualsiasi Python 3.9+):

  python -B firma_aggiornamenti.py genera   <file chiave privata> [--aggiorna-sorgenti]
      Crea una chiave privata nuova (32 byte casuali, in esadecimale) nel file indicato, che NON deve stare dentro la
      cartella dei sorgenti: conservala fuori dal progetto (chiavetta cifrata, gestore di password). Stampa la chiave
      pubblica; con --aggiorna-sorgenti la scrive in UPDATE_PUBLIC_KEYS di tutti gli update_keys.py degli alberi
      (windows, linux, macos, suite e client). Non sovrascrive mai un file esistente.

  python -B firma_aggiornamenti.py firma    <version.json> <file chiave privata>
      Scrive version.json.sig accanto all'indice e ricontrolla la firma. Da rifare OGNI volta che version.json cambia
      (anche di un solo byte) e da pubblicare insieme all'indice, nella stessa cartella di download.germano.ai.

  python -B firma_aggiornamenti.py verifica <version.json> [version.json.sig]
      Controlla la firma con le chiavi pubbliche incluse in questi sorgenti (codice di uscita 0 = valida).

  python -B firma_aggiornamenti.py pubblica <file chiave privata>
      Stampa la chiave pubblica corrispondente a una chiave privata.

Rotazione: aggiungi la chiave nuova a UPDATE_PUBLIC_KEYS in una versione firmata con la vecchia; togli la vecchia nella
versione successiva. Se la chiave privata va persa o viene esposta: genera una chiave nuova e pubblica una versione
con la sola chiave nuova (gli utenti la installeranno a mano, perche' nessun indice risulta piu' firmato per loro).
"""
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUITE = os.path.dirname(HERE)                                   # .../sorgenti/<sistema>/germano
SOURCES = os.path.dirname(os.path.dirname(SUITE))               # .../sorgenti


def _load(name):
    path = os.path.join(SUITE, "germano", name + ".py")
    spec = importlib.util.spec_from_file_location("germano_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["germano_" + name] = mod
    spec.loader.exec_module(mod)
    return mod


ed25519 = _load("ed25519")
sys.modules.setdefault("ed25519", ed25519)                      # update_keys lo importa per nome
update_keys = _load("update_keys")


def _inside(path, root):
    try:
        return os.path.commonpath([os.path.realpath(path), os.path.realpath(root)]) == os.path.realpath(root)
    except ValueError:
        return False


def read_secret(path):
    with open(path, "r", encoding="ascii") as f:
        text = f.read().strip()
    if not re.fullmatch(r"[0-9a-fA-F]{64}", text):
        raise SystemExit(f"{path}: non e' una chiave privata di Germano (64 caratteri esadecimali).")
    return bytes.fromhex(text)


def key_files():
    """Tutti gli update_keys.py degli alberi dei sorgenti (suite e client di ogni sistema)."""
    out = []
    for system in sorted(os.listdir(SOURCES)):
        for rel in (os.path.join("germano", "germano", "update_keys.py"), os.path.join("germano-client", "update_keys.py")):
            p = os.path.join(SOURCES, system, rel)
            if os.path.isfile(p):
                out.append(p)
    return out


def add_public_key(public_hex):
    """Aggiunge la chiave a UPDATE_PUBLIC_KEYS in ogni update_keys.py. Restituisce i file modificati."""
    changed = []
    for path in key_files():
        with open(path, "r", encoding="utf-8", newline="") as f:
            text = f.read()
        m = re.search(r"^UPDATE_PUBLIC_KEYS = \((.*?)\)[ \t]*$", text, re.M | re.S)
        if not m:
            raise SystemExit(f"{path}: riga UPDATE_PUBLIC_KEYS non trovata.")
        keys = re.findall(r"[0-9a-fA-F]{64}", m.group(1))
        if public_hex in [k.lower() for k in keys]:
            continue
        keys.append(public_hex)
        body = "".join(f'\n    "{k.lower()}",' for k in keys) + "\n"
        text = text[:m.start()] + f"UPDATE_PUBLIC_KEYS = ({body})" + text[m.end():]
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        changed.append(path)
    return changed


def cmd_genera(args):
    if not args:
        raise SystemExit("Indica il file in cui scrivere la chiave privata (fuori dalla cartella dei sorgenti).")
    path = os.path.abspath(args[0])
    if _inside(path, SOURCES) or _inside(path, os.path.dirname(SOURCES)):
        raise SystemExit("La chiave privata non deve stare nella cartella del progetto: scegli un percorso esterno "
                         "(chiavetta cifrata, cartella personale protetta).")
    if os.path.exists(path):
        raise SystemExit(f"{path} esiste gia': non viene sovrascritto.")
    if not ed25519.self_test():
        raise SystemExit("Autoverifica di Ed25519 non superata: nessuna chiave generata.")
    secret = ed25519.generate_secret()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as f:
        f.write(secret.hex() + "\n")
    public = ed25519.public_from_secret(secret).hex()
    print(f"Chiave privata scritta in: {path}")
    print("  Conservala fuori dal progetto e fanne una copia di sicurezza: senza di essa non potrai piu' firmare.")
    print(f"Chiave pubblica: {public}")
    if "--aggiorna-sorgenti" in args:
        for p in add_public_key(public):
            print(f"  aggiunta a {os.path.relpath(p, SOURCES)}")
        print("  Ricostruisci i pacchetti: solo le versioni costruite da ora in poi riconoscono questa chiave.")
    else:
        print("  Aggiungila a UPDATE_PUBLIC_KEYS in ogni update_keys.py (oppure rilancia con --aggiorna-sorgenti).")
    return 0


def cmd_pubblica(args):
    if not args:
        raise SystemExit("Indica il file della chiave privata.")
    print(ed25519.public_from_secret(read_secret(args[0])).hex())
    return 0


def cmd_firma(args):
    if len(args) < 2:
        raise SystemExit("Uso: firma <version.json> <file chiave privata>")
    index_path, secret = os.path.abspath(args[0]), read_secret(args[1])
    with open(index_path, "rb") as f:
        index = f.read()
    doc = update_keys.signature_document(secret, index)
    sig_path = os.path.join(os.path.dirname(index_path), update_keys.SIGNATURE_FILE)
    with open(sig_path, "wb") as f:
        f.write(doc)
    public = ed25519.public_from_secret(secret).hex()
    if not update_keys.verify_index(index, doc, keys=(public,)):
        raise SystemExit("La firma appena scritta non supera la verifica: non pubblicarla.")
    print(f"Firma scritta in: {sig_path}  (chiave pubblica {public[:16]}...)")
    known = {str(k).lower() for k in update_keys.UPDATE_PUBLIC_KEYS}
    if public not in known:
        print("ATTENZIONE: questa chiave pubblica NON e' in UPDATE_PUBLIC_KEYS di questi sorgenti: i programmi "
              "costruiti da qui tratteranno l'indice come non firmato.")
        return 2
    print("Verificata con le chiavi pubbliche dei sorgenti. Pubblica version.json e version.json.sig insieme.")
    return 0


def cmd_verifica(args):
    if not args:
        raise SystemExit("Uso: verifica <version.json> [version.json.sig]")
    index_path = os.path.abspath(args[0])
    sig_path = os.path.abspath(args[1]) if len(args) > 1 else os.path.join(os.path.dirname(index_path), update_keys.SIGNATURE_FILE)
    with open(index_path, "rb") as f:
        index = f.read()
    if not os.path.isfile(sig_path):
        print(f"NON FIRMATO: manca {sig_path}")
        return 1
    with open(sig_path, "rb") as f:
        sig = f.read()
    if not update_keys.UPDATE_PUBLIC_KEYS:
        print("NON VERIFICABILE: UPDATE_PUBLIC_KEYS e' vuoto in questi sorgenti (nessuna chiave ancora generata).")
        return 1
    ok = update_keys.verify_index(index, sig)
    print("FIRMA VALIDA" if ok else "FIRMA NON VALIDA (indice modificato dopo la firma, chiave sconosciuta o file rovinato)")
    return 0 if ok else 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    commands = {"genera": cmd_genera, "firma": cmd_firma, "verifica": cmd_verifica, "pubblica": cmd_pubblica}
    if not argv or argv[0] not in commands:
        print(__doc__)
        return 1
    return commands[argv[0]](argv[1:])


if __name__ == "__main__":
    sys.exit(main())
