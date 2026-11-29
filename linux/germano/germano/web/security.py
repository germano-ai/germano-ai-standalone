"""Fiducia locale e limiti del server HTTP (Germano 2.00; rilievi SIS-03, INT-18, SIS-09).

SEGRETO DI SESSIONE LOCALE (impostazione «local_session»: off | on)
Fino alla 1.10 chiunque raggiungesse 127.0.0.1:<porta> era «il proprietario»: va bene su un computer personale, non
dove lavorano piu' utenti (Windows Server, Desktop remoto, postazioni condivise), perche' un altro utente dello stesso
computer arriva anche lui da 127.0.0.1 e poteva aprire la Dashboard, leggere il Vault, ripristinare i documenti.
Con «on» ogni richiesta locale deve presentare il segreto generato a questo avvio:
- la finestra di Germano lo riceve da sola: il launcher chiede un BIGLIETTO monouso (valido 60 secondi) e apre
  http://127.0.0.1:<porta>/?k=<biglietto>; il server lo scambia con un cookie HttpOnly e toglie il biglietto
  dall'indirizzo. Il segreto non compare mai in un indirizzo ne' in una riga di comando;
- gli strumenti dello STESSO utente (server MCP stdio, script) lo leggono da state/local_session.json, file della
  cartella dati dell'utente (permessi 0600 su Linux e macOS), e lo mandano nell'intestazione X-Germano-Local;
- le CLI che usano il Proxy sullo stesso computer usano il Base URL http://127.0.0.1:<porta>/g/<segreto>/v1;
- MCP e API v1 accettano anche il token delle integrazioni, come dalla rete.
Restano aperti solo i file statici e la guida (nessun dato). «off» (predefinito): come nelle versioni precedenti.

TETTO ALLE CONNESSIONI (impostazione «max_connections», 0 = automatico)
Il server di sviluppo di Werkzeug crea un thread per ogni connessione, senza limite: bastavano molte connessioni aperte
per esaurire la memoria. BoundedThreadedWSGIServer serve al massimo N connessioni insieme; quelle in piu' aspettano
nella coda del sistema e, se l'attesa supera WAIT_S secondi, vengono chiuse.
"""
import hmac
import os
import secrets
import threading
import time

from werkzeug.serving import ThreadedWSGIServer

from .. import common

COOKIE = "germano_local"
HEADER = "X-Germano-Local"
TICKET_TTL_S = 60
STATE_FILE = "local_session.json"
AUTO_MAX_CONNECTIONS = 96          # Dashboard, flussi SSE e NDJSON, client della rete: ampio per l'uso normale
WAIT_S = 15.0


class LocalSession:
    """Segreto di sessione di questo avvio e biglietti monouso per consegnarlo alla finestra di Germano."""

    def __init__(self, state_dir=None, port=0):
        self.secret = secrets.token_urlsafe(32)
        self.port = int(port)
        self.path = os.path.join(state_dir or common.STATE_DIR, STATE_FILE)
        self._tickets = {}
        self._lock = threading.Lock()

    def write(self):
        """Scrive il file letto dagli strumenti dello stesso utente (launcher, MCP stdio)."""
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        common.atomic_write_json(self.path, {"secret": self.secret, "port": self.port, "pid": os.getpid(),
                                             "header": HEADER, "started": time.time()})
        if os.name != "nt":
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass

    def remove(self):
        common.remove_quietly(self.path)

    def valid(self, value):
        return bool(value) and hmac.compare_digest(str(value).encode("utf-8", "replace"), self.secret.encode("ascii"))

    def issue_ticket(self):
        now = time.time()
        ticket = secrets.token_urlsafe(24)
        with self._lock:
            for k in [k for k, exp in self._tickets.items() if exp < now]:
                del self._tickets[k]
            if len(self._tickets) < 64:
                self._tickets[ticket] = now + TICKET_TTL_S
        return ticket

    def redeem(self, ticket):
        """True una sola volta per biglietto, entro la scadenza."""
        with self._lock:
            exp = self._tickets.pop(str(ticket or ""), None)
        return exp is not None and exp >= time.time()


def read_local_secret(state_dir=None):
    """Segreto dell'istanza che usa questa cartella dati (per gli strumenti dello stesso utente), oppure ''."""
    doc = common.read_json(os.path.join(state_dir or common.STATE_DIR, STATE_FILE), {}) or {}
    return str(doc.get("secret") or "")


def connection_limit(configured):
    try:
        n = int(configured or 0)
    except (TypeError, ValueError):
        n = 0
    return n if n > 0 else AUTO_MAX_CONNECTIONS


class BoundedThreadedWSGIServer(ThreadedWSGIServer):
    """Server a thread con un tetto alle connessioni servite insieme (condiviso fra i listener che ricevono lo stesso
    semaforo). Una connessione oltre il tetto aspetta fino a WAIT_S secondi, poi viene chiusa."""

    daemon_threads = True

    def __init__(self, host, port, app, slots=None, **kwargs):
        super().__init__(host, port, app, **kwargs)
        self.slots = slots or threading.BoundedSemaphore(AUTO_MAX_CONNECTIONS)
        self.refused = 0

    def process_request(self, request, client_address):
        if not self.slots.acquire(timeout=WAIT_S):
            self.refused += 1
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()
