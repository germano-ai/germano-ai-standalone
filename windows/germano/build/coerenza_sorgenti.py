# -*- coding: utf-8 -*-
"""Cancello di coerenza dei sorgenti (turno 26; esteso nella 2.00, rilievo BLD-01).

I sorgenti Windows (sorgenti/windows/<edizione>) sono il riferimento. Due controlli:

1. ALBERI. Linux e macOS devono avere gli STESSI file comuni, byte per byte; differiscono solo i file propri di ciascun
   sistema (script di avvio, icone, Info.plist, finestra dell'applicazione, requirements.txt, costruttori e installer
   di Windows). Nella 0.80 i pacchetti Linux e macOS sono stati costruiti da alberi rimasti a meta' fra 0.70 e 0.80.
2. SPECCHI suite <-> client (2.00). Alcuni file esistono sia nella suite sia nel client leggero e devono restare
   identici (MIRRORS): fino alla 1.10 nessuno lo controllava, quindi una correzione fatta a un solo gemello passava.
   Il riferimento e' il file della SUITE.

I costruttori dei pacchetti (.exe, .deb, .pkg) chiamano verify() e si fermano se qualcosa non e' allineato;
build/sincronizza_alberi.py (stesso elenco, dentro il progetto) rimette tutto a posto.

Uso da riga di comando: python -B coerenza_sorgenti.py [cartella della release]  (controlla alberi e specchi)."""
import hashlib
import os
import sys

EDITIONS = ("germano", "germano-client")
SYSTEMS = ("windows", "linux", "macos")
# File propri di un sistema (non confrontati): nomi esatti e cartelle (prefissi)
PLATFORM_FILES = {
    "windows": {"germano_install.py", "requirements.txt"},
    "linux": {"Germano.desktop", "README_Linux.md", "germano.sh", "germano_window.py", "requirements.txt"},
    "macos": {"LEGGIMI_macOS.md", "germano_window.py", "requirements.txt"},
}
PLATFORM_DIRS = {"windows": ("build/",), "linux": ("icons/",), "macos": ("Germano.app/",)}
IGNORED_DIRS = {"__pycache__", ".git", "cache"}
# File che il programma scrive mentre e' in esecuzione (2.00: conferma dell'avvio e ritorno alla versione precedente).
# Non sono sorgenti: non contano come file comuni, i costruttori non li impacchettano, il cancello dei pacchetti
# rifiuta un pacchetto che li contiene e sincronizza_alberi.py --pulisci li elimina dai tre alberi.
RUNTIME_FILES = frozenset({"avvio_riuscito.json", "aggiornamento_da_confermare.json"})
# Specchi: (file nella suite, file nel client, sistemi in cui la coppia esiste). Il file della suite fa fede.
ALL = SYSTEMS
MIRRORS = (
    ("germano/discovery.py", "discovery.py", ALL),
    ("germano/ai_detect.py", "ai_detect.py", ALL),
    ("germano/ed25519.py", "ed25519.py", ALL),               # 2.00: firma dell'indice degli aggiornamenti
    ("germano/update_keys.py", "update_keys.py", ALL),       # 2.00: chiavi pubbliche degli aggiornamenti
    ("germano/addons_manager.py", "addons_manager.py", ALL), # 2.00: gestione estensione Chrome e plugin Office
    ("germano_desktop.py", "germano_desktop.py", ALL),
    ("germano_install.py", "germano_install.py", ("windows",)),
    ("static/harness.js", "remote/harness.js", ALL),
    ("static/harness.css", "remote/harness.css", ALL),
    ("static/remote.js", "remote/remote.js", ALL),
    ("static/remote.css", "remote/remote.css", ALL),
    ("templates/remote.html", "remote/remote.html", ALL),
    ("static/assistant.js", "remote/assistant.js", ALL),     # 2.00 (turno 42): assistente interattivo «Occhialoni»
    ("static/assistant.css", "remote/assistant.css", ALL),
    ("GUIDA_OFFLINE.html", "GUIDA_OFFLINE.html", ALL),
)
# Cartelle specchio complete suite -> client (ogni file dentro la cartella deve restare identico)
MIRROR_DIRS = (
    ("addons", "addons", ALL),                               # 2.00: estensione Chrome + plugin Word/Excel/PowerPoint
)
# Copie dentro la stessa edizione che devono restare identiche: (edizione, file di riferimento, copia)
TWINS = (("germano", "templates/guide.html", "GUIDA_OFFLINE.html"),)


def _files(base):
    out = {}
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS]
        for f in files:
            if f.endswith((".pyc", ".pyo")) or f.lower() in RUNTIME_FILES:
                continue
            p = os.path.join(root, f)
            out[os.path.relpath(p, base).replace("\\", "/")] = p
    return out


def runtime_leftovers(release):
    """File scritti dal programma in esecuzione rimasti in uno dei tre alberi dei sorgenti (percorsi assoluti)."""
    found = []
    for root, dirs, files in os.walk(os.path.join(release, "sorgenti")):
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS]
        found += [os.path.join(root, f) for f in files if f.lower() in RUNTIME_FILES]
    return sorted(found)


def platform_specific(rel, system):
    return rel in PLATFORM_FILES[system] or rel.startswith(PLATFORM_DIRS[system])


