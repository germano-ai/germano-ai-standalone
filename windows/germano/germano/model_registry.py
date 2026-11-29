"""Schede dei modelli di Germano (2.00): un'unica tabella da cui derivano i controlli all'avvio del motore, lo stato
mostrato nella Dashboard, il bilancio della memoria e i manifesti `germano.json` (build/genera_manifesti.py).

Politica UNIFORME quando un modello non c'e', non si carica o non corrisponde al proprio manifesto:
- "blocca"          la funzione e' attiva nelle impostazioni ma il modello non e' utilizzabile: il documento NON viene
                    elaborato (errore dichiarato). Vale per i tre modelli del testo, l'OCR primario, volti, firme, targhe.
- "dichiara"        secondo motore di un ensemble (OCR, audio): l'ensemble ridotto viene dichiarato nello stato, nella
                    Dashboard e nel registro del documento; con «ensemble_strict» (sempre nel profilo PA) e' un errore.
- "resta-oscurato"  Sistema 2: senza il modello ogni caso dubbio resta oscurato (mai un rilascio per mancanza).
In nessun caso un documento esce «elaborato» senza il controllo che le impostazioni promettono.

Un file che non ha la dimensione scritta nel manifesto (download interrotto, disco rovinato, sostituzione) rende il
modello NON utilizzabile: se la funzione e' attiva il motore non parte e lo dice. L'impronta SHA-256 completa si
controlla su richiesta (`python -B -m germano.model_registry --verifica`, lo fanno anche i costruttori dei pacchetti),
perche' rileggere 3 GB a ogni avvio costerebbe decine di secondi.

Memoria: "sempre" = caricato all'avvio del motore; "su richiesta" = caricato al primo uso e scaricato dopo un periodo
di inattivita'; "processo" = vive in un processo separato che si ferma da solo. `ram_mb` e' la memoria residente
misurata su Windows x64 (turno 40) o, dove indicato nel manifesto, stimata.
"""
import fnmatch
import hashlib
import os

from . import common

MANIFEST = "germano.json"
BLOCK, DECLARE, STAY_REDACTED = "blocca", "dichiara", "resta-oscurato"
ALWAYS, ON_DEMAND, PROCESS = "sempre", "su richiesta", "processo"


def _card(id, task, name, source, license, runtime, required, policy, memory, ram_mb, use, setting=None, when=None,
          idle_s=0, **extra):
    d = {"id": id, "folder": id, "task": task, "name": name, "source": source, "license": license, "runtime": runtime,
         "required": tuple(required), "policy": policy, "memory": memory, "ram_mb": int(ram_mb), "use": use,
         "setting": setting, "when": when, "idle_s": int(idle_s)}
    d.update(extra)
    return d


