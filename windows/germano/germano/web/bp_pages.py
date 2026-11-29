"""germano.web.bp_pages - pagine (Dashboard, Remote Control, guida).

Generato da server.py (2.00) senza modificarne la logica: le sezioni del file unico sono diventate moduli,
nello stesso ordine. Ogni modulo riceve tutti i nomi del precedente; i riferimenti a nomi definiti piu' avanti
vengono collegati da germano/web/__init__.py dopo il caricamento. Stato riassegnabile: oggetto LIVE (state.py)."""
from .engine_client import *  # noqa: F401,F403

# ------------------------------------------------------------------------------------------------
# Pagine
# ------------------------------------------------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html", version=APP_VERSION)


@app.route("/remote")
def remote_page():
    """Remote Control: da qualsiasi browser della rete locale (PC, tablet, smartphone), senza installare nulla."""
    return render_template("remote.html", version=APP_VERSION)


@app.route("/guide")
@app.route("/guide.html")
def guide():
    return render_template("guide.html", version=APP_VERSION)


@app.route("/favicon.ico")
def favicon():
    """Icona ufficiale di Germano AI (finestra dell'app, barra delle applicazioni)."""
    return send_file(os.path.join(BASE_DIR, "static", "favicon.ico"), mimetype="image/x-icon", max_age=86400)


__all__ = [_n for _n in dir() if not _n.startswith("__")]
