"""Immagini: oscuramento di volti, firme, targhe e testo personale letto via OCR.

- Risoluzione originale preservata (v0.50 riesportava a 72 dpi).
- Orientamento EXIF applicato prima del rilevamento (foto da smartphone).
- Pagine scansionate di lato o capovolte (2.00, MOT-05): il motore le raddrizza prima dell'OCR e i riquadri delle
  righe arrivano con i 4 punti nell'ordine di lettura; qui la posizione di un dato dentro la riga si calcola lungo la
  direzione del testo (non piu' lungo l'asse X), e volti, firme e targhe vengono cercati anche sulla pagina dritta.
- Fail-closed uniforme (2.00, MOT-02/MOT-03): un rilevatore attivo ma non disponibile ferma il documento con un errore
  chiaro; un ensemble OCR ridotto a un solo motore viene annotato nel registro del documento (errore con
  «ensemble_strict», imposto dal profilo PA).
- Metadati EXIF/GPS/XMP rimossi; TIFF multipagina e GIF animate elaborati frame per frame.
"""
import io
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor

from .. import common
from ..analyzer import Unit

MIN_SIDE = 48
_ALLOWED_TIFF_COMPRESSION = {"tiff_lzw", "group4", "tiff_adobe_deflate", "raw", "packbits", "jpeg"}
_RENDER_INFO = {"transparency", "duration", "loop", "disposal", "blend", "background"}
# Volti, firme, targhe e OCR di un'immagine sono modelli indipendenti (ognuno con il proprio lock nel motore): girano
# in parallelo (turno 26; prima uno dopo l'altro). Con il motore remoto (modalita' Client) partono insieme le quattro
# richieste al Germano Server.
PARALLEL_VISION = True
_POOL = []
_POOL_LOCK = threading.Lock()


def _pool():
    with _POOL_LOCK:
        if not _POOL:
            _POOL.append(ThreadPoolExecutor(max_workers=4, thread_name_prefix="visione"))
        return _POOL[0]


def _vision_tasks(ctx, img_rgb, allow_plates):
    """Volti, firme e targhe attivi nelle impostazioni, da eseguire su un'immagine."""
    s = ctx.settings
    eng = ctx.engine
    tasks = []
    if s.get("enable_faces", True):
        tasks.append(("faces", eng.detect_faces, img_rgb))
    if s.get("enable_signatures", True) or (allow_plates and s.get("enable_plate_vision", True)):
        from PIL import Image
        if s.get("enable_signatures", True):
            tasks.append(("signatures", eng.detect_signatures, Image.fromarray(img_rgb)))
        if allow_plates and s.get("enable_plate_vision", True):
            tasks.append(("plates", eng.detect_plates, Image.fromarray(img_rgb)))
    return tasks


def _run_tasks(tasks, out):
    """Esegue i modelli (in parallelo se sono piu' di uno) e riempie `out`. Un rilevatore attivo ma non disponibile
    (engine.ModelUnavailable) diventa un errore del documento: mai un'immagine «elaborata» senza oscuramenti."""
    from . import ProcessingError
    from ..engine import ModelUnavailable, interactive_scope, is_interactive
    try:
        if not PARALLEL_VISION or len(tasks) < 2:
            for kind, fn, arg in tasks:
                out[kind] = fn(arg)
            return out
        high = is_interactive()

        def run(fn, arg):
            with interactive_scope(high):        # la precedenza della richiesta vale anche nei thread della visione
                return fn(arg)
        futures = [(kind, _pool().submit(run, fn, arg)) for kind, fn, arg in tasks]
        first_error = None
        for kind, fut in futures:                # si aspettano tutti; il primo errore (nell'ordine di prima) risale
            try:
                out[kind] = fut.result()
            except BaseException as e:           # noqa: BLE001
                if first_error is None:
                    first_error = e
        if first_error is not None:
            raise first_error
        return out
    except ModelUnavailable as e:
        raise ProcessingError(str(e)) from None


def _ocr_status(eng, mode):
    fn = getattr(eng, "ocr_status", None)
    try:
        return fn(mode) if fn is not None else {"complete": True, "reason": ""}
    except Exception:
        return {"complete": True, "reason": ""}