# `setting`: chiave booleana che attiva la funzione; `when`: (chiave, valori) per le scelte a elenco.
CARDS = (
    _card("privacy-filter", "testo", "OpenAI Privacy Filter 1.5B (ONNX Q4)",
          "https://huggingface.co/openai/privacy-filter", "Apache-2.0", "ONNX Runtime + tokenizers",
          ("onnx/model_q4.onnx", "onnx/model_q4.onnx_data", "tokenizer.json"), BLOCK, ALWAYS, 650,
          "Ensemble del testo: dati personali in 8 famiglie", setting="enable_model_velvet"),
    _card("italian-ner-xxl", "testo", "Italian_NER_XXL_v2 (ONNX)",
          "https://huggingface.co/DeepMount00/Italian_NER_XXL_v2", "Apache-2.0", "ONNX Runtime + tokenizers",
          ("onnx/model.onnx", "tokenizer.json", "id2tag.json"), BLOCK, ALWAYS, 440,
          "Ensemble del testo: 58 categorie italiane (anagrafiche, sanitarie, giudiziarie, catastali)",
          setting="enable_model_italian_ner"),
    _card("gliner2-pii", "testo", "GLiNER2-PII multilingue (ONNX)",
          "https://huggingface.co/fastino/gliner2-privacy-filter-PII-multi (pesi del 10/05/2026), esportazione ONNX "
          "https://huggingface.co/yethdev/gliner2-pii-onnx", "Apache-2.0", "ONNX Runtime + tokenizers",
          ("model.quantized.onnx", "tokenizer.json"), BLOCK, ALWAYS, 840,
          "Ensemble del testo: 31 categorie e categorie personalizzate dell'utente", setting="enable_model_gliner2"),
    _card("rapidocr-ppocrv5", "ocr", "PP-OCRv5 Mobile Latin (ONNX)",
          "https://github.com/RapidAI/RapidOCR v3.10.0 (modelli PP-OCRv5 di PaddleOCR)", "Apache-2.0",
          "RapidOCR + ONNX Runtime",
          ("ch_PP-OCRv5_det_mobile.onnx", "ch_ppocr_mobile_v2.0_cls_mobile.onnx", "latin_PP-OCRv5_rec_mobile.onnx"),
          BLOCK, ALWAYS, 160, "OCR primario delle immagini e delle pagine scansionate", setting="enable_ocr"),
    _card("rapidocr-ppocrv6", "ocr", "PP-OCRv6 small + riconoscitore medium (ONNX)",
          "https://github.com/RapidAI/RapidOCR v3.10.0 (modelli PP-OCRv6 di PaddleOCR)", "Apache-2.0",
          "RapidOCR + ONNX Runtime", ("PP-OCRv6_det_small.onnx", "PP-OCRv6_rec_small.onnx", "PP-OCRv6_rec_medium.onnx"),
          DECLARE, ALWAYS, 330, "Secondo lettore dell'ensemble OCR e verifica dei codici (CF, IBAN, targhe)",
          setting="enable_ocr", when=("ocr_mode", ("ensemble", "secondario"))),
    _card("face-detection", "visione", "YuNet (2023mar)",
          "https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet", "MIT", "OpenCV FaceDetectorYN",
          ("face_detection_yunet_2023mar.onnx",), BLOCK, ALWAYS, 10, "Volti nelle immagini e nelle scansioni",
          setting="enable_faces"),
    _card("signature-detection", "visione", "Conditional-DETR-50 + RF-DETR (firme)",
          "https://huggingface.co/tech4humans/conditional-detr-50-signature-detector (esportato in ONNX dai pesi "
          "ufficiali) + https://huggingface.co/bluecopa/rf-detr-stamp-signature-detector (ONNX: "
          "https://huggingface.co/Nurtugang/rf-detr-stamp-signature-detector-onnx)", "Apache-2.0", "ONNX Runtime",
          ("conditional-detr-50-signature.onnx", "rf-detr-stamp-signature.onnx"), BLOCK, ON_DEMAND, 520,
          "Firme autografe: due rilevatori indipendenti in unione", setting="enable_signatures", idle_s=600),
    _card("plate-detection", "visione", "YOLOv9 s-608 + t-384 (targhe)",
          "https://github.com/ankandrew/open-image-models (release «assets»)", "MIT", "ONNX Runtime",
          ("yolo-v9-s-608-license-plates-end2end.onnx", "yolo-v9-t-384-license-plates-end2end.onnx"), BLOCK,
          ON_DEMAND, 150, "Targhe nelle fotografie: due rilevatori a scale diverse in unione",
          setting="enable_plate_vision", idle_s=600),
    # 2.00: Q6_K al posto di Q8_0, insieme a llama.cpp b12780 (build/scarica_dipendenze.py LLAMA_TAG). I due vanno
    # cambiati solo ripetendo la misura sull'insieme di calibrazione: la quantizzazione e la build spostano P(NO).
    _card("qwen3.5-0.8b", "sistema2", "Qwen3.5-0.8B (GGUF Q6_K)",
          "https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF (modello: https://huggingface.co/Qwen/Qwen3.5-0.8B)",
          "Apache-2.0", "llama.cpp (llama-server, solo 127.0.0.1)", ("*.gguf",), STAY_REDACTED, PROCESS, 850,
          "Sistema 2: decide nel contesto i casi dubbi del Sistema 1", setting="enable_system2", idle_s=600,
          quantization="Q6_K", base_model="https://huggingface.co/Qwen/Qwen3.5-0.8B", llama_cpp="b12780",
          selection="Scelto il 2026-11-28 sull'insieme di calibrazione da 682 casi etichettati (357 dati personali veri, "
                    "325 falsi positivi contestuali, 13 famiglie di domande) con llama.cpp b12780, una domanda alla "
                    "volta e senza cache dei prompt (la configurazione del programma): 0 dati veri rilasciati su 357 "
                    "alle soglie 0,90 (profilo PA) e 0,80 (PD); P(NO) massima su un dato vero 0,723 (margine 0,177 su "
                    "PA e 0,077 su PD); AUC 0,898; 13 falsi positivi su 325 rilasciati con PD; 611 ms a domanda su 4 "
                    "core del 2013; picco di memoria del server 849 MiB. Una domanda alla volta il risultato e' "
                    "ripetibile (scarto 0,0000 su 40 domande in ordini diversi); con due domande in parallelo, come "
                    "fino alla 1.10, la stessa domanda si spostava fino a 0,08. Q8_0 con la stessa build (due domande "
                    "in parallelo): 0 rilasci, margine 0,182, AUC 0,888, 165 MiB in piu'. Scartati: Granite 4.0 350M "
                    "e H 350M (AUC 0,64 e 0,53: non distinguono i falsi positivi dai dati veri), EuroLLM-1.7B (non "
                    "risponde SI/NO: 682 casi non decisi), Qwen3.5-2B Q4_K_M (2026-11-10: rilascia dati veri). Qwen 4 "
                    "piccolo a pesi aperti: non pubblicato al 2026-11-28."),
    _card("parakeet-tdt-0.6b-v3", "audio", "NVIDIA Parakeet TDT 0.6B v3 (ONNX INT8)",
          "https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3, ONNX https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx",
          "CC-BY-4.0", "onnx-asr + ONNX Runtime",
          ("encoder-model.int8.onnx", "decoder_joint-model.int8.onnx", "vocab.txt", "config.json"), DECLARE, PROCESS,
          900, "Trascrizione del parlato (primo motore dell'ensemble audio)",
          when=("speech_engine", ("ensemble", "parakeet"))),
    _card("whisper-small", "audio", "Whisper small (CTranslate2 INT8)",
          "https://huggingface.co/openai/whisper-small", "MIT (codice e pesi di OpenAI Whisper); scheda Hugging Face: Apache-2.0",
          "faster-whisper (CTranslate2)", ("model.bin", "tokenizer.json", "config.json"), DECLARE, PROCESS, 520,
          "Trascrizione del parlato (secondo motore dell'ensemble audio)",
          when=("speech_engine", ("ensemble", "whisper"))),
    # OPZIONALE (non incluso nei pacchetti): se la cartella esiste, la trascrizione la usa al posto di Whisper small
    # (speech.locate_model prende la prima cartella «whisper*»). Misura del turno 40 su 10 registrazioni italiane con
    # dati dettati: in ensemble con Parakeet trova 77 dati su 86 contro 69 (telefonate a 8 kHz: 29/35 contro 21/35),
    # in 2,4 volte il tempo (circa la durata dell'audio su una CPU a 4 core del 2013) e con 590 MB di memoria in piu'.
    _card("whisper-large-v3-turbo", "audio", "Whisper large-v3-turbo (CTranslate2 INT8), opzionale",
          "https://huggingface.co/openai/whisper-large-v3-turbo, conversione CTranslate2 INT8 "
          "https://huggingface.co/Zoont/faster-whisper-large-v3-turbo-int8-ct2", "MIT", "faster-whisper (CTranslate2)",
          ("model.bin", "tokenizer.json", "config.json"), DECLARE, PROCESS, 920,
          "Trascrizione del parlato ad alta accuratezza: sostituisce Whisper small se installato",
          when=("speech_engine", ("ensemble", "whisper")), optional=True),
)
CARDS_BY_ID = {c["id"]: c for c in CARDS}


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def model_files(folder):
    """Tutti i file della cartella di un modello (percorsi relativi con /), manifesto escluso."""
    out = []
    for root, _dirs, files in os.walk(folder):
        for name in files:
            rel = os.path.relpath(os.path.join(root, name), folder).replace("\\", "/")
            if rel != MANIFEST:
                out.append(rel)
    return sorted(out)