def common_files(release, edition):
    """{percorso relativo: percorso assoluto} dei file comuni, presi dal riferimento Windows."""
    ref = _files(os.path.join(release, "sorgenti", "windows", edition))
    return {rel: p for rel, p in ref.items() if not platform_specific(rel, "windows")}


def _digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def compare(release, edition, system):
    """(mancanti, diversi, in_piu') dell'albero `system` rispetto al riferimento Windows (file comuni)."""
    ref = common_files(release, edition)
    tgt = _files(os.path.join(release, "sorgenti", system, edition))
    missing = sorted(rel for rel in ref if rel not in tgt)
    different = sorted(rel for rel in ref if rel in tgt and _digest(ref[rel]) != _digest(tgt[rel]))
    extra = sorted(rel for rel in tgt if rel not in ref and not platform_specific(rel, system))
    return missing, different, extra


def mirror_pairs(release, system):
    """[(descrizione, file di riferimento, copia)] delle coppie che in `system` devono essere identiche."""
    base = os.path.join(release, "sorgenti", system)
    out = []
    # prima le copie gemelle dentro l'edizione (la guida della suite nasce da templates/guide.html), poi gli specchi
    # verso il client: cosi' chi copia nell'ordine dell'elenco porta al client la guida gia' aggiornata
    for edition, ref_rel, copy_rel in TWINS:
        out.append((f"{edition}/{ref_rel} <-> {edition}/{copy_rel}",
                    os.path.join(base, edition, *ref_rel.split("/")), os.path.join(base, edition, *copy_rel.split("/"))))
    for suite_rel, client_rel, systems in MIRRORS:
        if system in systems:
            out.append((f"germano/{suite_rel} <-> germano-client/{client_rel}",
                        os.path.join(base, "germano", *suite_rel.split("/")),
                        os.path.join(base, "germano-client", *client_rel.split("/"))))
    for suite_dir, client_dir, systems in MIRROR_DIRS:
        if system not in systems:
            continue
        ref_root = os.path.join(base, "germano", *suite_dir.split("/"))
        dst_root = os.path.join(base, "germano-client", *client_dir.split("/"))
        if not os.path.isdir(ref_root):
            out.append((f"germano/{suite_dir} <-> germano-client/{client_dir}", ref_root, dst_root))
            continue
        for rel, full in sorted(_files(ref_root).items()):
            out.append((f"germano/{suite_dir}/{rel} <-> germano-client/{client_dir}/{rel}",
                        full, os.path.join(dst_root, *rel.split("/"))))
    return out


def compare_mirrors(release, system):
    """Coppie specchio non allineate in `system`: [(descrizione, motivo)]."""
    bad = []
    for label, ref, copy in mirror_pairs(release, system):
        if not os.path.isfile(ref):
            bad.append((label, "manca il file di riferimento"))
        elif not os.path.isfile(copy):
            bad.append((label, "manca la copia"))
        elif _digest(ref) != _digest(copy):
            bad.append((label, "contenuto diverso"))
    return bad


def verify(release, edition, system):
    """Da chiamare prima di costruire un pacchetto: solleva SystemExit con l'elenco se l'albero non e' allineato al
    riferimento Windows o se una coppia specchio suite <-> client di quel sistema non e' identica."""
    lines = []
    if system != "windows":
        missing, different, extra = compare(release, edition, system)
        if missing or different or extra:
            lines.append(f"Sorgenti {system}/{edition} NON allineati a windows/{edition} (riferimento):")
            for title, items in (("mancanti", missing), ("diversi", different), ("in piu'", extra)):
                if items:
                    lines.append(f"  {title} ({len(items)}): " + ", ".join(items[:30]) + (" ..." if len(items) > 30 else ""))
    bad = compare_mirrors(release, system)
    if bad:
        lines.append(f"Specchi suite <-> client NON allineati in {system}:")
        lines += [f"  {label}: {why}" for label, why in bad]
    if lines:
        lines.append("Esegui build/sincronizza_alberi.py e ripeti la costruzione.")
        raise SystemExit("\n".join(lines))
    return len(common_files(release, edition))


def main():
    release = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else
                              os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
    ok = True
    for edition in EDITIONS:
        for system in ("linux", "macos"):
            missing, different, extra = compare(release, edition, system)
            n = len(common_files(release, edition))
            status = "allineato" if not (missing or different or extra) else "NON allineato"
            print(f"{system}/{edition}: {status} ({n} file comuni; mancanti {len(missing)}, diversi {len(different)}, "
                  f"in piu' {len(extra)})")
            for title, items in (("mancanti", missing), ("diversi", different), ("in piu'", extra)):
                if items:
                    print(f"   {title}: {', '.join(items)}")
            ok = ok and not (missing or different or extra)
    for system in SYSTEMS:
        pairs = mirror_pairs(release, system)
        bad = compare_mirrors(release, system)
        print(f"{system}: specchi {'allineati' if not bad else 'NON allineati'} ({len(pairs) - len(bad)}/{len(pairs)} coppie identiche)")
        for label, why in bad:
            print(f"   {label}: {why}")
        ok = ok and not bad
    left = runtime_leftovers(release)
    for p in left:
        print(f"   file scritto dal programma in esecuzione, non e' un sorgente: {os.path.relpath(p, release)} "
              "(build/sincronizza_alberi.py --pulisci)")
    ok = ok and not left
    print("ESITO:", "sorgenti coerenti" if ok else "sorgenti NON coerenti (build/sincronizza_alberi.py)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
