"""Parti del server HTTP di Germano (2.00). `server.py`, nella cartella del programma, resta il punto d'ingresso e
riesporta gli stessi nomi di sempre; qui sta il codice, diviso per argomento nello stesso ordine del file unico:

- state.py            applicazione Flask, configurazione, lingua, percorsi aperti alla rete, sessioni, ascolto sulla rete, firewall, modalita' operativa: lo stato condiviso da tutti i gruppi di rotte
- guard.py            controlli su ogni richiesta (host, rete locale, segreto locale, anti-CSRF) e intestazioni di sicurezza
- engine_client.py    avvio, arresto e chiamate al demone del motore
- bp_pages.py         pagine (Dashboard, Remote Control, guida)
- bp_system.py        stato, controllo del motore, assistente di configurazione delle AI
- bp_engine.py        parte Server: AI condivise e motore condiviso con i client della rete
- bp_settings.py      modalita' operativa, impostazioni, registri, Vault, aggiornamenti
- bp_files.py         cartelle di lavoro e file
- bp_rest_legacy.py   API REST delle prime versioni
- protect.py          protezione di prompt e allegati prima dell'invio a un'AI
- bp_auth.py          accesso dalla rete e gestione utenti
- bp_remote.py        Remote Control e Germano Client
- bp_harness.py       Harness AI e Glass Window
- bp_remote_files.py  sanitizzazione manuale di file dal Remote Control e dal client
- bp_integrations.py  Server MCP, UTCP, OpenAPI e API v1
- bp_proxy.py         Proxy API per IDE e agenti
- bp_addons.py        Estensione Chrome (Google Workspace + Web) e plugin Microsoft Office (Word, Excel, PowerPoint)
- runner.py           avvio del server HTTP
- security.py         fiducia locale (segreto di sessione) e tetto alle connessioni: componenti usati da state e runner

Ogni modulo importa tutto dal precedente; `load()` li carica in ordine e poi collega i riferimenti «in avanti»
(funzioni che ne chiamano altre definite in un modulo successivo). Le rotte sono registrate sull'unica `app` di
state.py con gli stessi nomi di prima: la mappa delle rotte e' identica a quella del file unico.
"""
import importlib

ORDER = ('state', 'guard', 'engine_client', 'bp_pages', 'bp_system', 'bp_engine', 'bp_settings', 'bp_files', 'bp_rest_legacy', 'protect', 'bp_auth', 'bp_remote', 'bp_harness', 'bp_remote_files', 'bp_integrations', 'bp_proxy', 'bp_addons', 'runner')
_MODULES = []


def load():
    """Carica i moduli in ordine (una volta) e collega i riferimenti in avanti. Restituisce l'elenco dei moduli."""
    if _MODULES:
        return _MODULES
    mods = [importlib.import_module(f"{__name__}.{name}") for name in ORDER]
    for i, mod in enumerate(mods):
        ns = vars(mod)
        for later in mods[i + 1:]:
            for name, value in vars(later).items():
                if not name.startswith("__") and name not in ns:
                    ns[name] = value
    _MODULES.extend(mods)
    return _MODULES


def exports():
    """Tutti i nomi del server (quelli che `import server` ha sempre offerto)."""
    return {n: v for n, v in vars(load()[-1]).items() if not n.startswith("__")}


def assign(name, value):
    """Assegna un nome in tutti i moduli che lo usano (come un'assegnazione nel file unico di una volta)."""
    for mod in load():
        setattr(mod, name, value)