def scan_image(ctx, img_rgb, allow_plates=True, allow_ocr=True):
    """Prima fase: i modelli di visione sull'immagine, senza analisi del testo ne' voci di audit.
    Restituisce {"faces": [...], "signatures": [...], "plates": [...], "ocr": [...] | None}."""
    s = ctx.settings
    eng = ctx.engine
    tasks = _vision_tasks(ctx, img_rgb, allow_plates)
    if allow_ocr and s.get("enable_ocr", True):
        if getattr(eng, "ocr_reader", None) is None:
            # Un modello attivo nelle impostazioni non viene mai saltato in silenzio (come Privacy Filter e Italian
            # NER): senza OCR il testo di una scansione uscirebbe in chiaro senza che nessuno se ne accorga. Prima
            # l'immagine veniva elaborata lo stesso, solo con volti, firme e targhe.
            from . import ProcessingError
            raise ProcessingError(
                "OCR attivo nelle impostazioni ma non disponibile su questo motore: il testo delle immagini e delle "
                "scansioni non puo' essere controllato. Reinstalla Germano (o aggiorna il Germano Server che esegue "
                "il motore) oppure disattiva «OCR» nelle Impostazioni (profilo PD) per proseguire senza.")
        ocr_mode = s.get("ocr_mode") or "ensemble"
        status = _ocr_status(eng, ocr_mode)
        if not status.get("complete", True):
            # 2.00 (MOT-03): l'ensemble ridotto a un solo motore non passa piu' in silenzio
            from . import ProcessingError
            why = status.get("reason") or "un motore non disponibile"
            if s.get("ensemble_strict", False):
                raise ProcessingError(
                    f"OCR in ensemble richiesto ma non completo ({why}). Con «ensemble_strict» attivo (profilo PA) le "
                    "immagini non vengono lette da un solo motore: reinstalla Germano (o aggiorna il Germano Server "
                    "che esegue il motore) oppure scegli un solo motore OCR nelle Impostazioni (profilo PD).")
            ctx.note(f"OCR: ensemble ridotto ({why}); le immagini e le scansioni sono lette da un solo motore.")
        tasks.append(("ocr", lambda im, m=ocr_mode: _call_ocr(eng, im, m), img_rgb))
    out = _run_tasks(tasks, {"faces": [], "signatures": [], "plates": [], "ocr": None})
    k = int(getattr(out.get("ocr"), "rotation", 0) or 0)
    if k:
        # 2.00 (MOT-05): pagina di lato o capovolta. L'OCR l'ha gia' raddrizzata; volti, firme e targhe si cercano
        # ANCHE sulla pagina dritta (i rilevatori non sono invarianti alla rotazione) e i riquadri tornano nelle
        # coordinate dell'immagine originale, in aggiunta a quelli trovati cosi' com'era.
        import numpy as np
        from ..engine import unrotate_box
        h, w = img_rgb.shape[:2]
        up = np.ascontiguousarray(np.rot90(img_rgb, k))
        again = _run_tasks(_vision_tasks(ctx, up, allow_plates), {"faces": [], "signatures": [], "plates": []})
        for kind in ("faces", "signatures", "plates"):
            out[kind] = list(out[kind] or []) + [unrotate_box(b, k, w, h) for b in again[kind] or []]
        out["rotation"] = k
    return out


def regions_from_scans(ctx, items):
    """Seconda fase per una o piu' immagini [(scansione, ocr_areas)]: voci di audit della visione (immagine per
    immagine, nell'ordine volti, firme, targhe) e UNA sola analisi del testo letto dall'OCR di tutte le immagini
    (lotto unico: piu' veloce e con la propagazione dei dati fra le pagine). Restituisce le regioni di ogni immagine."""
    out, segs_all, owners = [], [], []
    for k, (scan, areas) in enumerate(items):
        regions = []
        for kind, label, word, entity in (("faces", "[VOLTO]", "[VOLTO OSCURATO]", "BIOMETRIC_FACE"),
                                          ("signatures", "[FIRMA]", "[FIRMA AUTOGRAFA]", "SIGNATURE"),
                                          ("plates", "[TARGA]", "[TARGA VEICOLO]", "LICENSE_PLATE")):
            for x0, y0, x1, y1, sc in scan.get(kind) or []:
                regions.append((x0, y0, x1, y1, label))
                ctx.audit_add(word, label, entity, sc)
        out.append(regions)
        if scan.get("ocr") is not None:
            for seg in _ocr_segments(scan["ocr"], areas):
                segs_all.append(seg)
                owners.append(k)
    if segs_all:
        for k, regs in zip(owners, _regions_per_segment(ctx, segs_all)):
            out[k].extend(regs)
    return out


