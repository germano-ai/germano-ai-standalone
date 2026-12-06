# -*- coding: utf-8 -*-
"""Cancello comune ai costruttori dei pacchetti (Germano AI 2.00): .exe, .deb e .pkg applicano le STESSE regole.

Fino alla 1.10 ogni costruttore aveva il proprio elenco di «file che devono esserci», scritto a mano e diverso dagli
altri due; solo quello di Windows controllava i manifesti dei modelli e l'assenza delle librerie tolte. Qui le regole
stanno una volta sola e valgono per tutti e sei i pacchetti:

1. PROGRAMMA. Ogni file comune dell'edizione (il riferimento e' sorgenti/windows/<edizione>, lo stesso di
   coerenza_sorgenti.py) deve essere nel pacchetto. In piu' devono esistere nei sorgenti - e quindi nel pacchetto - i
   moduli nati con la 2.00 (NEW_MODULES) e tutti quelli di germano/web/: l'elenco ORDER di germano/web/__init__.py piu'
   __init__ e security. Un modulo di germano/web/ presente ma non elencato, o elencato ma assente, ferma la costruzione.
2. MODELLI (solo suite). Ogni scheda non opzionale di germano/model_registry.py deve avere nel pacchetto il manifesto
   germano.json e TUTTI i file che il manifesto elenca; una cartella di modello senza scheda ferma la costruzione.
3. LIBRERIE TOLTE. Nessun file di PyTorch, transformers, EasyOCR, SciPy e delle loro dipendenze (FORBIDDEN_LIBS).
4. NIENTE CACHE. Nessuna cartella __pycache__ e nessun file .pyc/.pyo.
5. NIENTE RESIDUI DI ESECUZIONE. Nessun file che il programma scrive mentre lavora (RUNTIME_FILES di
   coerenza_sorgenti.py, es. avvio_riuscito.json): un server avviato dai sorgenti prima della costruzione non deve
   lasciare traccia nei pacchetti.

Uso nei costruttori:  cancello_pacchetto.check(nomi_nel_pacchetto, RELEASE, edizione, prefisso_programma, prefisso_modelli)
Da riga di comando (controllo dei soli sorgenti e modelli, senza costruire nulla):
  python -B cancello_pacchetto.py [cartella della release]
"""
import ast
import json
import os
import re
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import coerenza_sorgenti  # noqa: E402

SUITE, CLIENT = "germano", "germano-client"
# Moduli nati con la 2.00 (suite): senza uno di questi il programma non parte o perde una protezione.
NEW_MODULES = ("germano/custom_labels.py", "germano/secretbox.py", "germano/session_log.py", "germano/ed25519.py",
               "germano/update_keys.py", "germano/model_registry.py", "germano/addons_manager.py")
SUITE_ENTRY = ("server.py", "daemon.py", "germano_desktop.py", "VERSION", "config.json", "germano/__init__.py",
               "germano/engine.py", "germano/engine_onnx.py", "germano/system2_resolver.py", "germano/speech.py",
               "germano/speech_worker.py", "germano/formats/audio.py", "germano/formats/archive.py",
               "templates/index.html", "templates/guide.html", "static/script.js", "GUIDA_OFFLINE.html",
               "static/assistant.js", "static/assistant.css",
               "addons/chrome-extension/manifest.json", "addons/office/manifest-word.xml",
               "addons/office/manifest-excel.xml", "addons/office/manifest-powerpoint.xml",
               "addons/office/taskpane.html")
CLIENT_REQUIRED = ("germano_desktop.py", "client.py", "client_ui.py", "client_updater.py", "discovery.py", "ai_detect.py",
                   "ed25519.py", "update_keys.py", "addons_manager.py", "VERSION", "GUIDA_OFFLINE.html",
                   "remote/remote.html", "remote/assistant.js", "remote/assistant.css",
                   "addons/chrome-extension/manifest.json", "addons/office/manifest-word.xml",
                   "addons/office/manifest-excel.xml", "addons/office/manifest-powerpoint.xml",
                   "addons/office/taskpane.html")
WEB_EXTRA = ("__init__", "security")       # moduli di germano/web/ che non sono gruppi di rotte (non stanno in ORDER)
# Librerie tolte con la 2.00: il nome della cartella in site-packages (o della wheel, con «_» al posto di «-»).
FORBIDDEN_LIBS = ("torch", "torchvision", "torchaudio", "torchgen", "functorch", "transformers", "easyocr",
                  "safetensors", "scipy", "skimage", "scikit_image")
FORBIDDEN_RE = re.compile(r"(?:^|/)site-packages/(" + "|".join(FORBIDDEN_LIBS) + r")(?:/|\.libs/|-[^/]+\.(?:dist|egg)-info/)",
                          re.I)
CACHE_RE = re.compile(r"(?:^|/)__pycache__(?:/|$)|\.py[co]$")


def web_modules(program_dir):
    """germano/web/<modulo>.py richiesti: ORDER di germano/web/__init__.py (letto dal sorgente) + WEB_EXTRA. Ferma la
    costruzione se la cartella contiene un modulo non elencato o se ne manca uno elencato."""
    folder = os.path.join(program_dir, "germano", "web")
    init = os.path.join(folder, "__init__.py")
    if not os.path.isfile(init):
        raise SystemExit(f"ERRORE: manca {init}: dalla 2.00 il codice del server sta in germano/web/.")
    order = None
    for node in ast.parse(open(init, encoding="utf-8").read()).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "ORDER" for t in node.targets):
            order = tuple(ast.literal_eval(node.value))
    if not order:
        raise SystemExit(f"ERRORE: elenco ORDER non trovato in {init}.")
    expected = sorted(WEB_EXTRA + order)
    found = sorted(f[:-3] for f in os.listdir(folder) if f.endswith(".py"))
    if expected != found:
        raise SystemExit("ERRORE: germano/web/ non corrisponde a ORDER: mancano "
                         f"{sorted(set(expected) - set(found))}, in piu' {sorted(set(found) - set(expected))}.")
    return [f"germano/web/{name}.py" for name in expected]


