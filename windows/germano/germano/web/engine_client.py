"""germano.web.engine_client - avvio, arresto e chiamate al demone del motore.

Generato da server.py (2.00) senza modificarne la logica: le sezioni del file unico sono diventate moduli,
nello stesso ordine. Ogni modulo riceve tutti i nomi del precedente; i riferimenti a nomi definiti piu' avanti
vengono collegati da germano/web/__init__.py dopo il caricamento. Stato riassegnabile: oggetto LIVE (state.py)."""
from .guard import *  # noqa: F401,F403

# ------------------------------------------------------------------------------------------------
# Demone IA
# ------------------------------------------------------------------------------------------------
def daemon_state():
    return common.read_json(common.DAEMON_STATE_FILE, {}) or {}


def _daemon_process(st=None):
    """Restituisce psutil.Process solo se il PID registrato e' effettivamente il nostro daemon.py (stesso create_time)."""
    st = st if st is not None else daemon_state()
    pid = st.get("pid")
    if not pid:
        return None
    try:
        p = psutil.Process(int(pid))
        if not p.is_running() or p.status() == psutil.STATUS_ZOMBIE:
            return None
        ctime = st.get("create_time")
        if ctime is not None:
            try:
                if abs(p.create_time() - float(ctime)) > 2.5:
                    return None
            except (psutil.Error, ValueError, TypeError):
                return None
        cmd = " ".join(p.cmdline() or [])
        if "daemon.py" in cmd:
            return p
    except (psutil.NoSuchProcess, psutil.AccessDenied, ValueError, OSError):
        return None
    return None


def is_daemon_running():
    st = daemon_state()
    if not st.get("pid"):
        return False
    if _daemon_process(st) is not None:
        return True
    for f in (common.DAEMON_STATE_FILE, common.READY_FLAG, common.STATUS_FILE):
        common.remove_quietly(f)
    return False


def daemon_call(path, payload=None, timeout=60, method="POST"):
    st = daemon_state()
    port, token = st.get("port"), st.get("token")
    if not port or not token or not is_daemon_running():
        raise RuntimeError("Il motore IA di Germano non e' in esecuzione.")
    url = f"http://127.0.0.1:{port}{path}"
    headers = {"X-Germano-Token": token}
    if method == "GET":
        return _daemon_http.get(url, headers=headers, timeout=timeout)
    return _daemon_http.post(url, json=payload or {}, headers=headers, timeout=timeout)


def daemon_ready():
    return is_daemon_running() and os.path.exists(common.READY_FLAG) and bool(daemon_state().get("port"))


# File fra server e motore per percorso (turno 26): stesso computer, stessa cartella dati. Prima ogni file viaggiava
# in base64 dentro JSON nei due sensi (codifica, serializzazione, decodifica: ~4 copie in memoria per processo).
def _stage_bytes(data, name):
    """Scrive un contenuto in state/uploads e ne restituisce il percorso (da cancellare con remove_quietly)."""
    os.makedirs(common.UPLOAD_DIR, exist_ok=True)
    staged = os.path.join(common.UPLOAD_DIR, uuid.uuid4().hex[:10] + "_" + common.safe_filename(name or "file.bin"))
    with open(staged, "wb") as f:
        f.write(data)
    return staged


def _take_output(res):
    """Contenuto del file prodotto dal motore: dal percorso in state/tmp/out (poi cancellato) o dal base64."""
    import base64
    path = res.get("out_path")
    if not path:
        return base64.b64decode(res.get("data_b64") or "")
    from germano.daemon_api import output_dir
    real = os.path.realpath(path)
    root = os.path.realpath(output_dir())
    try:
        inside = os.path.commonpath([real, root]) == root
    except ValueError:
        inside = False
    if not inside:
        raise RuntimeError("percorso del file prodotto non valido")
    try:
        with open(real, "rb") as f:
            return f.read()
    finally:
        common.remove_quietly(real)


def _daemon_error(r):
    """Messaggio d'errore restituito dal motore (es. in modalita' Client: Germano Server non raggiungibile)."""
    try:
        msg = str((r.json() or {}).get("error") or "")
    except Exception:
        msg = r.text or ""
    return msg[:300].strip().rstrip(".")


def _rotate_log():
    try:
        if os.path.exists(common.LOG_FILE) and os.path.getsize(common.LOG_FILE) > 5 * 1024 ** 2:
            old = common.LOG_FILE + ".1"
            common.remove_quietly(old)
            os.replace(common.LOG_FILE, old)
    except Exception:
        pass


def start_daemon():
    with _spawn_lock:
        if is_daemon_running():
            return False
        for f in (common.STOP_FLAG, common.READY_FLAG, common.LAST_ERROR_FILE, common.STATUS_FILE):
            common.remove_quietly(f)
        _rotate_log()
        token = uuid.uuid4().hex
        env = os.environ.copy()
        env["GERMANO_PARENT_PID"] = str(os.getpid())
        env["GERMANO_TOKEN"] = token
        log_f = open(common.LOG_FILE, "a", encoding="utf-8")
        try:
            proc = subprocess.Popen(
                [sys.executable, os.path.join(BASE_DIR, "daemon.py")],
                stdout=log_f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                env=env, cwd=BASE_DIR, creationflags=NO_WINDOW,
            )
        finally:
            log_f.close()
        common.atomic_write_json(common.DAEMON_STATE_FILE, {"pid": proc.pid, "token": token, "port": None,
                                                            "status": "starting", "started": time.time(),
                                                            "create_time": psutil.Process(proc.pid).create_time()})
        return True


def stop_daemon(wait=6.0):
    with _spawn_lock:
        st = daemon_state()
        p = _daemon_process(st)
        with open(common.STOP_FLAG, "w", encoding="utf-8") as f:
            f.write("1")
        try:
            if st.get("port") and p is not None:
                daemon_call("/internal/stop", timeout=2)
        except Exception:
            pass
        if p is not None:
            try:
                try:
                    p.wait(timeout=wait)
                except psutil.TimeoutExpired:
                    p.terminate()
                    try:
                        p.wait(timeout=3)
                    except psutil.TimeoutExpired:
                        p.kill()
            except (psutil.NoSuchProcess, psutil.AccessDenied, ValueError):
                pass
            except Exception:
                pass
        for f in (common.DAEMON_STATE_FILE, common.READY_FLAG, common.STOP_FLAG, common.STATUS_FILE):
            common.remove_quietly(f)


def _same_data_dir(proc):
    """True se il demone usa la stessa cartella dati di questo server: con GERMANO_DATA_DIR piu' istanze possono
    condividere la stessa installazione e il demone di un'altra istanza NON e' un processo orfano."""
    try:
        env = proc.environ()
    except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
        return False   # nel dubbio non lo si considera nostro (mai chiudere il demone di un'altra istanza)
    other = os.path.abspath(env.get("GERMANO_DATA_DIR") or BASE_DIR)
    return os.path.normcase(other) == os.path.normcase(common.DATA_DIR)


def _orphans():
    """Processi daemon.py di QUESTA installazione non registrati (es. finestra chiusa in modo anomalo)."""
    current = daemon_state().get("pid")
    exe = os.path.normcase(sys.executable)
    out = []
    for p in psutil.process_iter(["pid", "exe", "cmdline"]):
        try:
            cmd = p.info.get("cmdline") or []
            if p.info["pid"] == current or not any(c.endswith("daemon.py") for c in cmd):
                continue
            if os.path.normcase(p.info.get("exe") or "") != exe:
                continue
            if not _same_data_dir(p):
                continue
            out.append(p)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return out


__all__ = [_n for _n in dir() if not _n.startswith("__")]
