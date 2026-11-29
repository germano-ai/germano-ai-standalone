"""Motore IA: caricamento dei modelli locali, classificazione a blocchi con cache, OCR e visione artificiale.

Dalla 2.00 il motore e' «PyTorch-free»: tutti i modelli girano in ONNX Runtime (testo, OCR, firme, targhe) o in
OpenCV (volti); Sistema 2 (llama.cpp) e voce (processo separato) restano fuori da questo processo. Non esiste piu'
alcun ripiego PyTorch, quindi niente `torch`, `transformers`, `easyocr` e niente scelta FP32/BF16.

Modelli
- Testo (Sistema 1): Privacy Filter (ONNX ufficiale), Italian NER XXL, GLiNER2-PII: tre modelli sullo stesso lotto.
- OCR, ensemble 100% ONNX: PP-OCRv5 Mobile Latin (primario) e PP-OCRv6 small (secondo motore, un'altra generazione:
  errori diversi) in parallelo, righe fuse; poi la «verifica dei codici»: le righe con sequenze alfanumeriche lunghe
  (codici fiscali, IBAN, targhe) vengono rilette dal riconoscitore PP-OCRv6 medium. Le pagine ruotate di 90, 180 o
  270 gradi vengono raddrizzate e rilette (ocr -> OcrResult.rotation).
- Visione: volti YuNet (OpenCV) a piu' scale; firme con due rilevatori in unione (Conditional-DETR-50 e RF-DETR,
  Apache 2.0); targhe con due YOLOv9 in unione (licenza MIT). Firme e targhe hanno un margine di sicurezza attorno al
  riquadro, entrano in memoria al primo uso e ne escono dopo 10 minuti fermi. Schede in germano/model_registry.py.

Fail-closed uniforme (2.00). Un modello attivo nelle impostazioni non viene mai saltato in silenzio: testo e OCR come
prima; ora anche volti, firme e targhe (ModelUnavailable se il rilevatore non c'e'), e lo stato di ogni componente e'
in `Engine.info`. Un ensemble ridotto a un solo motore e' dichiarato (ocr_status) e, con «ensemble_strict», e' un errore.

Concorrenza. Il demone serve insieme la cartella input/ (lavori in coda) e le richieste interattive (Proxy, Harness,
API, motore condiviso con i client della rete). I tre modelli del testo condividono un PriorityLock: un lotto alla
volta, e una richiesta interattiva passa davanti ai documenti in coda al lotto successivo (nella 1.10 la precedenza
valeva solo per il ripiego PyTorch). Da 3 processori in su i tre modelli lavorano in parallelo con i thread DIVISI
(misurato: tre sessioni da 3 thread ciascuna erano piu' lente del 15% della serie; con 1 + 1 + 2 thread il parallelo e'
piu' veloce del 16%); fino a 2 processori in serie (text_plan).
"""
import contextlib
import hashlib
import os
import re
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

from . import common

CHUNK_CHARS = 2000
CHUNK_OVERLAP = 240
ITA_MIN_SCORE = 0.70
SELF_TEST_TEXT = "Il signor Mario Rossi abita in via Roma 1 a Milano."


class CancelledError(Exception):
    def __init__(self, reason="stop"):
        super().__init__(reason)
        self.reason = reason


class CancelToken:
    """Annullamento cooperativo: arresto richiesto, timeout del file, chiusura del processo padre."""

    def __init__(self, deadline=None, stop_check=None):
        self.deadline = deadline
        self.stop_check = stop_check

    def check(self):
        if self.stop_check is not None and self.stop_check():
            raise CancelledError("stop")
        if self.deadline is not None and time.time() > self.deadline:
            raise CancelledError("timeout")


NO_CANCEL = CancelToken()


# ------------------------------------------------------------------ precedenza delle richieste interattive
_PRIORITY = threading.local()


def is_interactive():
    """True nel thread di una richiesta interattiva (API interna del demone: Proxy, Harness, motore condiviso)."""
    return bool(getattr(_PRIORITY, "high", False))


@contextlib.contextmanager
def interactive_scope(high=True):
    """Le chiamate al motore fatte in questo blocco passano davanti ai lavori della cartella input/."""
    prev = getattr(_PRIORITY, "high", False)
    _PRIORITY.high = bool(high)
    try:
        yield
    finally:
        _PRIORITY.high = prev


class PriorityLock:
    """Lock rientrante di un modello: chi aspetta per una richiesta interattiva entra prima di chi aspetta per un
    lavoro in coda. Il lavoro in corso non viene interrotto: si attende al massimo un lotto (pochi secondi)."""

    def __init__(self):
        self._cv = threading.Condition(threading.Lock())
        self._owner = None
        self._count = 0
        self._waiting_high = 0
        self._resuming = 0      # lavori che hanno ceduto il turno e lo riprendono prima degli altri lavori in coda

    def acquire(self, high=None):
        me = threading.get_ident()
        high = is_interactive() if high is None else bool(high)
        with self._cv:
            if self._owner == me:
                self._count += 1
                return True
            if high:
                self._waiting_high += 1
                try:
                    while self._owner is not None:
                        self._cv.wait()
                finally:
                    self._waiting_high -= 1
            else:
                while self._owner is not None or self._waiting_high or self._resuming:
                    self._cv.wait()
            self._owner, self._count = me, 1
            return True

    def yield_to_high(self):
        """Cessione del turno fra un blocco e l'altro di un lavoro lungo (2.00): se una richiesta interattiva sta
        aspettando, chi possiede il lock lo lascia, attende che le richieste interattive abbiano finito e lo riprende
        prima degli altri lavori in coda. Restituisce True se il turno e' stato ceduto."""
        me = threading.get_ident()
        with self._cv:
            if self._owner != me or not self._waiting_high:
                return False
            count = self._count
            self._owner, self._count = None, 0
            self._resuming += 1
            self._cv.notify_all()
            try:
                while self._owner is not None or self._waiting_high:
                    self._cv.wait()
            finally:
                self._resuming -= 1
            self._owner, self._count = me, count
            return True

    def release(self):
        with self._cv:
            if self._owner != threading.get_ident():
                raise RuntimeError("PriorityLock rilasciato da un thread che non lo possiede")
            self._count -= 1
            if not self._count:
                self._owner = None
                self._cv.notify_all()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()
        return False


def make_chunks(text, size=CHUNK_CHARS, overlap=CHUNK_OVERLAP):
    """Divide il testo in blocchi sovrapposti. Restituisce (inizio, fine, keep_lo, keep_hi):
    di ogni blocco si tengono solo gli span che iniziano in [keep_lo, keep_hi), cosi' ogni zona
    viene attribuita al blocco che la vede con piu' contesto."""
    n = len(text)
    if n <= size:
        return [(0, n, 0, n)]
    bounds = []
    start = 0
    while start < n:
        end = min(n, start + size)
        if end < n:
            lo = start + int(size * 0.6)
            cut = -1
            for sep in ("\n\n", "\n", ". ", "; ", ", ", " "):
                cut = text.rfind(sep, lo, end)
                if cut != -1:
                    cut += len(sep)
                    break
            end = cut if cut > start else end
        bounds.append([start, end])
        if end >= n:
            break
        nxt = max(end - overlap, start + 1)
        sp = text.find(" ", nxt, end)
        start = sp + 1 if sp != -1 else nxt
    out = []
    for i, (a, b) in enumerate(bounds):
        keep_lo = 0 if i == 0 else (a + bounds[i - 1][1]) // 2
        keep_hi = n if i == len(bounds) - 1 else (bounds[i + 1][0] + b) // 2
        out.append((a, b, keep_lo, keep_hi))
    return out