def find_regions(ctx, img_rgb, allow_plates=True, allow_ocr=True, ocr_areas=None):
    """Regioni da oscurare (x0, y0, x1, y1, etichetta) in coordinate pixel.
    `ocr_areas`: se indicato, l'OCR considera solo il testo che cade in queste aree (pixel)."""
    if ctx.engine is None or not ctx.anonymize:
        return []
    scan = scan_image(ctx, img_rgb, allow_plates, allow_ocr)
    return regions_from_scans(ctx, [(scan, ocr_areas)])[0]


def _in_areas(box, areas):
    x0, y0, x1, y1 = box
    a = max(1.0, (x1 - x0) * (y1 - y0))
    for ax0, ay0, ax1, ay1 in areas:
        ix = max(0.0, min(x1, ax1) - max(x0, ax0))
        iy = max(0.0, min(y1, ay1) - max(y0, ay0))
        if ix * iy >= 0.5 * a:
            return True
    return False


_NARROW_GLYPHS = set(" ijlI.,:;'!|ft")
_SEMI_GLYPHS = set("r-()[]/\"")
_WIDE_GLYPHS = set("mwMW")


def _glyph_weight(c):
    """Larghezza tipica di un carattere in un font proporzionale (in em, valori di Arial/Helvetica)."""
    if c in _NARROW_GLYPHS:
        return 0.28
    if c in _SEMI_GLYPHS:
        return 0.33
    if c in _WIDE_GLYPHS:
        return 0.83
    if c.isupper():
        return 0.68
    return 0.56


def _span_x(text, s, e, x0, x1):
    """Posizione orizzontale di text[s:e] dentro il riquadro OCR di tutta la riga. Si prende l'unione di due stime:
    a caratteri uguali (esatta con i font a larghezza fissa) e pesata sulla larghezza tipica dei glifi (font
    proporzionali). Con la sola prima, dopo un'etichetta stretta come 'Codice fiscale:' le maiuscole e le cifre del
    dato restavano in parte scoperte (es. le prime due lettere del codice fiscale)."""
    n = max(1, len(text))
    w = x1 - x0
    cw = w / n
    weights = [_glyph_weight(c) for c in text]
    total = sum(weights) or 1.0
    left = min(cw * s, sum(weights[:s]) / total * w) - cw * 0.8
    right = max(cw * e, sum(weights[:e]) / total * w) + cw * 0.8
    return max(x0, x0 + left), min(x1, x0 + right)


def _ocr_segments(results, areas=None):
    """Righe lette dall'OCR [(riquadro, testo, 4 punti)], solo quelle che cadono nelle aree indicate (se ce ne sono)."""
    segs = []
    for box, text, _conf in results or []:
        if not text or not text.strip():
            continue
        xs = [float(p[0]) for p in box]
        ys = [float(p[1]) for p in box]
        bb = (min(xs), min(ys), max(xs), max(ys))
        if areas is not None and not _in_areas(bb, areas):
            continue
        quad = [(float(p[0]), float(p[1])) for p in box[:4]] if len(box) >= 4 else None
        segs.append((bb, text, quad))
    return segs


def _span_region(bb, quad, text, s, e):
    """Rettangolo (x0, y0, x1, y1) che copre text[s:e] dentro una riga letta dall'OCR.
    I 4 punti del riquadro sono nell'ordine di lettura (in alto a sinistra, in alto a destra, in basso a destra, in
    basso a sinistra del testo): la posizione del dato si calcola lungo il lato superiore e quello inferiore, quindi
    vale per le righe orizzontali, inclinate, verticali e capovolte (2.00, MOT-05: prima si ripartiva sempre lungo
    l'asse X e, su una riga verticale, la fascia copriva una striscia sottile su tutta l'altezza invece del dato).
    Riga alta e stretta di cui non si conosce il verso (motore di una versione precedente, che non raddrizza): si
    copre l'intervallo contato da entrambe le estremita'."""
    x0, y0, x1, y1 = bb
    n = max(1, len(text))
    if (e - s) >= n * 0.6 or quad is None:
        if quad is None and (e - s) < n * 0.6:
            rx0, rx1 = _span_x(text, s, e, x0, x1)
            pad = (y1 - y0) * 0.08
            return rx0, y0 - pad, rx1, y1 + pad
        pad = min(x1 - x0, y1 - y0) * 0.08
        horizontal = (x1 - x0) >= (y1 - y0)
        return (x0, y0 - pad, x1, y1 + pad) if horizontal else (x0 - pad, y0, x1 + pad, y1)
    (ax, ay), (bx, by), (cx, cy), (dx, dy) = quad
    along = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5       # lunghezza del lato lungo cui corre il testo
    across = ((dx - ax) ** 2 + (dy - ay) ** 2) ** 0.5
    f0, f1 = _span_x(text, s, e, 0.0, 1.0)                 # frazioni lungo la riga, con il margine di sicurezza
    spans = [(f0, f1)]
    if across > 1.5 * along:
        # riquadro alto e stretto con i punti nell'ordine dell'immagine: il testo corre lungo il lato lungo (a->d),
        # in un verso che non conosciamo
        (bx, by), (dx, dy) = (dx, dy), (bx, by)
        along, across = across, along
        spans = [(f0, f1), (1.0 - f1, 1.0 - f0)]
    xs, ys = [], []
    for g0, g1 in spans:
        for f in (g0, g1):
            xs += [ax + (bx - ax) * f, dx + (cx - dx) * f]
            ys += [ay + (by - ay) * f, dy + (cy - dy) * f]
    pad = across * 0.08
    if abs(bx - ax) >= abs(by - ay):                       # testo prevalentemente orizzontale: margine in verticale
        return max(x0, min(xs)), min(ys) - pad, min(x1, max(xs)), max(ys) + pad
    return min(xs) - pad, max(y0, min(ys)), max(xs) + pad, min(y1, max(ys))


