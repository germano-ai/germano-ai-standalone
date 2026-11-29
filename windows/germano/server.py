"""Germano AI - server locale: Dashboard web (Harness AI, Sanitizzazione manuale e Vault, Impostazioni, Guida),
API REST e Proxy API per IDE/agenti IA.

Ascolta sempre su 127.0.0.1; solo con la parte Server della modalita' operativa si aggiunge un secondo ascolto
sulla rete locale: Remote Control nel browser (/remote), Proxy, Harness AI, AI condivise e motore condiviso. Di base
dalla rete si accede senza credenziali; con la gestione utenti attiva servono utente e password (germano/auth.py).
Dalla rete il ripristino dei dati riguarda solo le etichette della richiesta stessa, mai l'intero Vault. Avvia il
demone IA (daemon.py) su richiesta e lo controlla tramite i file in state/ e un'API interna protetta da token.

Harness AI (0.70): /api/harness/v2/* esegue la richiesta in streaming (NDJSON) e pubblica ogni passo per la Glass
Window: testo originale, dati rilevati e corrispondenze del Vault, testo inviato, payload esatto, risposta grezza;
l'utente puo' rivedere il payload prima dell'invio e interrompere in qualsiasi momento (germano/glass.py).

Dalla 2.00 il codice del server sta in germano/web/ (un modulo per argomento, vedi germano/web/__init__.py). Questo
file resta il punto d'ingresso: prepara l'ambiente, carica i moduli e offre gli stessi nomi di sempre (`app`,
`INTEGRATION_BACKEND`, `main`, ...) a chi lo importa: `mcp_server.py`, il launcher, i collaudi.
"""
import hashlib
import io
import os
import queue
import re
import socket
import subprocess
import sys
import threading
import time
import uuid
import atexit

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE_DIR)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from germano import common  # noqa: E402

if "--mcp-stdio" in sys.argv:
    # Server MCP su stdio (0.95): ponte verso il Germano aperto con questa cartella dati (non ritorna) oppure modalita'
    # nel processo (si completa il caricamento e si serve lo stdio in fondo al file). Sullo stdout solo il protocollo.
    from germano import mcp_server as _gmcp_stdio  # noqa: E402
    _gmcp_stdio.stdio_main_early()

common.setup_offline_env()
common.force_utf8_stdio()

import types  # noqa: E402

from germano import web as _web  # noqa: E402

_web.load()
globals().update(_web.exports())
_LIVE_NAMES = {'_LAN_SERVER': 'LAN_SERVER', 'LAN_MODE': 'LAN_MODE', '_DISCOVERY': 'DISCOVERY', '_HTTP_SERVING': 'HTTP_SERVING', '_LOCAL_SESSION': 'LOCAL_SESSION'}
_LIVE_REMOVED = set()


class _ServerModule(types.ModuleType):
    """Compatibilita' con il file unico: un'assegnazione fatta da fuori (`server.PORT = ...`, usata dai collaudi)
    arriva a tutti i moduli; i nomi riassegnabili (ascolto di rete, segreto locale...) leggono e scrivono LIVE.

    I cinque nomi riassegnabili nel file unico erano variabili globali: qui si comportano allo stesso modo per chi li
    usa da fuori. `server.LAN_MODE`, `getattr`, `hasattr` e `setattr` leggono e scrivono il valore corrente (lo stesso
    che vedono i moduli di germano/web/), `dir(server)` li elenca, e chi li sostituisce per una prova e poi li
    ripristina (`unittest.mock.patch.object`, che cancella e riassegna) ritrova il valore di prima. Unico limite:
    `vars(server)` non li contiene, perche' il valore sta in `germano.web.state.LIVE` e non nel dizionario del modulo.
    """

    def __getattr__(self, name):
        if name in _LIVE_NAMES and name not in _LIVE_REMOVED:
            return getattr(_web.load()[0].LIVE, _LIVE_NAMES[name])
        raise AttributeError(f"module {self.__name__!r} has no attribute {name!r}")

    def __setattr__(self, name, value):
        if name in _LIVE_NAMES:
            _LIVE_REMOVED.discard(name)
            setattr(_web.load()[0].LIVE, _LIVE_NAMES[name], value)
            return
        super().__setattr__(name, value)
        if not name.startswith("__"):
            _web.assign(name, value)

    def __delattr__(self, name):
        if name in _LIVE_NAMES:
            if name in _LIVE_REMOVED:
                raise AttributeError(f"module {self.__name__!r} has no attribute {name!r}")
            _LIVE_REMOVED.add(name)        # il valore resta in LIVE per i moduli; da fuori il nome sparisce
            return                         # finche' non viene riassegnato (come fa mock.patch all'uscita)
        super().__delattr__(name)

    def __dir__(self):
        return sorted(set(super().__dir__()) | (set(_LIVE_NAMES) - _LIVE_REMOVED))


sys.modules[__name__].__class__ = _ServerModule


if __name__ == "__main__":
    if "--mcp-stdio" in sys.argv:
        # Server MCP stdio nel processo (nessun Germano aperto con questa cartella dati, oppure --mcp-inprocess)
        sys.exit(gmcp.stdio_main_inprocess(INTEGRATION_BACKEND))
    sys.exit(main())