class ModelUnavailable(RuntimeError):
    """Un modello attivo nelle impostazioni non e' disponibile: il contenuto non viene elaborato (fail-closed)."""


class OcrResult(list):
    """Righe lette dall'OCR [(riquadro a 4 punti, testo, confidenza)]. I 4 punti sono nell'ordine di lettura (in alto
    a sinistra, in alto a destra, in basso a destra, in basso a sinistra DEL TESTO) e nelle coordinate dell'immagine
    ricevuta. `rotation`: quarti di giro antiorari applicati per raddrizzare la pagina prima di leggerla (0 = dritta)."""
    rotation = 0


# Sequenze alfanumeriche lunghe in maiuscolo con almeno una lettera e una cifra (codici fiscali, IBAN, targhe, numeri
# di documento): sono i punti in cui uno scambio I/1, l/I, O/0 cambia il dato. Le righe che ne contengono una passano
# anche dal riconoscitore piu' grande («verifica dei codici»).
_CODE_RE = re.compile(r"(?<![A-Za-z0-9])(?=[A-Z0-9]{0,40}[A-Z])(?=[A-Z0-9]{0,40}\d)[A-Z0-9]{7,40}(?![A-Za-z0-9])")
VERIFY_MAX_LINES = 16          # righe per pagina passate alla verifica dei codici (circa 1 s l'una su una CPU a 4 core)
ORIENT_SAMPLES = 8
FACE_MIN_SCORE = 0.6
# Firme (2.00): due rilevatori indipendenti in unione, (file, tipo, soglia), con margine di sicurezza del 30% del lato
# corto. Sui documenti reali del collaudo coprono il 97% delle firme; il modello della 1.10 (YOLOS-Tiny) lo 0%.
SIG_MODELS = (("conditional-detr-50-signature.onnx", "detr", 0.3), ("rf-detr-stamp-signature.onnx", "rfdetr", 0.3))
SIG_MARGIN = 0.3
# Targhe (2.00): due YOLOv9 di open-image-models (MIT) a scale diverse, (file, soglia), margine del 20%. Richiamo 98%
# e copertura 97,7% sulle foto reali, 60/60 sulle targhe italiane di prova (YOLOS-Small della 1.10: 97%, 86%, 46/60).
PLATE_MODELS = (("yolo-v9-s-608-license-plates-end2end.onnx", 0.25), ("yolo-v9-t-384-license-plates-end2end.onnx", 0.25))
PLATE_MARGIN = 0.2
VISION_IDLE_S = 600            # firme e targhe: modelli caricati al primo uso, fuori dalla memoria dopo 10 minuti fermi


def _quad_wh(box):
    """(larghezza lungo il testo, altezza) di un riquadro a 4 punti."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = [(float(p[0]), float(p[1])) for p in box[:4]]
    w = max(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5, ((x2 - x3) ** 2 + (y2 - y3) ** 2) ** 0.5)
    h = max(((x3 - x0) ** 2 + (y3 - y0) ** 2) ** 0.5, ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5)
    return w, h


def _crop_quad(img, box):
    """Ritaglio raddrizzato di una riga (prospettiva): una riga alta e stretta viene ruotata di 90 gradi in senso
    antiorario, come fa il riconoscitore, cosi' il risultato e' sempre una striscia orizzontale."""
    import cv2
    import numpy as np
    pts = np.array([[float(p[0]), float(p[1])] for p in box[:4]], np.float32)
    w, h = _quad_wh(box)
    w, h = max(2, int(round(w))), max(2, int(round(h)))
    dst = np.array([[0, 0], [w, 0], [w, h], [0, h]], np.float32)
    crop = cv2.warpPerspective(img, cv2.getPerspectiveTransform(pts, dst), (w, h),
                               borderMode=cv2.BORDER_REPLICATE, flags=cv2.INTER_CUBIC)
    if h >= 1.5 * w:
        crop = np.rot90(crop)
    return np.ascontiguousarray(crop)


def _unrotate_point(x, y, k, w, h):
    """Punto dell'immagine raddrizzata (np.rot90 k volte) riportato nelle coordinate dell'immagine originale w x h."""
    if k == 1:
        return w - 1 - y, x
    if k == 2:
        return w - 1 - x, h - 1 - y
    if k == 3:
        return y, h - 1 - x
    return x, y


def unrotate_box(box, k, w, h):
    """Rettangolo (x0, y0, x1, y1, ...) dell'immagine raddrizzata riportato in quella originale (resta un rettangolo)."""
    xa, ya = _unrotate_point(box[0], box[1], k, w, h)
    xb, yb = _unrotate_point(box[2], box[3], k, w, h)
    return (min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb)) + tuple(box[4:])


def cpu_capability():
    """Istruzioni vettoriali del processore (solo informativo, per il registro e la Dashboard)."""
    try:
        if os.name == "nt":
            import ctypes
            k = ctypes.windll.kernel32
            for name, code in (("AVX512", 41), ("AVX2", 40), ("AVX", 39)):
                if k.IsProcessorFeaturePresent(code):
                    return name
            return "SSE"
        import platform
        if platform.machine().lower() in ("arm64", "aarch64"):
            return "NEON"
        with open("/proc/cpuinfo", encoding="utf-8", errors="replace") as f:
            flags = f.read()
        for name, flag in (("AVX512", " avx512f"), ("AVX2", " avx2"), ("AVX", " avx ")):
            if flag in flags:
                return name
    except Exception:
        pass
    return "sconosciuta"