def _regions_per_segment(ctx, segs):
    """Analizza il testo delle righe OCR (una sola chiamata) e restituisce, riga per riga, i riquadri dei dati."""
    units = [Unit(seg[1], ocr=True) for seg in segs]
    res = ctx.analyze(units)
    out = []
    for seg, reps in zip(segs, res):
        bb, text = seg[0], seg[1]
        quad = seg[2] if len(seg) > 2 else None
        regions = []
        for s, e, label in reps:
            rx0, ry0, rx1, ry1 = _span_region(bb, quad, text, s, e)   # posizione stimata, con margine di sicurezza
            regions.append((rx0, ry0, rx1, ry1, label))
        out.append(regions)
    return out


def _call_ocr(eng, img_rgb, mode="ensemble"):
    try:
        return eng.ocr(img_rgb, mode=mode)
    except TypeError:
        return eng.ocr(img_rgb)


def ocr_regions(ctx, img_rgb, areas=None):
    """Legge il testo con l'OCR, lo analizza e restituisce i riquadri delle sole parti personali."""
    mode = (ctx.settings or {}).get("ocr_mode") or "ensemble"
    segs = _ocr_segments(_call_ocr(ctx.engine, img_rgb, mode), areas)
    if not segs:
        return []
    return [r for regions in _regions_per_segment(ctx, segs) for r in regions]


def draw_regions(img, regions):
    from PIL import ImageDraw, ImageFont
    d = ImageDraw.Draw(img)
    black = (0, 0, 0, 255) if img.mode == "RGBA" else (0, 0, 0)
    white = (255, 255, 255, 255) if img.mode == "RGBA" else (255, 255, 255)
    for x0, y0, x1, y1, label in regions:
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1, y1 = min(img.width, int(round(x1))), min(img.height, int(round(y1)))
        if x1 <= x0 or y1 <= y0:
            continue
        d.rectangle([x0, y0, x1 - 1, y1 - 1], fill=black)
        h, w = y1 - y0, x1 - x0
        size = int(min(h * 0.6, (w / max(1, len(label))) * 1.7))
        if size >= 8:
            try:
                font = ImageFont.load_default(size=size)
                tw = d.textlength(label, font=font)
                if tw <= w:
                    d.text((x0 + (w - tw) / 2, y0 + (h - size) / 2), label, fill=white, font=font)
            except Exception:
                pass


def _has_alpha(im):
    return im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info)


def _back_to_mode(img, orig_mode):
    if orig_mode == "1":
        return img.convert("L").point(lambda v: 255 if v > 127 else 0, "1")
    if orig_mode in ("L", "LA"):
        return img.convert(orig_mode)
    return img


MAX_FRAMES = 300
MAX_TOTAL_PIXELS = 200_000_000