def source_requirements(release, edition):
    """File che devono esistere per nome nei sorgenti di riferimento dell'edizione (percorsi relativi)."""
    base = os.path.join(release, "sorgenti", "windows", edition)
    required = list(SUITE_ENTRY + NEW_MODULES) + web_modules(base) if edition == SUITE else list(CLIENT_REQUIRED)
    missing = [r for r in required if not os.path.isfile(os.path.join(base, *r.split("/")))]
    if missing:
        raise SystemExit(f"ERRORE: nei sorgenti windows/{edition} mancano file obbligatori della 2.00: {missing}")
    return required


def program_files(release, edition):
    """Tutti i file del programma che il pacchetto deve contenere: i file comuni dell'edizione e quelli richiesti
    per nome (percorsi relativi alla cartella del programma, con «/»)."""
    return sorted(set(coerenza_sorgenti.common_files(release, edition)) | set(source_requirements(release, edition)))


def model_files(release):
    """Per ogni scheda non opzionale del registro: <cartella>/germano.json e ogni file elencato nel manifesto."""
    program = os.path.join(release, "sorgenti", "windows", SUITE)
    if program not in sys.path:
        sys.path.insert(0, program)
    from germano import model_registry
    models = os.path.join(release, "modelli")
    out, problems = [], []
    for card in model_registry.CARDS:
        folder = os.path.join(models, card["folder"])
        if not os.path.isdir(folder):
            if not card.get("optional"):
                problems.append(f"{card['folder']}: cartella assente")
            continue
        manifest = os.path.join(folder, model_registry.MANIFEST)
        try:
            files = json.load(open(manifest, encoding="utf-8")).get("files") or {}
        except (OSError, ValueError):
            files = {}
        if not files:
            problems.append(f"{card['folder']}: manifesto assente o senza elenco dei file (build/genera_manifesti.py)")
            continue
        out.append(f"{card['folder']}/{model_registry.MANIFEST}")
        out += [f"{card['folder']}/{rel}" for rel in sorted(files)]
    known = {c["folder"] for c in model_registry.CARDS}
    problems += [f"{d}: cartella senza scheda in germano/model_registry.py" for d in sorted(os.listdir(models))
                 if os.path.isdir(os.path.join(models, d)) and d not in known]
    if problems:
        raise SystemExit("ERRORE: modelli non pronti per il pacchetto:\n  " + "\n  ".join(problems))
    return out


def forbidden(names):
    """Librerie tolte con la 2.00 trovate fra i nomi del pacchetto (insieme dei nomi delle librerie)."""
    return sorted({m.group(1).lower() for m in map(FORBIDDEN_RE.search, names) if m})


def check(names, release, edition, program_prefix="", models_prefix=None):
    """Controlla l'elenco dei nomi di un pacchetto (percorsi con «/»). `program_prefix`: dove sta il programma nel
    pacchetto (es. «opt/germano/»); `models_prefix`: dove stanno i modelli (solo suite). Solleva SystemExit con
    l'elenco dei problemi; altrimenti restituisce i conteggi per il registro della costruzione."""
    names = set(names)
    problems = []
    program = program_files(release, edition)
    missing = [p for p in program if program_prefix + p not in names]
    if missing:
        problems.append(f"file del programma assenti ({len(missing)}): {missing[:25]}")
    models = []
    if edition == SUITE:
        if models_prefix is None:
            problems.append("prefisso dei modelli non indicato per la suite")
        else:
            models = model_files(release)
            missing = [m for m in models if models_prefix + m not in names]
            if missing:
                problems.append(f"file dei modelli assenti ({len(missing)}): {missing[:25]}")
    banned = forbidden(names)
    if banned:
        problems.append(f"librerie non piu' ammesse nel pacchetto: {banned}")
    cache = sorted(n for n in names if CACHE_RE.search(n))
    if cache:
        problems.append(f"cache di Python nel pacchetto ({len(cache)}): {cache[:10]}")
    leftovers = sorted(n for n in names if n.rsplit("/", 1)[-1].lower() in coerenza_sorgenti.RUNTIME_FILES)
    if leftovers:
        problems.append(f"file scritti dal programma in esecuzione nel pacchetto ({len(leftovers)}): {leftovers[:10]} "
                        "(build/sincronizza_alberi.py --pulisci)")
    if problems:
        raise SystemExit(f"ERRORE: il pacchetto {edition} non supera il cancello della 2.00:\n  " + "\n  ".join(problems))
    web = len([p for p in program if p.startswith("germano/web/")])
    return {"programma": len(program), "germano_web": web, "modelli": len(models)}


def main():
    release = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "..", "..", ".."))
    for edition in (SUITE, CLIENT):
        program = program_files(release, edition)
        web = [p for p in program if p.startswith("germano/web/")]
        print(f"{edition}: {len(program)} file del programma richiesti in ogni pacchetto"
              + (f", di cui {len(web)} di germano/web/ e {len(NEW_MODULES)} moduli nuovi della 2.00" if edition == SUITE else ""))
    models = model_files(release)
    print(f"modelli: {len(models)} file richiesti (manifesti compresi) in {len({m.split('/')[0] for m in models})} cartelle")
    print("librerie che un pacchetto non deve contenere:", ", ".join(FORBIDDEN_LIBS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