def text_plan(cpus, threads):
    """Come eseguire i tre modelli del testo su questa macchina: (parallelo, thread PF, thread NER, thread GLiNER2,
    spinning). Misurato nel turno 40 su un i5-4570 a 4 core, a CPU libera, su 16.000 caratteri (bench_testo_v200.py
    thread): in serie con 3 thread per modello 10,9 s; in parallelo con tre sessioni da 3 thread 12,6 s con l'attesa
    attiva e 9,6-10,6 s senza; in parallelo con i thread DIVISI (1 + 1 + 2) 9,1 s. Quindi: fino a 2 processori in
    serie; da 3 in su in parallelo con i thread divisi (GLiNER2, che vale il 60% del tempo, riceve quelli che
    restano) e senza attesa attiva fra le sessioni."""
    if cpus <= 2:
        return False, threads, threads, threads, True
    if cpus <= 4:
        return True, 1, 1, max(1, cpus - 2), False
    small = max(1, threads // 4)
    return True, small, small, max(1, threads - 2 * small), False


class Engine:
    def __init__(self, log=common.log):
        self.log = log
        # Un lock per modello. Il testo ha UN lock con precedenza per tutti e tre i modelli (2.00, MOT-08): un lotto
        # alla volta, e una richiesta interattiva passa davanti ai documenti in coda al lotto successivo.
        self._text_lock = PriorityLock()
        self._rapid_lock = PriorityLock()       # OCR primario (PP-OCRv5 Mobile Latin)
        self._second_lock = PriorityLock()      # OCR secondario (PP-OCRv6 small)
        self._verify_lock = threading.Lock()    # verifica dei codici (riconoscitore PP-OCRv6 medium)
        self._face_lock = threading.Lock()      # YuNet (OpenCV): setInputSize cambia lo stato del rilevatore
        self._load_lock = threading.RLock()     # caricamento su richiesta dei modelli
        self._cache_lock = threading.Lock()     # cache dei risultati per blocco di testo
        self._text_pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="onnx-testo")
        self._ocr_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ocr-ens")
        self.device = "cpu"
        self.precision = "onnx-q4"
        self._threads = 4
        self._text_parallel = False
        self._text_threads = (4, 4, 4)
        self.pf_onnx = None
        self.ita_onnx = None
        self.gliner2_onnx = None
        self.system2 = None             # Sistema 2 (system2_resolver): si avvia solo alla prima analisi con dubbi
        self.speech = None              # trascrizione vocale (speech): processo separato, avviato al primo file audio
        self.rapid_ocr = None           # OCR primario: RapidOCR PP-OCRv5 Mobile Latin (ONNX)
        self.second_ocr = None          # OCR secondario dell'ensemble: PP-OCRv6 small (ONNX)
        self.verify_ocr = None          # riconoscitore PP-OCRv6 medium per la verifica dei codici
        self.ocr_reader = None          # sentinella non-None se almeno un motore OCR e' pronto
        self._ocr_errors = {}
        self._face = None
        self._sig = None
        self._plate = None
        self._vision_errors = {}        # rilevatore -> motivo per cui non si e' caricato
        self._cache = OrderedDict()
        self._cache_max = 6000
        self.info = {}

    # ------------------------------------------------------------------ caricamento
    def load(self, settings):
        import psutil
        from . import engine_onnx

        threads, threads_source = common.cpu_threads(settings)
        self._threads = threads
        cpus = common.cpus_available()
        capability = cpu_capability()
        vm = common.virtual_machine()
        parallel, th_pf, th_ita, th_gl, spinning = text_plan(cpus, threads)
        self._text_parallel, self._text_threads = parallel, (th_pf, th_ita, th_gl)
        engine_onnx.SPINNING = spinning
        self.log(f"Hardware: elaborazione su processore (CPU {capability}, {cpus} processori disponibili"
                 f"{', macchina virtuale ' + vm if vm else ''}; {threads} thread per i modelli ({threads_source}); "
                 f"testo {'in parallelo' if parallel else 'in serie'}; solo ONNX Runtime, senza PyTorch).")
        mem = psutil.virtual_memory()
        total_gb, free_gb = mem.total / (1024 ** 3), mem.available / (1024 ** 3)
        self.log(f"RAM totale {total_gb:.1f} GB ({free_gb:.1f} GB liberi).")

        # 2.00: schede dei modelli (model_registry). Un modello ATTIVO i cui file non corrispondono al manifesto non
        # viene usato: il motore non parte e dice quale file ripristinare (politica uniforme, fail-closed).
        from . import model_registry
        mismatched = model_registry.blocking_problems(common.MODELS_DIR, settings)
        if mismatched:
            raise RuntimeError("modelli che non corrispondono al proprio manifesto: " + "; ".join(mismatched)
                               + ". Reinstalla Germano oppure disattiva la funzione nelle Impostazioni (profilo PD).")
        self._memory_budget = model_registry.budget(settings, total_gb)
        if not self._memory_budget["ok"]:
            self.log("Avviso memoria: " + self._memory_budget["nota"])

        # Caricamento in parallelo: Italian NER, GLiNER2-PII, OCR (primario, secondario, verifica), visione, mentre
        # questo thread carica il Privacy Filter.
        ita_path = os.path.join(common.MODELS_DIR, "italian-ner-xxl")
        gl_path = os.path.join(common.MODELS_DIR, "gliner2-pii")
        ita_box, gl_box, ocr_box, vis_box = {}, {}, {}, {}
        side = []
        if os.path.isdir(ita_path) and os.listdir(ita_path):
            side.append(threading.Thread(target=self._load_italian_onnx, args=(ita_path, th_ita, ita_box),
                                         name="carica-italian-ner", daemon=True))
        if bool(settings.get("enable_model_gliner2", True)) and os.path.isdir(gl_path) and os.listdir(gl_path):
            side.append(threading.Thread(target=self._load_gliner2_onnx, args=(gl_path, th_gl, gl_box),
                                         name="carica-gliner2", daemon=True))
        side.append(threading.Thread(target=self._load_ocr, args=(ocr_box,), name="carica-ocr", daemon=True))
        side.append(threading.Thread(target=self._load_vision, args=(vis_box,), name="carica-visione", daemon=True))
        for th in side:
            th.start()
        t_pf = time.time()
        if bool(settings.get("enable_model_velvet", True)):
            self._load_privacy_filter()
        else:
            self.pf_onnx = None
            self.log("Privacy Filter 1.5B disattivato nelle impostazioni: si carica alla prima richiesta che lo usa.")
        for th in side:
            th.join()
        self.log(f"Modelli del testo, OCR e visione pronti in {time.time() - t_pf:.0f}s (caricamento in parallelo).")

        onnx_error = ita_box.get("error") if os.path.isdir(ita_path) and os.listdir(ita_path) else \
            FileNotFoundError(f"cartella modello assente o vuota: {ita_path}")
        self.ita_onnx = ita_box.get("clf")
        if self.ita_onnx is None:
            if bool(settings.get("enable_model_italian_ner", True)):
                raise RuntimeError(f"il modello Italian NER non si carica ({type(onnx_error).__name__}: "
                                   f"{onnx_error}). Reinstalla Germano oppure disattiva «Italian NER» nelle "
                                   "Impostazioni (profilo PD) se vuoi proseguire senza.")
            self.log(f"Avviso: Italian_NER_XXL non caricato ({onnx_error}); e' disattivato nelle impostazioni.")

        self.gliner2_onnx = gl_box.get("clf")
        gl_err = gl_box.get("error")
        if self.gliner2_onnx is None and bool(settings.get("enable_model_gliner2", True)):
            # 2.00 (MOT-03): anche la cartella ASSENTE ferma l'avvio, come per gli altri modelli del testo. Prima il
            # motore partiva e poi rifiutava ogni testo, documento per documento.
            raise RuntimeError("il modello GLiNER2-PII non si carica ("
                               + (f"{type(gl_err).__name__}: {gl_err}" if gl_err else f"cartella assente: {gl_path}")
                               + "). Reinstalla Germano oppure disattiva «GLiNER2-PII» nelle Impostazioni (profilo PD).")

        try:
            from . import system2_resolver
            self.system2 = system2_resolver.System2Resolver(log=self.log, threads=threads)
            s2 = self.system2.info()
            if s2["available"]:
                self.log(f"Sistema 2 disponibile su richiesta ({s2['model']}, llama.cpp solo su 127.0.0.1): decide "
                         "nel contesto i casi dubbi del Sistema 1.")
            else:
                self.log("Sistema 2 non installato: i casi dubbi del Sistema 1 restano oscurati.")
        except Exception as e:
            self.log(f"Avviso: Sistema 2 non disponibile ({e}): i casi dubbi restano oscurati.")
            self.system2 = None

        try:
            from . import speech
            self.speech = speech.SpeechEngine(log=self.log, threads=threads)
            if self.speech.available:
                self.log(f"Trascrizione audio disponibile su richiesta ({self.speech.model_label()}, offline, in un "
                         "processo separato): MP3, WAV, M4A, OGG, FLAC.")
            else:
                self.log(f"Trascrizione audio non disponibile: {self.speech.unavailable_reason()}.")
        except Exception as e:
            self.log(f"Avviso: trascrizione audio non disponibile ({e}).")
            self.speech = None

        self.rapid_ocr = ocr_box.get("rapid")
        self.second_ocr = ocr_box.get("second")
        self.verify_ocr = ocr_box.get("verify")
        self._ocr_errors = ocr_box.get("errors") or {}
        self.ocr_reader = self.rapid_ocr or self.second_ocr
        if self.ocr_reader is None:
            self.log(f"Avviso: OCR non disponibile ({'; '.join(self._ocr_errors.values()) or 'nessun modello OCR trovato'}).")
        self._face, self._sig, self._plate = vis_box.get("face"), vis_box.get("sig"), vis_box.get("plate")
        self._vision_errors = vis_box.get("errors") or {}
        if not getattr(self, "_janitor_started", False) and (self._sig is not None or self._plate is not None):
            self._janitor_started = True
            threading.Thread(target=self._vision_janitor, name="germano-vision-idle", daemon=True).start()

        ens = self.ocr_status("ensemble")
        self.info = {
            "device": self.device,
            "precision": self.precision,
            "runtime": "onnxruntime",
            "ram_gb": round(total_gb, 1),
            "threads": threads,
            "cpus": cpus,
            "cpu": capability,
            "bf16_native": False,
            "vm": vm,
            "text_mode": "parallelo" if parallel else "serie",
            "privacy_filter": self.pf_onnx is not None,
            "privacy_filter_onnx": self.pf_onnx is not None,
            "italian_ner_onnx": self.ita_onnx is not None,
            "italian_ner": self.ita_onnx is not None,
            "gliner2_pii": self.gliner2_onnx is not None,
            "ocr": self.ocr_reader is not None,
            "ocr_rapidocr": self.rapid_ocr is not None,
            "ocr_second": self.second_ocr is not None,
            "ocr_verify": self.verify_ocr is not None,
            "ocr_easyocr": False,                       # chiave delle versioni precedenti (EasyOCR tolto nella 2.00)
            "ocr_ensemble": "completo" if ens["complete"] else "ridotto",
            "ocr_ensemble_reason": ens["reason"],
            # 2.00 (MOT-02): stato dei tre rilevatori della visione, prima assente
            "faces": self._face is not None,
            "signatures": self._sig is not None,
            "plates": self._plate is not None,
            "vision_errors": dict(self._vision_errors),
            "vision_on_demand": True,                   # firme e targhe: in memoria solo mentre servono
            "signature_models": [m[0] for m in SIG_MODELS],
            "plate_models": [m[0] for m in PLATE_MODELS],
            # 2.00: schede dei modelli (licenza, politica, memoria, corrispondenza al manifesto) e bilancio della memoria
            "models": model_registry.status(common.MODELS_DIR, settings),
            "memory_budget": self._memory_budget,
            "system2": self.system2.info() if self.system2 is not None else {"available": False},
            "speech": self.speech.info() if self.speech is not None else {"available": False},
        }

    def _load_italian_onnx(self, ita_path, threads, box):
        """Thread di avvio: Italian NER in ONNX Runtime con la prova sul testo di controllo."""
        try:
            from . import engine_onnx
            t = time.time()
            self.log("Caricamento modello specialistico Italian_NER_XXL_v2 (ONNX Runtime)...")
            clf = engine_onnx.OnnxTokenClassifier(ita_path, threads=threads)
            # prova all'avvio: un modello che si apre ma non riconosce un nome evidente non e' utilizzabile
            found = [e for e in clf.predict([SELF_TEST_TEXT])[0] if e.get("score", 0) >= ITA_MIN_SCORE]
            if not found:
                raise RuntimeError("la prova del modello non ha riconosciuto nessun dato nel testo di controllo")
            box["clf"] = clf
            self.log(f"Italian NER pronto in {time.time() - t:.1f}s ({os.path.basename(clf.onnx_path)}, prova "
                     f"superata: {len(found)} dati nel testo di controllo).")
        except Exception as e:
            box["error"] = e

    def _load_gliner2_onnx(self, gl_path, threads, box):
        """Thread di avvio: GLiNER2-PII multilingua (ONNX Runtime) con prova sul testo di controllo."""
        try:
            from . import engine_onnx
            t = time.time()
            self.log("Caricamento modello GLiNER2-PII multilingua (ONNX Runtime, 31 categorie + zero-shot)...")
            clf = engine_onnx.OnnxGLiNER2(gl_path, threads=threads)
            found = clf.predict([SELF_TEST_TEXT])[0]
            if not found:
                raise RuntimeError("la prova del modello GLiNER2-PII non ha riconosciuto nessun dato di controllo")
            box["clf"] = clf
            self.log(f"GLiNER2-PII pronto in {time.time() - t:.1f}s ({os.path.basename(clf.onnx_path)}, prova "
                     f"superata: {len(found)} dati nel testo di controllo).")
        except Exception as e:
            box["error"] = e

    # ------------------------------------------------------------------ OCR: caricamento
    def _build_rapid(self, det_p, rec_p, det_ver, det_type, rec_ver, rec_type):
        """RapidOCR (ONNX Runtime) con percorsi locali espliciti: nessun download, 100% offline."""
        from rapidocr import LangDet, LangRec, ModelType, OCRVersion, RapidOCR
        cls_p = os.path.join(common.MODELS_DIR, "rapidocr-ppocrv5", "ch_ppocr_mobile_v2.0_cls_mobile.onnx")
        missing = [os.path.basename(p) for p in (det_p, cls_p, rec_p) if not os.path.isfile(p)]
        if missing:
            raise FileNotFoundError("file mancanti: " + ", ".join(missing))
        params = {
            "Det.ocr_version": getattr(OCRVersion, det_ver), "Det.model_type": getattr(ModelType, det_type),
            "Det.model_path": det_p, "Cls.model_path": cls_p,
            "Rec.ocr_version": getattr(OCRVersion, rec_ver), "Rec.model_type": getattr(ModelType, rec_type),
            "Rec.lang_type": LangRec.LATIN, "Rec.model_path": rec_p, "Global.return_word_box": False,
            "EngineConfig.onnxruntime.intra_op_num_threads": max(1, int(self._threads)),
            "EngineConfig.onnxruntime.inter_op_num_threads": 1,
        }
        if det_ver == "PPOCRV6":
            params["Det.lang_type"] = LangDet.MULTI
        return RapidOCR(params=params)

    def _load_ocr(self, box):
        """Thread di avvio: i tre componenti dell'OCR (2.00, 100% ONNX). Ognuno dichiara perche' manca, se manca."""
        v5 = os.path.join(common.MODELS_DIR, "rapidocr-ppocrv5")
        v6 = os.path.join(common.MODELS_DIR, "rapidocr-ppocrv6")
        errors = {}
        plans = (
            ("rapid", "RapidOCR PP-OCRv5 Mobile Latin (primario)",
             (os.path.join(v5, "ch_PP-OCRv5_det_mobile.onnx"), os.path.join(v5, "latin_PP-OCRv5_rec_mobile.onnx"),
              "PPOCRV5", "MOBILE", "PPOCRV5", "MOBILE")),
            ("second", "PP-OCRv6 small (secondo motore dell'ensemble)",
             (os.path.join(v6, "PP-OCRv6_det_small.onnx"), os.path.join(v6, "PP-OCRv6_rec_small.onnx"),
              "PPOCRV6", "SMALL", "PPOCRV6", "SMALL")),
            ("verify", "PP-OCRv6 medium (verifica dei codici)",
             (os.path.join(v6, "PP-OCRv6_det_small.onnx"), os.path.join(v6, "PP-OCRv6_rec_medium.onnx"),
              "PPOCRV6", "SMALL", "PPOCRV6", "MEDIUM")),
        )
        for key, label, args in plans:
            t0 = time.time()
            try:
                box[key] = self._build_rapid(*args)
                self.log(f"OCR: {label} pronto in {time.time() - t0:.1f}s.")
            except Exception as e:
                errors[key] = f"{label}: {e}"
                self.log(f"Avviso: OCR, {label} non disponibile ({e}).")
        box["errors"] = errors

    def ocr_status(self, mode="ensemble"):
        """{"complete": bool, "reason": str}: l'ensemble e' completo solo con primario, secondario e verifica dei
        codici (2.00, MOT-03: prima proseguiva con un solo motore senza dirlo)."""
        m = str(mode or "ensemble").lower()
        if m != "ensemble":
            return {"complete": True, "reason": ""}
        missing = [name for name, obj in (("PP-OCRv5 (primario)", self.rapid_ocr), ("PP-OCRv6 small (secondo motore)", self.second_ocr),
                                          ("PP-OCRv6 medium (verifica dei codici)", self.verify_ocr)) if obj is None]
        if not missing:
            return {"complete": True, "reason": ""}
        return {"complete": False, "reason": "manca " + ", ".join(missing)}

    # ------------------------------------------------------------------ visione: caricamento (fail-closed all'uso)
    def _load_vision(self, box):
        """Thread di avvio: volti (YuNet, OpenCV), firme (Conditional-DETR + RF-DETR), targhe (due YOLOv9). Un rilevatore che
        non si carica viene annotato con il motivo: lo stato compare in `info` e chi lo usa riceve ModelUnavailable
        (2.00, MOT-02: prima l'immagine usciva senza oscuramenti, con una sola riga di avviso nel registro)."""
        from . import engine_onnx
        errors = {}
        try:
            import cv2
            path = os.path.join(common.MODELS_DIR, "face-detection", "face_detection_yunet_2023mar.onnx")
            if not os.path.isfile(path):
                raise FileNotFoundError(f"file mancante: {path}")
            if not hasattr(cv2, "FaceDetectorYN"):
                raise RuntimeError("questa versione di OpenCV non ha FaceDetectorYN")
            box["face"] = cv2.FaceDetectorYN.create(path, "", (320, 320), FACE_MIN_SCORE, 0.3, 5000)
        except Exception as e:
            errors["faces"] = f"{type(e).__name__}: {e}"
        threads = max(1, self._threads)
        sig_dir = os.path.join(common.MODELS_DIR, "signature-detection")
        plate_dir = os.path.join(common.MODELS_DIR, "plate-detection")

        def sig_factory():
            parts = []
            for name, kind, thr in SIG_MODELS:
                cls = engine_onnx.OnnxDetrDetector if kind == "detr" else engine_onnx.OnnxRfDetrDetector
                parts.append((cls(os.path.join(sig_dir, name), threads), thr))
            return engine_onnx.DetectorUnion(parts, SIG_MARGIN)

        def plate_factory():
            return engine_onnx.DetectorUnion(
                [(engine_onnx.OnnxPlateDetector(os.path.join(plate_dir, name), threads), thr) for name, thr in PLATE_MODELS],
                PLATE_MARGIN)

        # Firme e targhe: all'avvio si controlla solo che i file ci siano (un file mancante e' un errore dichiarato
        # subito); il modello entra in memoria al primo uso ed esce dopo VISION_IDLE_S secondi di inattivita'.
        for key, folder, names, factory in (("sig", sig_dir, [m[0] for m in SIG_MODELS], sig_factory),
                                            ("plate", plate_dir, [m[0] for m in PLATE_MODELS], plate_factory)):
            missing = [n for n in names if not os.path.isfile(os.path.join(folder, n))]
            if missing:
                errors["signatures" if key == "sig" else "plates"] = "file mancanti: " + ", ".join(missing)
            else:
                box[key] = engine_onnx.LazyDetector("firme" if key == "sig" else "targhe", factory, VISION_IDLE_S)
        for name, why in errors.items():
            self.log(f"ATTENZIONE: rilevatore «{name}» non disponibile ({why}): le immagini che lo richiedono non "
                     "verranno elaborate finche' non e' ripristinato o disattivato nelle Impostazioni.")
        box["errors"] = errors

    def _need_vision(self, det, key, label):
        if det is None:
            raise ModelUnavailable(
                f"{label} attivo nelle impostazioni ma il rilevatore non e' disponibile su questo motore "
                f"({self._vision_errors.get(key) or 'modello non caricato'}): l'immagine non viene elaborata per "
                f"sicurezza. Reinstalla Germano oppure disattiva «{label}» nelle Impostazioni (profilo PD).")
        return det

    def _vision_detect(self, det, key, label, pil_img):
        """Firme e targhe: il modello si carica al primo uso. Se non si carica (file rovinato, memoria esaurita) il
        motivo viene annotato e l'immagine NON viene elaborata (ModelUnavailable), come per un file mancante."""
        det = self._need_vision(det, key, label)
        try:
            return det.detect(pil_img)
        except Exception as e:
            why = getattr(det, "error", None)
            if not why or getattr(det, "loaded", True):
                raise                                    # errore dell'analisi, non del caricamento
            self._vision_errors[key] = why
            self.log(f"ATTENZIONE: rilevatore «{label}» non caricabile ({why}).")
            raise ModelUnavailable(
                f"{label} attivo nelle impostazioni ma il rilevatore non si carica ({why}): l'immagine non viene "
                f"elaborata per sicurezza. Reinstalla Germano oppure disattiva «{label}» nelle Impostazioni "
                "(profilo PD).") from e

    def _vision_janitor(self):
        """Toglie dalla memoria i rilevatori di firme e targhe inattivi (si ricaricano al primo uso)."""
        while True:
            time.sleep(60)
            for det in (self._sig, self._plate):
                try:
                    if det is not None and det.unload_if_idle():
                        self.log(f"Rilevatore delle {det.name} tolto dalla memoria dopo {int(det.idle_s // 60)} minuti "
                                 "di inattività: si ricarica al primo uso.")
                except Exception:
                    pass

    # ------------------------------------------------------------------ audio
    def transcribe(self, path, settings=None, cancel=None, progress=None, extend=None):
        """Trascrizione offline del parlato di un file audio, con metadati e formato (vedi speech.SpeechEngine)."""
        from . import speech
        if self.speech is None:
            raise speech.SpeechError("Trascrizione audio non disponibile su questo motore.")
        try:
            return self.speech.transcribe(path, settings, cancel, progress, extend)
        finally:
            if self.info.get("speech") is not None:
                self.info["speech"] = self.speech.info()

    # ------------------------------------------------------------------ Sistema 2
    def resolve_doubts(self, text, spans, settings, cancel=None, known=None):
        """Casi dubbi del Sistema 1 decisi nel contesto dal Sistema 2. Restituisce (span da oscurare, decisioni).
        Senza Sistema 2 (spento, non installato, errori) tutti gli span restano: i dubbi restano oscurati.
        `known`: firme di propagazione delle parole gia' oscurate nel documento (domande superflue, vedi Sistema 2)."""
        if self.system2 is None:
            return spans, []
        try:
            kept, decisions = self.system2.resolve(text, spans, settings, cancel, known=known)
        except CancelledError:
            raise
        except Exception as e:
            self.log(f"Avviso: Sistema 2 non riuscito ({type(e).__name__}: {e}): i casi dubbi restano oscurati.")
            return spans, []
        if self.info.get("system2") is not None:
            self.info["system2"] = self.system2.info()
        return kept, decisions

    def resolve_doubts_many(self, items, settings, cancel=None, known=None):
        """Come resolve_doubts per piu' testi insieme [(testo, span)]: i dubbi di tutti i testi vanno al Sistema 2 in
        un'unica coda invece che un testo alla volta (turno 26). Restituisce [(span da oscurare, decisioni)]."""
        if self.system2 is None:
            return [(spans, []) for _t, spans in items]
        try:
            out = self.system2.resolve_many(items, settings, cancel, known=known)
        except CancelledError:
            raise
        except Exception as e:
            self.log(f"Avviso: Sistema 2 non riuscito ({type(e).__name__}: {e}): i casi dubbi restano oscurati.")
            return [(spans, []) for _t, spans in items]
        if self.info.get("system2") is not None:
            self.info["system2"] = self.system2.info()
        return out

    def close(self):
        """Chiusura ordinata (fine del demone): ferma il server locale del Sistema 2 e il processo vocale."""
        for part in (self.system2, self.speech):
            if part is not None:
                try:
                    part.stop()
                except Exception:
                    pass
        self._text_pool.shutdown(wait=False)
        self._ocr_pool.shutdown(wait=False)

    @staticmethod
    def _pf_has_onnx():
        pf_path = os.path.join(common.MODELS_DIR, "privacy-filter")
        for name in ("model_q4.onnx", "model_quantized.onnx", "model_q4f16.onnx", "model.onnx"):
            if os.path.isfile(os.path.join(pf_path, "onnx", name)) or os.path.isfile(os.path.join(pf_path, name)):
                return True
        return False

    def _load_privacy_filter(self):
        """Carica il Privacy Filter (ONNX ufficiale OpenAI, senza GIL) con la prova sul testo di controllo."""
        pf_path = os.path.join(common.MODELS_DIR, "privacy-filter")
        if not os.path.isdir(pf_path) or not os.listdir(pf_path):
            raise FileNotFoundError(f"Modello locale non trovato in {pf_path}")
        if not self._pf_has_onnx():
            raise FileNotFoundError(f"Nessun modello ONNX del Privacy Filter in {pf_path} (dalla 2.00 Germano usa solo "
                                    "ONNX Runtime: il ripiego PyTorch non esiste piu').")
        from . import engine_onnx
        t = time.time()
        self.log("Caricamento modello Privacy Filter 1.5B (ONNX Runtime, 100% offline)...")
        clf = engine_onnx.OnnxPrivacyFilter(pf_path, threads=self._text_threads[0])
        found = clf.predict([SELF_TEST_TEXT])[0]
        if not found:
            raise RuntimeError("la prova del Privacy Filter ONNX non ha riconosciuto nessun dato di controllo")
        self.pf_onnx = clf
        self.precision = clf.quant_label
        if self.info:
            self.info["privacy_filter"] = True
            self.info["privacy_filter_onnx"] = True
            self.info["precision"] = self.precision
        self.log(f"Privacy Filter ONNX pronto in {time.time() - t:.1f}s ({os.path.basename(clf.onnx_path)}, "
                 f"prova superata: {len(found)} dati nel testo di controllo).")

    def _ensure_privacy_filter(self, settings):
        """Privacy Filter riattivato nelle impostazioni (o chiesto da un client) dopo un avvio senza: si carica ora."""
        if self.pf_onnx is not None or not bool(settings.get("enable_model_velvet", True)):
            return
        with self._load_lock:
            if self.pf_onnx is None:
                self._load_privacy_filter()

    def _ensure_gliner2(self, settings):
        """GLiNER2-PII riattivato nelle impostazioni dopo un avvio senza: si carica su richiesta."""
        if self.gliner2_onnx is not None or not bool(settings.get("enable_model_gliner2", True)):
            return
        gl_path = os.path.join(common.MODELS_DIR, "gliner2-pii")
        if not (os.path.isdir(gl_path) and os.listdir(gl_path)):
            return
        with self._load_lock:
            if self.gliner2_onnx is None:
                box = {}
                self._load_gliner2_onnx(gl_path, self._text_threads[2], box)
                if box.get("clf") is not None:
                    self.gliner2_onnx = box["clf"]
                    if self.info:
                        self.info["gliner2_pii"] = True
                elif box.get("error") is not None:
                    raise RuntimeError(f"GLiNER2-PII non si carica: {box['error']}")

    # ------------------------------------------------------------------ inferenza testo
    def classify_many(self, texts, settings, cancel=None):
        """Per ogni testo restituisce gli span grezzi dei modelli: [(start, end, gruppo, score)]."""
        cancel = cancel or NO_CANCEL
        results = [[] for _ in texts]
        self._ensure_privacy_filter(settings)
        self._ensure_gliner2(settings)
        want_pf = bool(settings.get("enable_model_velvet", True))
        want_ita = bool(settings.get("enable_model_italian_ner", True))
        want_gl = bool(settings.get("enable_model_gliner2", True))
        use_pf = want_pf and self.pf_onnx is not None
        use_ita = want_ita and self.ita_onnx is not None
        use_gl = want_gl and self.gliner2_onnx is not None
        # Un modello attivo nelle impostazioni non viene mai saltato in silenzio.
        missing = [name for name, want, use in (("Privacy Filter", want_pf, use_pf),
                                                ("Italian NER", want_ita, use_ita),
                                                ("GLiNER2-PII", want_gl, use_gl))
                   if want and not use]
        if missing:
            raise RuntimeError(f"{' e '.join(missing)} attivo nelle impostazioni ma non caricato nel motore: testo non "
                               "analizzato per sicurezza. Riavvia il motore dalla Dashboard (oppure disattiva il "
                               "modello nelle Impostazioni, profilo PD, per proseguire senza).")
        if not (use_pf or use_ita or use_gl):
            return results
        thr = float(settings.get("ai_threshold", 0.0) or 0.0)
        custom_raw = str(settings.get("custom_pii_labels") or "").strip() if use_gl else ""
        flags = f"{int(use_pf)}{int(use_ita)}{int(use_gl)}|{custom_raw}"

        pending = []
        for ti, text in enumerate(texts):
            if not isinstance(text, str) or not text.strip():
                continue
            text = common.no_lone_surrogates(text)       # i tokenizer rifiutano i surrogati isolati (TypeError)
            for a, b, klo, khi in make_chunks(text):
                chunk = text[a:b]
                if not chunk.strip():
                    continue
                key = hashlib.sha1((flags + "\x00" + chunk).encode("utf-8", "surrogatepass")).hexdigest()
                with self._cache_lock:
                    cached = self._cache.get(key)
                    if cached is not None:
                        self._cache.move_to_end(key)
                if cached is not None:
                    self._emit(results[ti], cached, a, klo, khi, thr)
                else:
                    pending.append((ti, a, klo, khi, chunk, key))

        batch = 8
        for i in range(0, len(pending), batch):
            cancel.check()
            group = pending[i:i + batch]
            chunks = [g[4] for g in group]
            empty = [[] for _ in chunks]
            # Un lotto alla volta, con precedenza alle richieste interattive (Proxy, Harness, client della rete): una
            # richiesta interattiva aspetta al massimo il lotto in corso di un documento in coda.
            with self._text_lock:
                if self._text_parallel:
                    futs = [self._text_pool.submit(self.pf_onnx.predict, chunks) if use_pf else None,
                            self._text_pool.submit(self.ita_onnx.predict, chunks) if use_ita else None,
                            self._text_pool.submit(self.gliner2_onnx.predict, chunks, custom_raw, 0.55, 0.45)
                            if use_gl else None]
                    pf_out, ita_out, gl_out = [f.result() if f is not None else empty for f in futs]
                else:
                    pf_out = self.pf_onnx.predict(chunks) if use_pf else empty
                    ita_out = self.ita_onnx.predict(chunks) if use_ita else empty
                    gl_out = self.gliner2_onnx.predict(chunks, custom_raw, 0.55, 0.45) if use_gl else empty

            for (ti, a, klo, khi, chunk, key), po, io, go in zip(group, pf_out, ita_out, gl_out):
                spans = []
                for src, rows in enumerate((po, io, go)):
                    for r in rows or []:
                        spans.append((int(r["start"]), int(r["end"]), str(r.get("entity_group", "PII")),
                                      float(r.get("score", 0.0)), src))
                with self._cache_lock:
                    self._cache[key] = spans
                    if len(self._cache) > self._cache_max:
                        self._cache.popitem(last=False)
                self._emit(results[ti], spans, a, klo, khi, thr)
        return results

    @staticmethod
    def _emit(out, spans, offset, klo, khi, thr):
        for s, e, g, sc, src in spans:
            gs = s + offset
            if gs < klo or gs >= khi:
                continue
            if sc < (max(thr, ITA_MIN_SCORE) if src == 1 else thr):
                continue
            out.append((gs, e + offset, g, sc))

    def clear_cache(self):
        with self._cache_lock:
            self._cache.clear()

    # ------------------------------------------------------------------ OCR
    @staticmethod
    def _run_rapid(engine, lock, img_rgb, rec_only=False):
        """[(riquadro a 4 punti, testo, confidenza)] di un motore RapidOCR; rec_only: l'immagine e' gia' una riga."""
        if engine is None:
            return []
        with lock:
            # RapidOCR CONSERVA nell'oggetto i valori passati a una chiamata (update_params): dopo una lettura «solo
            # riconoscimento» (verso della pagina, verifica dei codici) una chiamata senza parametri restava senza
            # rilevamento delle righe e non restituiva piu' nulla, cioe' dalla prima pagina ruotata in poi il lettore
            # primario usciva in silenzio dall'ensemble. Ogni chiamata indica quindi tutti e tre i passi.
            if rec_only:
                res = engine(img_rgb, use_det=False, use_cls=False, use_rec=True)
            else:
                res = engine(img_rgb, use_det=True, use_cls=True, use_rec=True)
        if not res or not getattr(res, "txts", None):
            return []
        scores = getattr(res, "scores", None) or [1.0] * len(res.txts)
        if rec_only:
            return [(None, str(t), float(s)) for t, s in zip(res.txts, scores)]
        if getattr(res, "boxes", None) is None:
            return []
        out = []
        for box, txt, sc in zip(res.boxes, res.txts, scores):
            if not txt or not str(txt).strip():
                continue
            out.append(([[float(p[0]), float(p[1])] for p in box], str(txt), float(sc)))
        return out

    @staticmethod
    def _merge_ocr_results(primary, extra):
        """Fonde le righe di due motori: tiene tutte quelle del primario e aggiunge quelle del secondo che non sono
        doppioni (stesso riquadro e stesso testo)."""
        if not primary:
            return list(extra or [])
        if not extra:
            return list(primary)

        def _bbox(pts):
            xs = [float(p[0]) for p in pts]
            ys = [float(p[1]) for p in pts]
            return min(xs), min(ys), max(xs), max(ys)

        def _norm(s):
            return "".join(c.lower() for c in str(s) if c.isalnum())

        def _iou(a, b):
            ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
            iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
            inter = ix * iy
            if inter <= 0:
                return 0.0
            aa = max(1.0, (a[2] - a[0]) * (a[3] - a[1]))
            ab = max(1.0, (b[2] - b[0]) * (b[3] - b[1]))
            return inter / min(aa, ab)

        r_meta = [(_bbox(b), _norm(t)) for b, t, _ in primary]
        merged = list(primary)
        for box, txt, conf in extra:
            et = _norm(txt)
            if not et:
                continue
            eb = _bbox(box)
            dup = False
            for rb, rt in r_meta:
                if _iou(eb, rb) >= 0.45 and (et == rt or et in rt):
                    dup = True
                    break
            if not dup:
                merged.append((box, txt, conf))
                r_meta.append((eb, et))
        return merged

    def _verify_codes(self, img_rgb, results, cancel=None):
        """Verifica dei codici: le righe con una sequenza alfanumerica lunga vengono rilette dal riconoscitore piu'
        grande (PP-OCRv6 medium); se legge un testo diverso, la sua lettura si AGGIUNGE (stesso riquadro), cosi'
        l'analisi vede entrambe le versioni e oscura il dato in ogni caso."""
        if self.verify_ocr is None or not results:
            return results
        seen, extra = set(), []
        for box, txt, _conf in results:
            if len(seen) >= VERIFY_MAX_LINES:
                break
            if not _CODE_RE.search(txt):
                continue
            key = tuple(int(round(v / 8.0)) for p in box[:4] for v in p)
            if key in seen:
                continue
            seen.add(key)
            try:
                got = self._run_rapid(self.verify_ocr, self._verify_lock, _crop_quad(img_rgb, box), rec_only=True)
            except Exception as e:
                self.log(f"Avviso: verifica dei codici non riuscita su una riga ({type(e).__name__}: {e}).")
                continue
            if got and got[0][1].strip():
                extra.append((box, got[0][1], got[0][2]))
        return self._merge_ocr_results(results, extra) if extra else results

    def _ocr_once(self, img_rgb, mode):
        m = str(mode or "ensemble").lower()
        if m == "rapidocr":
            return self._run_rapid(self.rapid_ocr, self._rapid_lock, img_rgb) if self.rapid_ocr is not None \
                else self._run_rapid(self.second_ocr, self._second_lock, img_rgb)
        if m in ("secondario", "easyocr"):
            return self._run_rapid(self.second_ocr, self._second_lock, img_rgb) if self.second_ocr is not None \
                else self._run_rapid(self.rapid_ocr, self._rapid_lock, img_rgb)
        # ensemble: i due motori in parallelo sullo stesso fotogramma (ONNX Runtime rilascia il GIL), poi la verifica
        if self.rapid_ocr is not None and self.second_ocr is not None:
            high = is_interactive()

            def _second():
                with interactive_scope(high):
                    return self._run_rapid(self.second_ocr, self._second_lock, img_rgb)

            fut = self._ocr_pool.submit(_second)
            first = self._run_rapid(self.rapid_ocr, self._rapid_lock, img_rgb)
            merged = self._merge_ocr_results(first, fut.result())
        elif self.rapid_ocr is not None:
            merged = self._run_rapid(self.rapid_ocr, self._rapid_lock, img_rgb)
        else:
            merged = self._run_rapid(self.second_ocr, self._second_lock, img_rgb)
        return self._verify_codes(img_rgb, merged)

    def _page_rotation(self, img_rgb, results):
        """Quarti di giro antiorari (np.rot90) che raddrizzano la pagina: 0 (gia' dritta), 1, 2 o 3 (2.00, MOT-05).
        Pagina di lato: la maggior parte del testo sta in riquadri alti e stretti; il verso (90 o 270) si decide
        rileggendo alcune righe nei due versi. Pagina capovolta: il classificatore dell'orientamento delle righe
        (gia' incluso) la segnala a costo quasi nullo e la rilettura lo conferma."""
        eng, lock = (self.rapid_ocr, self._rapid_lock) if self.rapid_ocr is not None else (self.second_ocr, self._second_lock)
        lines = [(box, txt) for box, txt, _c in results if len(str(txt).strip()) >= 6]
        if eng is None or len(lines) < 3:
            return 0
        total = sum(len(t) for _b, t in lines)
        tall = sum(len(t) for b, t in lines if _quad_wh(b)[1] > 1.5 * _quad_wh(b)[0])
        sideways = tall >= 0.6 * total
        sample = sorted(lines, key=lambda x: -len(x[1]))[:ORIENT_SAMPLES]
        crops = [_crop_quad(img_rgb, b) for b, _t in sample]
        if not sideways:
            try:                                    # filtro economico: classificatore 0/180 delle righe
                with lock:
                    cls = eng._load_cls_model()(crops)
                flipped = sum(1 for lab, sc in (cls.cls_res or []) if str(lab) == "180" and float(sc) >= 0.9)
                if flipped * 2 <= len(crops):
                    return 0
            except Exception:
                pass                                # senza classificatore decide la rilettura qui sotto

        def score(crop):
            got = self._run_rapid(eng, lock, crop, rec_only=True)
            return got[0][2] if got and got[0][1].strip() else 0.0

        up = down = 0
        for crop in crops[:6]:
            a, b = score(crop), score(crop[::-1, ::-1].copy())
            if b > a + 0.08:
                down += 1
            elif a > b + 0.08:
                up += 1
        if sideways:
            # il ritaglio di una riga verticale e' ruotato di 90 gradi antiorari: se si legge cosi', la pagina va
            # ruotata di un quarto di giro antiorario; se si legge capovolto, di tre
            return 3 if down > up else 1
        return 2 if down > up and down >= 2 else 0

    def ocr(self, img_rgb, mode="ensemble"):
        """Righe lette su un'immagine numpy RGB: OcrResult [(riquadro a 4 punti, testo, confidenza)].
        `mode`: 'ensemble' (PP-OCRv5 + PP-OCRv6 small in parallelo, poi verifica dei codici), 'rapidocr' (solo il
        primario, veloce), 'secondario' (solo PP-OCRv6 small). Una pagina ruotata di 90, 180 o 270 gradi viene
        raddrizzata e riletta: i riquadri tornano nelle coordinate dell'immagine ricevuta, con i punti nell'ordine di
        lettura, e `rotation` dice di quanti quarti di giro era ruotata."""
        import numpy as np
        if self.ocr_reader is None:
            return OcrResult()
        first = self._ocr_once(img_rgb, mode)
        out = OcrResult(first)
        try:
            k = self._page_rotation(img_rgb, first)
        except Exception as e:
            self.log(f"Avviso: orientamento della pagina non determinato ({type(e).__name__}: {e}).")
            k = 0
        if k:
            h, w = img_rgb.shape[:2]
            again = self._ocr_once(np.ascontiguousarray(np.rot90(img_rgb, k)), mode)
            if sum(len(t) for _b, t, _c in again) >= 0.8 * sum(len(t) for _b, t, _c in first):
                out = OcrResult(([[float(v) for v in _unrotate_point(p[0], p[1], k, w, h)] for p in box], txt, conf)
                                for box, txt, conf in again)
                out.rotation = k
        return out

    # ------------------------------------------------------------------ visione
    def detect_faces(self, img_rgb):
        """Riquadri (x0, y0, x1, y1, score) dei volti, con margine del 15%. Piu' scale (2.00): YuNet riconosce volti
        fra circa 10 e 300 pixel, quindi l'immagine viene analizzata a risoluzione piena (fino a 3200 pixel di lato),
        a 1600 e ridotta a meta' e a un quarto: cosi' si trovano sia i volti piccoli di una foto di gruppo sia il
        primo piano che riempie l'immagine. I riquadri delle diverse scale si uniscono senza doppioni."""
        import cv2
        from .engine_onnx import _nms
        det = self._need_vision(self._face, "faces", "Volti")
        h, w = img_rgb.shape[:2]
        longest = max(h, w)
        sides = {min(longest, 1600)}
        if longest > 1600:
            sides.add(min(longest, 3200))
        for div in (2, 4):
            if min(longest, 1600) // div >= 160:
                sides.add(min(longest, 1600) // div)
        if longest < 640:                                # immagini piccole: anche ingrandite (volti sotto i 10 pixel)
            sides.add(longest * 2)
        found = []
        with self._face_lock:
            for side in sorted(sides, reverse=True):
                scale = side / float(longest)
                if abs(scale - 1.0) < 1e-6:
                    img = img_rgb
                else:
                    img = cv2.resize(img_rgb, (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
                                     interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
                bgr = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
                det.setInputSize((bgr.shape[1], bgr.shape[0]))
                _, faces = det.detect(bgr)
                for f in (faces if faces is not None else []):
                    x, y, fw, fh = (float(f[0]) / scale, float(f[1]) / scale, float(f[2]) / scale, float(f[3]) / scale)
                    found.append((x, y, x + fw, y + fh, float(f[-1])))
        out = []
        for x0, y0, x1, y1, sc in _nms(found, 0.4):
            mx, my = (x1 - x0) * 0.15, (y1 - y0) * 0.15
            out.append((x0 - mx, y0 - my, x1 + mx, y1 + my, sc))
        return out

    def detect_signatures(self, pil_img):
        return self._vision_detect(self._sig, "signatures", "Firme", pil_img)

    def detect_plates(self, pil_img):
        return self._vision_detect(self._plate, "plates", "Targhe nelle immagini", pil_img)