def _prepare_frames(im, ctx, single_transpose=True):
    """Prima fase: fotogrammi da modificare e visione su ciascuno (l'analisi del testo letto avviene dopo)."""
    from PIL import ImageOps
    import numpy as np
    from . import ProcessingError
    n = getattr(im, "n_frames", 1) or 1
    if n > MAX_FRAMES:
        raise ProcessingError(f"Immagine animata o multi-pagina con troppi fotogrammi ({n}, massimo {MAX_FRAMES}).")
    frames = []
    total_px = 0
    for i in range(n):
        ctx.check()
        if n > 1:
            im.seek(i)
            ctx.report(f"immagine, fotogramma {i + 1}/{n}")
            fr = im.copy()
        else:
            fr = ImageOps.exif_transpose(im) if single_transpose else im.copy()
        px = fr.size[0] * fr.size[1]
        total_px += px
        if total_px > MAX_TOTAL_PIXELS:
            raise ProcessingError("Immagine multi-fotogramma troppo grande: limite di memoria di sicurezza superato.")
        orig_mode = fr.mode
        work = fr.convert("RGBA") if _has_alpha(fr) else fr.convert("RGB")
        scan = None
        if min(work.size) >= MIN_SIDE and ctx.engine is not None and ctx.anonymize:
            scan = scan_image(ctx, np.array(work.convert("RGB")))
        frames.append({"work": work, "mode": orig_mode, "scan": scan, "regions": [], "pixels": px})
    return frames


def _analyze_frames(ctx, frames):
    """Testo letto dall'OCR di tutti i fotogrammi indicati (anche di immagini diverse): un'unica analisi."""
    todo = [f for f in frames if f["scan"] is not None]
    if todo:
        for f, regions in zip(todo, regions_from_scans(ctx, [(f["scan"], None) for f in todo])):
            f["regions"] = regions


def _finish_frames(frames):
    out, total = [], 0
    for f in frames:
        if f["regions"]:
            draw_regions(f["work"], f["regions"])
            total += len(f["regions"])
        out.append(_back_to_mode(f["work"], f["mode"]))
    return out, total


def _anonymize_frames(im, ctx, single_transpose=True):
    frames = _prepare_frames(im, ctx, single_transpose)
    _analyze_frames(ctx, frames)
    return _finish_frames(frames)


def _save_frames(frames, dest, fmt, info):
    fmt = (fmt or "PNG").upper()
    if fmt == "MPO":  # JPEG multi-immagine di alcune fotocamere: si salva come JPEG standard
        fmt = "JPEG"
        frames = frames[:1]
    params = {}
    if info.get("dpi"):
        params["dpi"] = info["dpi"]
    icc = info.get("icc_profile")
    if isinstance(icc, bytes) and len(icc) > 20:
        space = icc[16:20]
        # Profilo colore mantenuto solo se compatibile (es. JPEG CMYK riesportato in RGB: profilo scartato)
        if (space == b"RGB " and frames[0].mode in ("RGB", "RGBA")) or (space == b"GRAY" and frames[0].mode == "L"):
            params["icc_profile"] = icc
    if fmt == "JPEG":
        frames = [f.convert("RGB") if f.mode not in ("RGB", "L") else f for f in frames]
        params.update(quality=95)
    elif fmt == "TIFF":
        comp = info.get("compression")
        if comp == "group4" and frames[0].mode != "1":
            comp = "tiff_lzw"
        if comp == "jpeg" and frames[0].mode not in ("RGB", "L"):
            comp = "tiff_lzw"
        params["compression"] = comp if comp in _ALLOWED_TIFF_COMPRESSION else "tiff_lzw"
    elif fmt == "WEBP":
        params.update(quality=95)
    elif fmt == "GIF":
        if "duration" in info:
            params["duration"] = info["duration"]
        params["loop"] = info.get("loop", 0)
    elif fmt == "BMP":
        frames = [f.convert("RGB") if f.mode not in ("RGB", "L", "1", "P") else f for f in frames]
    # Pillow, quando un metadato non viene indicato al salvataggio, lo ripesca da image.info: cosi' il commento dei
    # JPEG e delle GIF («COM»: autore, descrizione, programma) sopravviveva alla riesportazione nonostante i metadati
    # dovessero essere rimossi. In image.info restano solo le informazioni di resa (trasparenza, tempi dei fotogrammi).
    for f in frames:
        f.info = {k: v for k, v in f.info.items() if k in _RENDER_INFO}
    if len(frames) > 1 and fmt in ("TIFF", "GIF", "WEBP", "PNG"):
        frames[0].save(dest, format=fmt, save_all=True, append_images=frames[1:], **params)
    else:
        frames[0].save(dest, format=fmt, **params)


def process_image(in_path, out_path, ctx):
    if not ctx.anonymize:
        shutil.copy2(in_path, out_path)
        ctx.note("Immagine copiata senza modifiche: il ripristino dei dati non si applica alle immagini.")
        return None
    from PIL import Image
    with Image.open(in_path) as im:
        fmt = im.format
        info = dict(im.info)
        frames, total = _anonymize_frames(im, ctx)
    _save_frames(frames, out_path, fmt, info)
    if total:
        common.log(f"Oscurate {total} aree sensibili nell'immagine.")
    return None