def installed(card, models_dir=None):
    """La cartella del modello esiste (i modelli opzionali possono mancare: non e' un errore)."""
    return os.path.isdir(os.path.join(models_dir or common.MODELS_DIR, card["folder"]))


def active_cards(models_dir=None):
    """Schede dei modelli da considerare: tutte quelle obbligatorie e le opzionali installate."""
    return [c for c in CARDS if not c.get("optional") or installed(c, models_dir)]


def enabled(card, settings):
    """La funzione servita da questo modello e' attiva con queste impostazioni?"""
    settings = settings or {}
    if card.get("setting") and not bool(settings.get(card["setting"], True)):
        return False
    when = card.get("when")
    if when and str(settings.get(when[0], when[1][0])) not in when[1]:
        return False
    return True


def check(card, models_dir=None, deep=False):
    """Stato di un modello: {"present", "missing", "manifest", "altered", "unlisted", "ok"}.
    present: i file richiesti ci sono; manifest: germano.json con l'elenco dei file; altered: file elencati nel
    manifesto che mancano o hanno un'altra dimensione (con deep=True anche un'altra impronta SHA-256)."""
    folder = os.path.join(models_dir or common.MODELS_DIR, card["folder"])
    files = model_files(folder) if os.path.isdir(folder) else []
    missing = [pat for pat in card["required"] if not any(fnmatch.fnmatch(f, pat) for f in files)]
    doc = common.read_json(os.path.join(folder, MANIFEST), None) if files else None
    listed = doc.get("files") if isinstance(doc, dict) and isinstance(doc.get("files"), dict) else None
    altered = []
    if listed:
        for rel, meta in listed.items():
            path = os.path.join(folder, rel.replace("/", os.sep))
            try:
                if os.path.getsize(path) != int((meta or {}).get("size", -1)):
                    altered.append(rel)
                elif deep and sha256_file(path) != str((meta or {}).get("sha256") or "").lower():
                    altered.append(rel)
            except OSError:
                altered.append(rel)
    unlisted = [f for f in files if listed is not None and f not in listed]
    return {"id": card["id"], "present": not missing, "missing": missing, "manifest": listed is not None,
            "altered": altered, "unlisted": unlisted, "ok": not missing and not altered}


