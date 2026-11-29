"""Scrive il manifesto germano.json di OGNI modello (Germano AI 2.00, rilievo MOT-18): fonte, licenza verificata,
uso, politica in caso di modello mancante e dimensione + impronta SHA-256 di ogni file della cartella.

  python -B genera_manifesti.py [cartella dei modelli] [--controlla]

La scheda di ogni modello sta in germano/model_registry.py (unica fonte): qui si aggiungono solo le impronte dei file
presenti. I campi aggiuntivi dei manifesti esistenti (note di selezione, verifiche, file originali) restano.
Con --controlla non scrive nulla: esce con codice 1 se un manifesto manca o non corrisponde ai file (lo usano i
costruttori dei pacchetti prima di impacchettare). Una cartella di modello senza scheda e' un errore: ogni modello
distribuito deve avere fonte e licenza dichiarate.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(HERE))

from germano import common, model_registry  # noqa: E402


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    check_only = "--controlla" in argv
    paths = [a for a in argv if not a.startswith("--")]
    models = os.path.abspath(paths[0]) if paths else common.MODELS_DIR
    known = {c["folder"] for c in model_registry.CARDS}
    problems = []
    for name in sorted(os.listdir(models)):
        if os.path.isdir(os.path.join(models, name)) and name not in known:
            problems.append(f"{name}: cartella senza scheda in germano/model_registry.py (fonte e licenza non dichiarate)")
    for card in model_registry.CARDS:
        folder = os.path.join(models, card["folder"])
        target = os.path.join(folder, model_registry.MANIFEST)
        if not os.path.isdir(folder):
            if not card.get("optional"):
                problems.append(f"{card['folder']}: cartella assente")
            continue
        old = common.read_json(target, {}) or {}
        doc = model_registry.build_manifest(card, models, old)
        st = model_registry.check(card, models)
        if st["missing"]:
            problems.append(f"{card['folder']}: file richiesti assenti: {st['missing']}")
        if check_only:
            if old.get("files") != doc["files"] or any(old.get(k) != doc[k] for k in ("source", "license", "name")):
                problems.append(f"{card['folder']}: manifesto assente o non aggiornato")
            continue
        with open(target, "w", encoding="utf-8", newline="\n") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)
            f.write("\n")
        total = sum(v["size"] for v in doc["files"].values())
        print(f"{card['folder']:24} {len(doc['files']):3} file, {total / 2 ** 20:8.1f} MB, licenza {card['license'][:40]}")
    for p in problems:
        print("PROBLEMA:", p)
    print("Manifesti " + ("controllati" if check_only else "scritti") + f": {len(model_registry.CARDS)} modelli, {len(problems)} problemi.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