def _prepare_bytes(data, ctx):
    """Immagine incorporata: stato della prima fase, oppure None se non c'e' nulla da fare (troppo piccola e senza
    metadati). Gli errori della visione risalgono a chi chiama.

    Un'immagine che non si riesce ad aprire (danneggiata, di un formato diverso da quello dichiarato, oltre il limite
    di dimensione di Pillow) NON e' «nulla da fare»: non si puo' controllare. Fino alla 1.00 valeva None e il
    documento la ricopiava cosi' com'era, senza nemmeno un avviso; ora e' un errore, e chi la contiene la sostituisce
    (immagine bianca) o la toglie."""
    from PIL import Image
    from . import ProcessingError
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception as e:
        raise ProcessingError(f"immagine non leggibile ({type(e).__name__})") from None
    try:
        try:
            has_meta = (
                bool(im.info.get("exif")) or bool(im.getexif()) or bool(im.info.get("xmp"))
                or bool(im.info.get("comment")) or bool(im.info.get("photoshop"))
                or any(isinstance(v, str) and v.strip() for k, v in (im.info or {}).items()
                       if k not in ("compression", "dpi", "transparency", "loop", "duration", "gamma"))
                # segmenti APPn di un JPEG diversi da JFIF/Adobe e dal profilo colore (IPTC, XMP esteso, anteprime)
                or any(m not in ("APP0", "APP14") and not (m == "APP2" and d[:11] == b"ICC_PROFILE")
                       for m, d in (getattr(im, "applist", None) or []))
            )
        except Exception:
            has_meta = True                      # metadati presenti ma illeggibili: l'immagine si riscrive comunque
        if min(im.size) < MIN_SIDE and not has_meta:
            return None
        return {"fmt": im.format, "info": dict(im.info), "has_meta": has_meta,
                "frames": _prepare_frames(im, ctx)}
    finally:
        im.close()


def _encode_prepared(st):
    frames, total = _finish_frames(st["frames"])
    if not total and not st["has_meta"]:
        return None
    buf = io.BytesIO()
    _save_frames(frames, buf, st["fmt"], st["info"])
    return buf.getvalue()


def anonymize_image_bytes(data, ctx):
    """Per le immagini incorporate nei documenti: nuovi bytes oppure None se nulla da cambiare."""
    st = _prepare_bytes(data, ctx)
    if st is None:
        return None
    _analyze_frames(ctx, st["frames"])
    return _encode_prepared(st)


class ImageBatcher:
    """Immagini incorporate di un documento (DOCX/XLSX/PPTX, ODF) elaborate a finestre (turno 26): visione immagine
    per immagine, poi UN'UNICA analisi del testo letto dall'OCR di tutta la finestra (prima: una per immagine), infine
    le immagini modificate. Memoria limitata: al massimo `window` immagini o `max_pixels` pixel alla volta.
    `on_result(chiave, bytes_nuovi | None, errore | None)` viene chiamato per ogni immagine, nell'ordine di arrivo."""

    def __init__(self, ctx, on_result, window=8, max_pixels=40_000_000):
        self.ctx, self.on_result = ctx, on_result
        self.window, self.max_pixels = window, max_pixels
        self._pending, self._pixels = [], 0

    def add(self, key, data):
        from . import reraise_control
        try:
            st = _prepare_bytes(data, self.ctx)
        except Exception as e:
            reraise_control(e)
            self.on_result(key, None, e)
            return
        if st is None:
            self.on_result(key, None, None)
            return
        self._pending.append((key, st))
        self._pixels += sum(f["pixels"] for f in st["frames"])
        if len(self._pending) >= self.window or self._pixels >= self.max_pixels:
            self.flush()

    def flush(self):
        from . import reraise_control
        pending, self._pending, self._pixels = self._pending, [], 0
        if not pending:
            return
        try:
            _analyze_frames(self.ctx, [f for _k, st in pending for f in st["frames"]])
        except Exception as e:
            reraise_control(e)
            for key, _st in pending:
                self.on_result(key, None, e)
            return
        for key, st in pending:
            try:
                nb = _encode_prepared(st)
            except Exception as e:
                reraise_control(e)
                self.on_result(key, None, e)
                continue
            self.on_result(key, nb, None)