def status(models_dir=None, settings=None, deep=False):
    """Una riga per modello: scheda (campi utili alla Dashboard) + esito del controllo + funzione attiva o no."""
    out = []
    for card in active_cards(models_dir):
        row = {k: card[k] for k in ("id", "task", "name", "license", "policy", "memory", "ram_mb", "use")}
        row["optional"] = bool(card.get("optional"))
        row.update(check(card, models_dir, deep))
        row["enabled"] = enabled(card, settings)
        out.append(row)
    return out


def blocking_problems(models_dir=None, settings=None):
    """Messaggi sui modelli ATTIVI che non corrispondono al proprio manifesto (file con un'altra dimensione o spariti
    dopo la generazione del manifesto). Un modello cosi' non viene usato: il motore non parte finche' non e' ripristinato
    o la funzione non e' disattivata. I file semplicemente assenti sono gia' gestiti dai caricatori, modello per modello."""
    if os.environ.get("GERMANO_SKIP_MANIFEST"):
        return []
    out = []
    for card in active_cards(models_dir):
        if not enabled(card, settings):
            continue
        st = check(card, models_dir)
        if st["manifest"] and st["altered"]:
            out.append(f"{card['name']} ({card['folder']}): {', '.join(st['altered'][:4])} non corrisponde al manifesto "
                       f"{MANIFEST} (file incompleto, rovinato o sostituito)")
    return out


