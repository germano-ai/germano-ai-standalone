"""Categorie personalizzate zero-shot di GLiNER2-PII: UN solo posto per limiti, analisi e validazione (2.00).

Prima i limiti erano scritti in sei punti diversi (motore, validazione di config.json, pagina, guide) e non
coincidevano: 20 categorie promesse, 16 applicate, tagli silenziosi a 60 e a 500 caratteri (rilievi MOT-10, MOT-11).
Ora motore (engine_onnx), configurazione (common), server e pagine leggono le costanti di questo modulo e nessuna
etichetta viene piu' tagliata o scartata in silenzio: `validate` restituisce le etichette accettate E quelle scartate
con il motivo, che la Dashboard mostra all'utente.

Regole:
- al massimo MAX_LABELS etichette, ognuna di 2..MAX_LABEL_CHARS caratteri (oltre: scartata, non troncata);
- niente parentesi quadre: «[E]», «[P]», «[SEP_TEXT]» sono marcatori dello schema del modello e ne altererebbero
  la struttura per tutta la richiesta, comprese le categorie predefinite;
- niente doppioni e niente etichette uguali a una categoria predefinita (es. «email»): quei dati sono gia' coperti e
  l'etichetta li farebbe diventare tutti «dato personalizzato»;
- il prefisso delle etichette davanti al testo ha un tetto in subword (MAX_PREFIX_SUBWORDS, rilievo MOT-09): senza
  tetto, etichette lunghe riducevano lo spazio del testo fino a una parola per finestra (340 chiamate al modello per
  un blocco). Le etichette che non entrano nel tetto vengono scartate con il motivo.
Modulo senza dipendenze pesanti: lo importano anche il server web e la validazione di config.json.
"""
import re

MAX_LABELS = 20
MAX_LABEL_CHARS = 60
MAX_FIELD_CHARS = 1300              # campo intero: 20 etichette da 60 caratteri piu' i separatori
MAX_PREFIX_SUBWORDS = 256           # tetto al prefisso (schema + etichette) davanti al testo di ogni finestra
SCHEMA_OVERHEAD_SUBWORDS = 16       # «( [P] entities ( ... ) ) [SEP_TEXT]» e un «[E]» per etichetta gia' contato a parte

# Categorie predefinite ad alta precisione di GLiNER2-PII mappate su detect.CATEGORY_MAP (esclusa 'organization'
# generica che sui testi normativi italiani tocca riferimenti a leggi/enti pubblici).
DEFAULT_LABELS = (
    "person", "full_name", "date_of_birth", "sensitive_date",
    "email", "phone_number", "address", "street_address", "city", "postal_code",
    "government_id", "national_id_number", "passport_number", "drivers_license_number",
    "license_number", "tax_id", "tax_number",
    "iban", "bank_account", "account_number", "payment_card", "card_number", "card_cvv",
    "ip_address", "password", "secret", "api_key", "access_token",
    "medical_condition", "medication", "license_plate",
)

REASON_BRACKETS = "contiene parentesi quadre (riservate ai marcatori del modello)"
REASON_LONG = f"piu' lunga di {MAX_LABEL_CHARS} caratteri"
REASON_SHORT = "troppo corta (minimo 2 caratteri)"
REASON_DUPLICATE = "doppione di un'altra etichetta"
REASON_DEFAULT = "uguale a una categoria predefinita (dato gia' protetto)"
REASON_TOO_MANY = f"oltre il massimo di {MAX_LABELS} categorie"
REASON_PREFIX = "non c'e' piu' spazio: le categorie personalizzate insieme sono troppo lunghe per il modello"


def _key(label):
    """Chiave di confronto: maiuscole, spazi, trattini e trattini bassi non distinguono due etichette."""
    return re.sub(r"[\s_\-]+", " ", str(label)).strip().casefold()


_DEFAULT_KEYS = frozenset(_key(l) for l in DEFAULT_LABELS)


def split(raw):
    """Etichette cosi' come le ha scritte l'utente (separate da virgola, punto e virgola o a capo), ripulite."""
    if not raw:
        return []
    if isinstance(raw, (list, tuple)):
        parts = [str(p) for p in raw]
    else:
        parts = re.split(r"[,;\r\n]+", str(raw))
    out = []
    for p in parts:
        p = re.sub(r"[\x00-\x1f\x7f]", " ", p)
        p = re.sub(r"\s+", " ", p).strip()
        if p:
            out.append(p)
    return out


def estimate_subwords(label):
    """Subword di un'etichetta, stimati per eccesso senza tokenizer: uno per simbolo, cifra o lettera non ASCII, uno
    ogni tre lettere ASCII di una parola (misure del turno 39: 14 subword veri per 60 lettere in italiano, 54 per 60
    simboli e cifre). E' LA regola del tetto, la stessa nel server e nel motore: cosi' cio' che la Dashboard accetta
    e' esattamente cio' che il modello riceve. Il motore controlla comunque il prefisso reale e, se superasse il
    tetto, rifiuta il testo con un errore esplicito invece di togliere etichette in silenzio."""
    n = 0
    for run in re.findall(r"[A-Za-z]+|.", str(label), re.DOTALL):
        if run.isspace():
            continue
        n += (len(run) + 2) // 3 if run[0].isascii() and run[0].isalpha() else 1
    return max(1, n)

def validate(raw):
    """(accettate, scartate): `accettate` e' la lista pulita da dare al modello, `scartate` e' una lista di
    (etichetta, motivo)."""
    accepted, rejected, seen = [], [], set()
    budget = MAX_PREFIX_SUBWORDS - SCHEMA_OVERHEAD_SUBWORDS
    for label in split(raw):
        k = _key(label)
        if "[" in label or "]" in label:
            rejected.append((label[:80], REASON_BRACKETS))
        elif len(label) > MAX_LABEL_CHARS:
            rejected.append((label[:80], REASON_LONG))
        elif len(label) < 2:
            rejected.append((label, REASON_SHORT))
        elif k in seen:
            rejected.append((label, REASON_DUPLICATE))
        elif k in _DEFAULT_KEYS:
            rejected.append((label, REASON_DEFAULT))
        elif len(accepted) >= MAX_LABELS:
            rejected.append((label, REASON_TOO_MANY))
        else:
            cost = estimate_subwords(label) + 1             # + il marcatore «[E]» che precede ogni etichetta
            if cost > budget:
                rejected.append((label, REASON_PREFIX))
                continue
            budget -= cost
            seen.add(k)
            accepted.append(label)
    return accepted, rejected


def parse(raw):
    """Solo le etichette accettate (per il motore)."""
    return validate(raw)[0]


def normalize(raw):
    """Testo da salvare in config.json: le etichette accettate, separate da virgola."""
    return ", ".join(validate(raw)[0])
