# -*- coding: utf-8 -*-
"""Sincronizza gli alberi dei sorgenti (Germano AI 2.00, rilievo BLD-01). Sta dentro il progetto: chi clona il
repository puo' riprodurre l'allineamento senza strumenti esterni.

Riferimento: sorgenti/windows. In ordine:
1. specchi suite -> client nell'albero Windows (elenco MIRRORS di coerenza_sorgenti.py: il file della suite fa fede) e
   copie gemelle dentro la stessa edizione (TWINS, es. templates/guide.html -> GUIDA_OFFLINE.html);
2. file comuni di ogni edizione da Windows a Linux e a macOS (i file propri di ciascun sistema non si toccano);
3. controllo finale con lo stesso cancello usato dai costruttori dei pacchetti.

  python -B sincronizza_alberi.py [cartella della release] [--controlla] [--pulisci]

--controlla  non copia nulla: elenca che cosa cambierebbe (codice di uscita 1 se c'e' qualcosa da fare)
--pulisci    elimina da Linux e macOS i file comuni che nel riferimento Windows non esistono piu' (senza questa
             opzione vengono solo segnalati), le cartelle __pycache__ di tutti gli alberi e i file che il programma
             scrive mentre e' in esecuzione (RUNTIME_FILES di coerenza_sorgenti.py), rimasti dopo un avvio dai sorgenti
"""
import os
import shutil
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import coerenza_sorgenti as cs  # noqa: E402


def _same(a, b):
    return os.path.isfile(a) and os.path.isfile(b) and cs._digest(a) == cs._digest(b)


def _copy(src, dst, dry, done, label):
    if _same(src, dst):
        return
    done.append(label)
    print(f"  {'da copiare' if dry else 'copiato'}: {label}")
    if not dry:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    dry, clean = "--controlla" in argv, "--pulisci" in argv
    paths = [a for a in argv if not a.startswith("--")]
    release = os.path.abspath(paths[0] if paths else os.path.join(HERE, "..", "..", "..", ".."))
    done, warnings = [], []
    print("1. specchi suite -> client e copie gemelle (albero Windows)")
    for label, ref, copy in cs.mirror_pairs(release, "windows"):
        if not os.path.isfile(ref):
            warnings.append(f"manca il file di riferimento di {label}")
            continue
        _copy(ref, copy, dry, done, label)
    print("2. file comuni da Windows a Linux e macOS")
    for edition in cs.EDITIONS:
        common = cs.common_files(release, edition)
        for system in ("linux", "macos"):
            missing, different, extra = cs.compare(release, edition, system)
            target = os.path.join(release, "sorgenti", system, edition)
            for rel in missing + different:
                _copy(common[rel], os.path.join(target, *rel.split("/")), dry, done, f"{system}/{edition}/{rel}")
            for rel in extra:
                path = os.path.join(target, *rel.split("/"))
                if clean and not dry:
                    os.remove(path)
                    done.append(f"tolto {system}/{edition}/{rel}")
                    print(f"  tolto: {system}/{edition}/{rel} (non esiste piu' in windows/{edition})")
                else:
                    warnings.append(f"{system}/{edition}/{rel} non esiste in windows/{edition} (usa --pulisci per toglierlo)")
    # file scritti dal programma in esecuzione (es. avvio_riuscito.json dopo un avvio dai sorgenti): non sono sorgenti
    for path in cs.runtime_leftovers(release):
        rel = os.path.relpath(path, os.path.join(release, "sorgenti")).replace(os.sep, "/")
        if clean and not dry:
            os.remove(path)
            done.append(f"tolto {rel}")
            print(f"  tolto: {rel} (scritto dal programma in esecuzione, non e' un sorgente)")
        else:
            warnings.append(f"{rel} e' un file scritto dal programma in esecuzione (usa --pulisci per toglierlo)")
    if clean and not dry:
        removed = 0
        for root, dirs, _files in os.walk(os.path.join(release, "sorgenti")):
            for d in list(dirs):
                if d == "__pycache__":
                    shutil.rmtree(os.path.join(root, d), ignore_errors=True)
                    dirs.remove(d)
                    removed += 1
        for root, dirs, files in os.walk(os.path.join(release, "sorgenti"), topdown=False):
            if not dirs and not files and os.path.basename(root) not in ("sorgenti",):
                try:
                    os.rmdir(root)                      # cartelle rimaste vuote dopo la pulizia
                except OSError:
                    pass
        if removed:
            print(f"  tolte {removed} cartelle __pycache__")
    for w in warnings:
        print("  ATTENZIONE:", w)
    print(f"\n{'Da fare' if dry else 'Fatto'}: {len(done)} file.")
    if dry:
        return 1 if done or warnings else 0
    print("3. controllo finale")
    sys.argv[1:] = [release]
    return cs.main()


if __name__ == "__main__":
    sys.exit(main())