def budget(settings=None, ram_gb=None):
    """Bilancio della memoria per le funzioni attive: {"sempre_mb", "su_richiesta_mb", "processi_mb", "picco_mb",
    "ram_mb", "ok", "nota"}. Il picco somma tutto: e' il caso di un documento scansionato con firme e targhe mentre il
    Sistema 2 e la trascrizione sono in memoria. «ok» = il picco sta nel 75% della memoria del computer."""
    tot = {ALWAYS: 0, ON_DEMAND: 0, PROCESS: 0}
    turbo = any(c.get("optional") and c["id"].startswith("whisper") for c in active_cards())
    for card in active_cards():
        if card["id"] == "whisper-small" and turbo:
            continue                                  # sostituito dal modello opzionale installato
        if enabled(card, settings):
            tot[card["memory"]] += card["ram_mb"]
    peak = sum(tot.values())
    res = {"sempre_mb": tot[ALWAYS], "su_richiesta_mb": tot[ON_DEMAND], "processi_mb": tot[PROCESS], "picco_mb": peak,
           "ram_mb": None, "ok": True, "nota": ""}
    if ram_gb:
        res["ram_mb"] = int(float(ram_gb) * 1024)
        res["ok"] = peak <= res["ram_mb"] * 0.75
        if not res["ok"]:
            res["nota"] = (f"I modelli attivi possono occupare fino a {peak} MB su {res['ram_mb']} MB di memoria: con "
                           "documenti scansionati, audio e Sistema 2 insieme il computer puo' rallentare molto. I modelli "
                           "di firme, targhe, audio e Sistema 2 entrano in memoria solo quando servono e ne escono da soli.")
    return res


def build_manifest(card, models_dir=None, old=None):
    """Manifesto germano.json di un modello: scheda + dimensione e impronta SHA-256 di OGNI file della cartella. I campi
    aggiuntivi di un manifesto precedente (note di selezione e di verifica, file originali) vengono conservati."""
    folder = os.path.join(models_dir or common.MODELS_DIR, card["folder"])
    doc = {k: v for k, v in (old or {}).items() if k not in ("files", "sha256", "sha256_data", "sha256_encoder", "size", "file")}
    doc.update({"id": card["id"], "name": card["name"], "source": card["source"], "license": card["license"],
                "runtime": card["runtime"], "use": card["use"], "policy": card["policy"], "memory": card["memory"],
                "ram_mb": card["ram_mb"]})
    for key in ("quantization", "base_model", "llama_cpp", "selection"):   # dichiarati nella scheda: la scheda fa fede
        if card.get(key) is not None:
            doc[key] = card[key]
    doc["files"] = {}
    for rel in model_files(folder):
        path = os.path.join(folder, rel.replace("/", os.sep))
        doc["files"][rel] = {"size": os.path.getsize(path), "sha256": sha256_file(path)}
    # chiavi lette dal codice delle versioni precedenti (speech.py, system2_resolver.py): file principale e impronta
    main = next((f for pat in card["required"] for f in doc["files"] if fnmatch.fnmatch(f, pat)), None)
    if main:
        doc["file"] = main
        doc["size"] = doc["files"][main]["size"]
        doc["sha256"] = doc["files"][main]["sha256"]
    return doc


def main(argv=None):
    import json
    import sys
    argv = sys.argv[1:] if argv is None else argv
    deep = "--verifica" in argv
    rows = status(deep=deep)
    bad = 0
    for r in rows:
        state = "OK" if r["ok"] and r["manifest"] else ("SENZA MANIFESTO" if r["ok"] else "NON UTILIZZABILE")
        bad += state != "OK"
        print(f"{r['id']:24} {state:17} {r['license'][:24]:24} {r['policy']:14} {r['memory']:12} {r['ram_mb']:5} MB"
              + (f"  mancanti: {r['missing']}" if r["missing"] else "") + (f"  alterati: {r['altered']}" if r["altered"] else ""))
    if "--json" in argv:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    print(("Impronte SHA-256 verificate. " if deep else "Controllo rapido (presenza e dimensioni). ")
          + ("Tutti i modelli corrispondono ai manifesti." if not bad else f"{bad} modelli da sistemare."))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
