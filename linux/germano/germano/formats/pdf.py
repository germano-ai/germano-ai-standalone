"""PDF: censura a livello di carattere, OCR su scansioni (anche miste con timbro digitale),
volti/firme/targhe, campi modulo, commenti, segnalibri, metadati e file incorporati."""
from array import array

from .. import common
from ..analyzer import Unit, apply_replacements
from . import is_supported, process_bytes, ProcessingError, reraise_control

ZOOM = 2.0
PAGE_WINDOW = 8      # pagine anonimizzate insieme (testo letto dall'OCR analizzato in un'unica chiamata)
_SEP = -1.0e9
_DENSITY_OCR = 12.0  # caratteri digitali ogni 10.000 pt^2 di immagine sotto i quali la pagina si considera scansione


def _fitz():
    try:
        import pymupdf as fitz
    except ImportError:  # pragma: no cover
        import fitz
    return fitz


def extract_chars(page, fitz):
    """Testo della pagina + riquadro di ogni carattere (array compatto: 4 float per carattere)."""
    flags = fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_MEDIABOX_CLIP
    rd = page.get_text("rawdict", flags=flags)
    parts = []
    boxes = array("f")
    sizes = array("f")
    for block in rd.get("blocks", []):
        if block.get("type", 0) != 0:
            continue
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                size = float(span.get("size", 10.0) or 10.0)
                for ch in span.get("chars", []):
                    c = ch.get("c", "")
                    bb = ch.get("bbox") or (0, 0, 0, 0)
                    for cc in c:
                        parts.append(cc)
                        boxes.extend((bb[0], bb[1], bb[2], bb[3]))
                        sizes.append(size)
            parts.append("\n")
            boxes.extend((_SEP, 0, 0, 0))
            sizes.append(0.0)
        parts.append("\n")
        boxes.extend((_SEP, 0, 0, 0))
        sizes.append(0.0)
    return "".join(parts), boxes, sizes


def span_rects(boxes, s, e, fitz):
    """Riquadri (uno per riga) che coprono i caratteri [s, e)."""
    rects = []
    cur = None
    for i in range(s, e):
        x0 = boxes[4 * i]
        if x0 <= _SEP / 2:
            if cur:
                rects.append(cur)
                cur = None
            continue
        r = (x0, boxes[4 * i + 1], boxes[4 * i + 2], boxes[4 * i + 3])
        if r[2] - r[0] <= 0 and r[3] - r[1] <= 0:
            continue
        if cur is None:
            cur = list(r)
        elif r[1] < cur[3] and r[3] > cur[1] and r[0] >= cur[0] - 2:
            cur = [min(cur[0], r[0]), min(cur[1], r[1]), max(cur[2], r[2]), max(cur[3], r[3])]
        else:
            rects.append(cur)
            cur = list(r)
    if cur:
        rects.append(cur)
    return [fitz.Rect(*r) for r in rects]


MIN_LABEL_FS = 4.0  # PyMuPDF non inserisce testo di sostituzione sotto i 4 pt


def _text_width(fitz, text, fs):
    try:
        return fitz.get_text_length(text, fontname="helv", fontsize=fs)
    except Exception:
        return len(text) * 0.55 * fs


def _fit_fontsize(fitz, label, rect, size_hint):
    w1 = _text_width(fitz, label, 1)
    if w1 <= 0:
        return 0
    # margine del 10%: insert_textbox richiede un po' di spazio oltre la larghezza teorica del testo
    return min(size_hint or 10.0, rect.width * 0.90 / w1, rect.height / 1.25)


def _max_size(sizes, s, e):
    m = 0.0
    for i in range(s, min(e, len(sizes))):
        if sizes[i] > m:
            m = sizes[i]
    return m or 10.0


def _needs_ocr(page, text, boxes, big_imgs):
    if not text.strip():
        return True
    if not big_imgs:
        return False
    page_area = abs(page.rect.width * page.rect.height) or 1.0
    big_area = min(page_area, sum(abs(r.get_area()) for r in big_imgs))
    inside = 0
    n = len(boxes) // 4
    for i in range(n):
        x0 = boxes[4 * i]
        if x0 <= _SEP / 2 or text[i].isspace():
            continue
        cx = (x0 + boxes[4 * i + 2]) / 2
        cy = (boxes[4 * i + 1] + boxes[4 * i + 3]) / 2
        for r in big_imgs:
            if r.x0 <= cx <= r.x1 and r.y0 <= cy <= r.y1:
                inside += 1
                break
    density = inside / max(1.0, big_area / 10000.0)
    return density < _DENSITY_OCR


def _annotation_rects(page, fitz):
    """Aree di campi modulo e annotazioni con testo visibile: il loro testo compare in get_text() ma appartiene
    all'annotazione, che viene anonimizzata direttamente (altrimenti il testo comparirebbe due volte)."""
    rects = []
    try:
        for w in page.widgets():
            rects.append(fitz.Rect(w.rect))
    except Exception:
        pass
    try:
        for a in page.annots():
            if a.type[0] in (fitz.PDF_ANNOT_FREE_TEXT, fitz.PDF_ANNOT_WIDGET):
                rects.append(fitz.Rect(a.rect))
    except Exception:
        pass
    return rects


def _inside_any(rect, rects):
    """True se il riquadro e' per la maggior parte dentro un'annotazione (il riquadro dei caratteri include
    ascendenti/discendenti e puo' sbordare in verticale dal campo modulo)."""
    a = abs(rect.get_area())
    if a <= 0:
        return False
    for r in rects:
        inter = rect & r
        if not inter.is_empty and abs(inter.get_area()) >= 0.5 * a:
            return True
    return False


_VISION_LABELS = {"[VOLTO]", "[FIRMA]", "[TARGA]"}


def _overlaps_any(rect, rects, ratio=0.3):
    a = abs(rect.get_area()) or 1.0
    for r in rects:
        inter = rect & r
        if not inter.is_empty and abs(inter.get_area()) >= ratio * min(a, abs(r.get_area()) or 1.0):
            return True
    return False


def _overlaps_image(rect, img_rects):
    a = abs(rect.get_area()) or 1.0
    for ir in img_rects:
        inter = rect & ir
        if not inter.is_empty and abs(inter.get_area()) > 0.3 * a:
            return True
    return False


_MAX_RENDER_PIXELS = 36_000_000


OCR_MAX_ZOOM = 300.0 / 72.0     # pagine scansionate: fino a 300 dpi (un A4 sono 8,7 milioni di pixel)


def _scan_zoom(page):
    """Risoluzione nativa (pixel per punto) della scansione piu' grande incorporata nella pagina, o 0 se non c'e'.
    Si considerano solo le immagini che coprono almeno un terzo della pagina (la scansione, non un logo)."""
    best = 0.0
    try:
        page_area = max(1.0, abs(page.rect.width * page.rect.height))
        for info in page.get_image_info():
            x0, y0, x1, y1 = info.get("bbox") or (0, 0, 0, 0)
            w_pt, h_pt = abs(x1 - x0), abs(y1 - y0)
            if w_pt < 1 or h_pt < 1 or w_pt * h_pt < page_area / 3.0:
                continue
            best = max(best, min(float(info.get("width") or 0) / w_pt, float(info.get("height") or 0) / h_pt))
    except Exception:
        return 0.0
    return best


def _page_zoom(page, ocr=False):
    """Zoom con cui rendere la pagina per la visione. Per le pagine che richiedono l'OCR (2.00, MOT-06) lo zoom e'
    ADATTIVO: la risoluzione nativa della scansione incorporata, fra 144 dpi (ZOOM, come prima) e 300 dpi. Prima una
    scansione a 300 dpi veniva sempre resa a 144 dpi: bastava per il corpo del testo, non per note, timbri e codici
    in corpo 6-8. Il tetto sui pixel totali resta quello di sempre."""
    import math
    area = max(1.0, abs(page.rect.width * page.rect.height))
    zoom = ZOOM
    if ocr:
        zoom = min(OCR_MAX_ZOOM, max(ZOOM, _scan_zoom(page)))
    if area * zoom * zoom <= _MAX_RENDER_PIXELS:
        return zoom
    return max(0.25, math.sqrt(_MAX_RENDER_PIXELS / area))


def _render_rgb(page, fitz, zoom=ZOOM):
    import numpy as np
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if pix.n == 1:
        img = np.repeat(img, 3, axis=2)
    elif pix.n > 3:
        img = img[:, :, :3]
    return np.ascontiguousarray(img)


def _pix_to_page(page, fitz, x0, y0, x1, y1, zoom=ZOOM):
    r = fitz.Rect(x0 / zoom, y0 / zoom, x1 / zoom, y1 / zoom) * page.derotation_matrix
    r.normalize()
    return r


# ------------------------------------------------------------------------------------------------
def process_pdf(in_path, out_path, ctx):
    fitz = _fitz()
    doc = fitz.open(in_path)
    try:
        if doc.needs_pass:
            raise ProcessingError("PDF protetto da password: impossibile elaborarlo senza la password.")
        if not doc.is_pdf:
            data = doc.convert_to_pdf()
            doc.close()
            doc = fitz.open("pdf", data)
        _process_doc(doc, ctx, fitz)
        doc.save(out_path, garbage=4, deflate=True, clean=True, encryption=fitz.PDF_ENCRYPT_NONE)
    finally:
        doc.close()
    return None


_INFO_KEYS = ("title", "author", "subject", "keywords", "creator", "producer", "creationDate", "modDate", "trapped")
_STRUCT_TEXT_KEYS = ("Alt", "ActualText", "E", "T")
_STRUCT_MAX_NODES = 400_000
_REF_RE = None


def _xref_of(value):
    """Numero d'oggetto di un riferimento «12 0 R» (None se non lo e')."""
    parts = str(value or "").split()
    return int(parts[0]) if len(parts) == 3 and parts[0].isdigit() and parts[2] == "R" else None


def _has_key(doc, xref, key):
    try:
        return doc.xref_get_key(xref, key)[0] != "null"
    except Exception:
        return False


def _unhide_cropped(doc, ctx):
    """Pagine ritagliate (CropBox piu' piccolo del MediaBox): il contenuto fuori dal ritaglio non si vede, ma resta nel
    file e chi estrae il testo lo trova. MuPDF non lo estrae, quindi non verrebbe ne' analizzato ne' rimosso: il
    ritaglio viene tolto, cosi' tutta la pagina viene letta e anonimizzata come il resto."""
    n = 0
    for page in doc:
        try:
            if any(abs(a - b) > 0.5 for a, b in zip(page.cropbox, page.mediabox)):
                page.set_cropbox(page.mediabox)
                n += 1
        except Exception:
            try:
                doc.xref_set_key(page.xref, "CropBox", "null")
                n += 1
            except Exception as e:
                raise ProcessingError(f"PDF con una pagina ritagliata che non si puo' controllare per intero ({e}).") from None
    if n:
        ctx.note(f"PDF: {n} pagine avevano un'area ritagliata (nascosta ma ancora presente nel file); il ritaglio e' "
                 "stato tolto per poterla controllare e anonimizzare.")


def _struct_elements(doc):
    """Oggetti della struttura logica del PDF (documenti «accessibili»): radice e tutti i discendenti."""
    import re
    global _REF_RE
    if _REF_RE is None:
        _REF_RE = re.compile(r"(\d+) 0 R")
    root = _xref_of(doc.xref_get_key(doc.pdf_catalog(), "StructTreeRoot")[1]) \
        if doc.xref_get_key(doc.pdf_catalog(), "StructTreeRoot")[0] == "xref" else None
    if not root:
        return []
    out, seen, queue = [], {root}, [root]
    while queue and len(seen) < _STRUCT_MAX_NODES:
        x = queue.pop()
        try:
            keys = doc.xref_get_keys(x)
            kids = doc.xref_get_key(x, "K")[1] if "K" in keys else ""
        except Exception:
            continue
        if x != root:
            if "S" not in keys or "Subtype" in keys:
                continue                         # non e' un elemento di struttura (pagina, annotazione, immagine)
            out.append((x, keys))
        for m in _REF_RE.finditer(kids or ""):
            k = int(m.group(1))
            if k not in seen:
                seen.add(k)
                queue.append(k)
    return out


def _sanitize_hidden(doc, ctx, fitz):
    """Copie nascoste dei dati che il passaggio sulle pagine non tocca (solo in anonimizzazione):
    - Info: le chiavi non standard (Company, Manager, _AuthorEmail..., le proprieta' personalizzate che Acrobat
      PDFMaker ricopia da Word) restavano perche' set_metadata aggiorna solo quelle standard;
    - catalogo: /DSS (certificati del firmatario delle firme PAdES con validazione a lungo termine), /Perms (la
      firma di certificazione), /PieceInfo (dati privati dei programmi: Illustrator vi salva l'intero disegno);
    - modulo XFA: una copia in XML di tutti i valori dei campi;
    - pagine: la miniatura (/Thumb, immagine della pagina originale) e /PieceInfo."""
    cat = doc.pdf_catalog()
    for key in ("DSS", "Perms", "PieceInfo"):
        if _has_key(doc, cat, key):
            doc.xref_set_key(cat, key, "null")
    typ, val = doc.xref_get_key(cat, "AcroForm")
    form = _xref_of(val) if typ == "xref" else None
    had_xfa = False
    if form:
        had_xfa = _has_key(doc, form, "XFA")
        for key in ("XFA", "SigFlags"):
            if _has_key(doc, form, key):
                doc.xref_set_key(form, key, "null")
    elif typ == "dict":
        had_xfa = "/XFA" in val
        for key in ("XFA", "SigFlags"):
            if "/" + key in val:
                doc.xref_set_key(cat, "AcroForm/" + key, "null")
    if had_xfa:
        ctx.note("PDF: i dati del modulo XFA sono stati rimossi (copia nascosta dei valori dei campi, non analizzabile).")
    for page in doc:
        for key in ("Thumb", "PieceInfo"):
            if _has_key(doc, page.xref, key):
                doc.xref_set_key(page.xref, key, "null")


def _remove_signatures(doc, sign_widgets, fitz):
    """Toglie le firme digitali: il dizionario della firma (/V: certificato del firmatario con nome e codice fiscale,
    /Name, /Reason, /Location, /ContactInfo) viene svuotato, poi il campo viene tolto dalla pagina e dal modulo. Si
    cercano anche i campi firma raggiungibili solo dall'elenco dei campi del modulo. Restituisce quante firme c'erano.
    Se una firma non si riesce a togliere il file non riesce: i dati del firmatario resterebbero in chiaro."""
    import re
    done = 0
    gone = set()

    def wipe(field_xref):
        typ, val = doc.xref_get_key(field_xref, "V")
        sig = _xref_of(val) if typ == "xref" else None
        if sig:
            doc.update_object(sig, "<<>>")
        elif typ != "null":
            doc.xref_set_key(field_xref, "V", "null")

    try:
        for pno, xref in sign_widgets:
            page = doc[pno]
            for w in list(page.widgets() or ()):
                if w.xref == xref:
                    wipe(xref)
                    page.delete_widget(w)
                    gone.add(xref)
                    done += 1
                    break
        cat = doc.pdf_catalog()
        typ, val = doc.xref_get_key(cat, "AcroForm")
        form = _xref_of(val) if typ == "xref" else None
        path = "Fields" if form else "AcroForm/Fields"
        holder = form or cat
        typ, val = doc.xref_get_key(holder, path) if (form or typ == "dict") else ("null", "")
        if typ == "array":
            seen, queue = set(), [int(m) for m in re.findall(r"(\d+) 0 R", val)]
            while queue and len(seen) < 100_000:
                x = queue.pop()
                if x in seen or x in gone:
                    continue
                seen.add(x)
                try:
                    keys = doc.xref_get_keys(x)
                    is_sig = "FT" in keys and doc.xref_get_key(x, "FT")[1] == "/Sig"
                    kids = doc.xref_get_key(x, "Kids")[1] if "Kids" in keys else ""
                except Exception:
                    continue                     # oggetto gia' eliminato o non leggibile: non e' un campo
                if is_sig:
                    if doc.xref_get_key(x, "V")[0] != "null":
                        done += 1
                    wipe(x)
                    gone.add(x)
                queue.extend(int(m) for m in re.findall(r"(\d+) 0 R", kids))
            kept = [m for m in re.findall(r"(\d+) 0 R", val) if int(m) not in gone]
            if len(kept) != len(re.findall(r"(\d+) 0 R", val)):
                doc.xref_set_key(holder, path, "[" + " ".join(f"{m} 0 R" for m in kept) + "]")
    except ProcessingError:
        raise
    except Exception as e:
        raise ProcessingError(f"PDF firmato: non e' stato possibile togliere la firma digitale ({type(e).__name__}: "
                              f"{e}); il file non viene prodotto per non lasciare i dati del firmatario.") from None
    return done


def _process_doc(doc, ctx, fitz):
    n_pages = len(doc)
    units, appliers = [], []

    def add(text, applier, force=None):
        if isinstance(text, str) and text.strip():
            units.append(Unit(text, force_label=force))
            appliers.append(applier)

    person = "[PERSONA]" if ctx.settings.get("censor_person", True) else None
    if ctx.anonymize:
        _unhide_cropped(doc, ctx)

    # --- Passo 1: testo digitale delle pagine ---------------------------------------------------
    page_data = []
    for pno in range(n_pages):
        ctx.check()
        ctx.report(f"lettura pagina {pno + 1}/{n_pages}")
        page = doc[pno]
        text, boxes, sizes = extract_chars(page, fitz)
        page_data.append((text, boxes, sizes))
        units.append(Unit(text))
        appliers.append(("page", pno))

    # --- Campi modulo, commenti, segnalibri, metadati (analizzati insieme al testo) -------------
    widget_updates, annot_updates = {}, {}
    sign_widgets = []
    for pno in range(n_pages):
        page = doc[pno]
        try:
            for w in page.widgets():
                if w.field_type == fitz.PDF_WIDGET_TYPE_SIGNATURE:
                    sign_widgets.append((pno, w.xref))
                    continue
                if w.field_type in (fitz.PDF_WIDGET_TYPE_TEXT, fitz.PDF_WIDGET_TYPE_COMBOBOX, fitz.PDF_WIDGET_TYPE_LISTBOX):
                    v = w.field_value
                    if isinstance(v, str) and v.strip():
                        add(v, lambda nv, k=(pno, w.xref): widget_updates.__setitem__(k, nv))
        except Exception:
            pass
        try:
            for a in page.annots():
                if a.type[0] in (fitz.PDF_ANNOT_REDACT, fitz.PDF_ANNOT_WIDGET, fitz.PDF_ANNOT_POPUP):
                    continue
                info = a.info or {}
                for field in ("content", "subject", "title"):
                    v = info.get(field)
                    if isinstance(v, str) and v.strip():
                        add(v, lambda nv, k=(pno, a.xref), f=field: annot_updates.setdefault(k, {}).__setitem__(f, nv),
                            force=person if field == "title" else None)
        except Exception:
            pass

    toc = []
    try:
        toc = doc.get_toc(simple=False)
    except Exception:
        toc = []
    toc_changed = [False]
    for item in toc:
        def _set_toc(nv, it=item):
            it[1] = nv
            toc_changed[0] = True
        add(item[1], _set_toc)

    meta = dict(doc.metadata or {})
    new_meta = {}
    for field in ("title", "author", "subject", "keywords", "creator", "producer"):
        v = meta.get(field)
        if isinstance(v, str) and v.strip():
            add(v, lambda nv, f=field: new_meta.__setitem__(f, nv), force=person if field == "author" else None)

    # Struttura logica dei PDF accessibili: testo alternativo delle figure (/Alt: «Firma di Mario Rossi»), testo
    # sostitutivo (/ActualText), espansioni (/E) e titoli (/T). Non fanno parte della pagina: prima restavano.
    struct_updates = {}
    try:
        elements = _struct_elements(doc)
    except Exception:
        elements = []
    for x, keys in elements:
        for key in _STRUCT_TEXT_KEYS:
            if key not in keys:
                continue
            try:
                typ, val = doc.xref_get_key(x, key)
            except Exception:
                continue
            if typ == "string" and val.strip():
                add(val, lambda nv, k=(x, key): struct_updates.__setitem__(k, nv))

    results = ctx.analyze(units)

    page_repls = {}
    for u, ap, r in zip(units, appliers, results):
        if isinstance(ap, tuple) and ap[0] == "page":
            page_repls[ap[1]] = r
        elif r:
            ap(apply_replacements(u.text, r))

    # --- Passo 2: censura pagina per pagina -------------------------------------------------------
    # Anonimizzazione a finestre di PAGE_WINDOW pagine (turno 26): per ogni pagina livello testo + visione/OCR, poi
    # UN'UNICA analisi del testo letto dall'OCR di tutta la finestra (lotti pieni per i modelli e propagazione dei dati
    # fra le pagine scansionate), infine rimozioni ed etichette pagina per pagina. Memoria limitata: delle pagine si
    # tengono solo i riquadri, le immagini vengono scartate subito dopo la visione.
    total_regions = 0
    if ctx.anonymize:
        for w0 in range(0, n_pages, PAGE_WINDOW):
            states = []
            for pno in range(w0, min(n_pages, w0 + PAGE_WINDOW)):
                ctx.check()
                ctx.report(f"pagina {pno + 1}/{n_pages}")
                text, boxes, sizes = page_data[pno]
                states.append(_prepare_page(doc[pno], fitz, ctx, text, boxes, sizes, page_repls.get(pno) or []))
            scanned = [st for st in states if st["scan"] is not None]
            if scanned:
                from .images import regions_from_scans
                ctx.report(f"analisi del testo letto (pagine {w0 + 1}-{w0 + len(states)}/{n_pages})")
                for st, regions in zip(scanned, regions_from_scans(ctx, [(st["scan"], st["ocr_areas"])
                                                                         for st in scanned])):
                    st["regions"] = regions
            for st in states:
                ctx.check()
                total_regions += _finish_page(st, fitz, ctx)
                page_data[st["pno"]] = None
    else:
        for pno in range(n_pages):
            ctx.check()
            ctx.report(f"pagina {pno + 1}/{n_pages}")
            text, boxes, sizes = page_data[pno]
            _restore_page(doc[pno], fitz, text, boxes, sizes, page_repls.get(pno) or [])
            page_data[pno] = None

    # --- Passo 3: campi modulo, commenti, link, segnalibri, metadati -----------------------------
    # Un campo o un commento che non si riesce ad aggiornare NON resta com'era (con il dato in chiaro e una semplice
    # nota, come fino alla 1.00): in anonimizzazione viene tolto e, se nemmeno questo riesce, il file non riesce.
    for pno in range(n_pages):
        page = doc[pno]
        if widget_updates:
            for w in list(page.widgets() or ()):
                nv = widget_updates.get((pno, w.xref))
                if nv is None:
                    continue
                try:
                    w.field_value = nv
                    w.update()
                    for key in ("DV", "RV"):             # valore predefinito e copia in formato ricco del valore
                        if _has_key(doc, w.xref, key):
                            doc.xref_set_key(w.xref, key, "null")
                except Exception as e:
                    if not ctx.anonymize:
                        ctx.note(f"campo modulo non aggiornabile a pagina {pno + 1}: {e}")
                        continue
                    try:
                        page.delete_widget(w)
                    except Exception:
                        raise ProcessingError(f"PDF con un campo modulo che non si puo' ne' aggiornare ne' togliere "
                                              f"(pagina {pno + 1}): {e}") from None
                    ctx.note(f"campo modulo non aggiornabile a pagina {pno + 1}, rimosso per sicurezza: {e}")
        if annot_updates:
            for a in list(page.annots() or ()):
                upd = annot_updates.get((pno, a.xref))
                if not upd:
                    continue
                try:
                    a.set_info(**upd)
                    a.update()
                except Exception as e:
                    if not ctx.anonymize:
                        ctx.note(f"commento non aggiornabile a pagina {pno + 1}: {e}")
                        continue
                    try:
                        page.delete_annot(a)
                    except Exception:
                        raise ProcessingError(f"PDF con un commento che non si puo' ne' aggiornare ne' togliere "
                                              f"(pagina {pno + 1}): {e}") from None
                    ctx.note(f"commento non aggiornabile a pagina {pno + 1}, rimosso per sicurezza: {e}")
        if ctx.anonymize:
            try:
                for link in page.get_links():
                    uri = (link.get("uri") or "").lower()
                    # anche i collegamenti che aprono un file (percorso con il nome dell'utente o del cliente)
                    if uri.startswith(("mailto:", "tel:", "sms:", "callto:", "file:", "http://", "https://")) \
                            or link.get("file"):
                        page.delete_link(link)
            except Exception:
                pass
    if ctx.anonymize:
        if _remove_signatures(doc, sign_widgets, fitz):
            ctx.note("Firma digitale rimossa dal PDF (conteneva i dati del firmatario; dopo la modifica non sarebbe piu' valida).")
    if toc_changed[0]:
        try:
            doc.set_toc(toc)
        except Exception as e:
            ctx.note(f"segnalibri non aggiornati: {e}")
    for (x, key), nv in struct_updates.items():
        try:
            doc.xref_set_key(x, key, fitz.get_pdf_str(nv))
        except Exception as e:
            if not ctx.anonymize:
                ctx.note(f"testo alternativo non aggiornabile: {e}")
                continue
            try:
                doc.xref_set_key(x, key, "null")
            except Exception:
                raise ProcessingError(f"PDF con un testo alternativo che non si puo' aggiornare ({e}).") from None
    if new_meta or ctx.anonymize:
        md = {k: meta.get(k) or "" for k in _INFO_KEYS}
        md.update(new_meta)
        try:
            if ctx.anonymize:
                # dizionario Info nuovo, con le sole chiavi standard: quelle personalizzate (Company, Manager,
                # _AuthorEmail...) non vengono ricopiate
                doc.xref_set_key(-1, "Info", "null")
            doc.set_metadata(md)
        except Exception as e:
            if ctx.anonymize:
                raise ProcessingError(f"Metadati del PDF non aggiornabili ({e}).") from None
            ctx.note(f"metadati non aggiornati: {e}")
    if ctx.anonymize:
        try:
            doc.del_xml_metadata()
        except Exception:
            pass
        _sanitize_hidden(doc, ctx, fitz)

    _process_attachments(doc, ctx, fitz)
    if total_regions:
        common.log(f"PDF: oscurate {total_regions} aree visive (scansioni, volti, firme, targhe).")


def _anonymize_page(page, fitz, ctx, text, boxes, sizes, repls):
    """Una pagina da sola (stesso risultato di una finestra di una pagina)."""
    st = _prepare_page(page, fitz, ctx, text, boxes, sizes, repls)
    if st["scan"] is not None:
        from .images import regions_from_scans
        st["regions"] = regions_from_scans(ctx, [(st["scan"], st["ocr_areas"])])[0]
    return _finish_page(st, fitz, ctx)


def _prepare_page(page, fitz, ctx, text, boxes, sizes, repls):
    """Prima fase di una pagina: riquadri di rimozione del livello testo e, se servono, visione e OCR sull'immagine
    della pagina (la cui analisi del testo avviene dopo, insieme alle altre pagine della finestra)."""
    img_rects = []
    try:
        for info in page.get_image_info():
            r = fitz.Rect(info["bbox"])
            if not r.is_empty and r.is_valid:
                img_rects.append(r)
    except Exception:
        pass
    page_area = abs(page.rect.width * page.rect.height) or 1.0
    big_imgs = [r for r in img_rects if abs(r.get_area()) >= 0.12 * page_area]
    annot_rects = _annotation_rects(page, fitz)

    redact_rects = []
    removed = []
    labels_later = []
    for s, e, label in repls:
        rects = [r for r in span_rects(boxes, s, e, fitz) if not _inside_any(r, annot_rects)]
        if not rects:
            continue
        removed.append((s, e))
        size_hint = _max_size(sizes, s, e)
        for k, r in enumerate(rects):
            r = fitz.Rect(r.x0 - 0.3, r.y0, r.x1 + 0.3, r.y1)
            on_img = _overlaps_image(r, img_rects)
            txt = None
            fs = 11
            if k == 0:
                if on_img:
                    # testo (anche invisibile) sopra una scansione: riquadro nero con etichetta, subito
                    fs = _fit_fontsize(fitz, label, r, size_hint)
                    txt = label if fs >= MIN_LABEL_FS else None
                    fs = fs if fs >= MIN_LABEL_FS else 11
                else:
                    labels_later.append((s, e, r, label, size_hint))
            page.add_redact_annot(
                r, text=txt, fontname="helv", fontsize=fs,
                fill=(0, 0, 0) if on_img else False,
                text_color=(1, 1, 1) if on_img else (0, 0, 0), cross_out=False,
            )
            redact_rects.append(r)

    has_text = bool(text.strip())
    vision = bool(img_rects) or not has_text
    need_ocr = bool(ctx.settings.get("enable_ocr", True)) and _needs_ocr(page, text, boxes, big_imgs)
    st = {"pno": page.number, "page": page, "text": text, "boxes": boxes, "redact_rects": redact_rects,
          "removed": removed, "labels_later": labels_later, "scan": None, "ocr_areas": None, "regions": [], "zoom": ZOOM}
    if ctx.vision_enabled() and (vision or need_ocr):
        from .images import scan_image
        if need_ocr and has_text:
            common.log("Pagina con scansione e testo digitale parziale: OCR attivato anche sull'immagine.")
        elif need_ocr:
            common.log("Pagina scansionata: OCR attivato.")
        zoom = _page_zoom(page, ocr=need_ocr)
        st["zoom"] = zoom
        img = _render_rgb(page, fitz, zoom)
        ocr_areas = None
        if need_ocr and has_text:
            # Pagina mista: l'OCR serve solo sulle immagini scansionate; il testo digitale (es. timbro di
            # protocollo) e' gia' stato analizzato con precisione dal livello testo.
            m = page.rotation_matrix * fitz.Matrix(zoom, zoom)
            ocr_areas = []
            for br in big_imgs:
                pr = fitz.Rect(br) * m
                pr.normalize()
                ocr_areas.append((pr.x0, pr.y0, pr.x1, pr.y1))
        st["scan"] = scan_image(ctx, img, allow_plates=bool(img_rects) or not has_text, allow_ocr=need_ocr)
        st["ocr_areas"] = ocr_areas
        del img                                          # l'immagine della pagina non serve piu'
    return st


def _finish_page(st, fitz, ctx):
    """Seconda fase: riquadri della visione e dell'OCR, rimozione definitiva, etichette nello spazio liberato."""
    page, redact_rects = st["page"], st["redact_rects"]
    zoom = st.get("zoom", ZOOM)
    n_regions = 0
    if st["scan"] is not None:
        text_rects = list(redact_rects)
        for x0, y0, x1, y1, label in st["regions"]:
            r = _pix_to_page(page, fitz, x0, y0, x1, y1, zoom)
            if r.is_empty or not r.is_valid:
                continue
            fs = _fit_fontsize(fitz, label, r, max(6.0, r.height * 0.6))
            show = fs >= MIN_LABEL_FS
            if show and label not in _VISION_LABELS and _overlaps_any(r, text_rects):
                # gia' censurato dal livello testo (es. scansione ricercabile): si mantiene la doppia copertura
                # (protegge da livelli OCR disallineati) ma senza ripetere l'etichetta
                show = False
            page.add_redact_annot(
                r, text=label if show else None, fontname="helv", fontsize=fs if show else 11,
                fill=(0, 0, 0), text_color=(1, 1, 1), cross_out=False,
            )
            redact_rects.append(r)
            n_regions += 1

    if redact_rects:
        # Firme/annotazioni a mano libera o timbri sopra le aree censurate vengono eliminati
        try:
            for a in list(page.annots()):
                if a.type[0] in (fitz.PDF_ANNOT_INK, fitz.PDF_ANNOT_STAMP):
                    if any(not (a.rect & r).is_empty for r in redact_rects):
                        page.delete_annot(a)
        except Exception:
            pass
        page.apply_redactions(
            images=fitz.PDF_REDACT_IMAGE_PIXELS,
            graphics=fitz.PDF_REDACT_LINE_ART_NONE,
            text=fitz.PDF_REDACT_TEXT_REMOVE,
        )
    if st["labels_later"]:
        _place_labels(page, fitz, st["text"], st["boxes"], st["removed"], st["labels_later"])
    return n_regions


def _is_sep(boxes, i):
    return boxes[4 * i] <= _SEP / 2


def _char_mapping(text, boxes, in_removed, new_text, new_boxes):
    """Corrispondenza carattere originale -> carattere della pagina riletta dopo le rimozioni.

    Prima del turno 26: SequenceMatcher carattere per carattere sull'intera pagina, costo quadratico (secondi su una
    pagina fitta). Ora: (1) testi uguali, il caso normale -> corrispondenza diretta, lineare; (2) testi diversi ->
    confronto riga per riga e, solo per le righe cambiate, carattere per carattere. Le rimozioni NON dipendono da
    qui (sono gia' applicate): questa corrispondenza decide solo dove scrivere le etichette nello spazio liberato."""
    from difflib import SequenceMatcher

    def lines_of(chars_text, bxs, skip):
        lines, cur, cur_idx = [], [], []
        for i, ch in enumerate(chars_text):
            if _is_sep(bxs, i):
                if cur:
                    lines.append(("".join(cur), cur_idx))
                    cur, cur_idx = [], []
                continue
            if skip is not None and skip(i):
                continue
            cur.append(ch)
            cur_idx.append(i)
        if cur:
            lines.append(("".join(cur), cur_idx))
        return lines

    a_lines = lines_of(text, boxes, in_removed)
    b_lines = lines_of(new_text, new_boxes, None)
    a_flat = [i for _s, idx in a_lines for i in idx]
    b_flat = [j for _s, idx in b_lines for j in idx]
    a_str = "".join(s for s, _ in a_lines)
    b_str = "".join(s for s, _ in b_lines)
    if a_str == b_str:                                   # stessi caratteri nello stesso ordine: uno a uno
        return dict(zip(a_flat, b_flat))
    mapping = {}
    sm = SequenceMatcher(None, [s for s, _ in a_lines], [s for s, _ in b_lines], autojunk=False)
    for tag, a0, a1, b0, b1 in sm.get_opcodes():
        if tag == "equal":
            for k in range(a1 - a0):
                mapping.update(zip(a_lines[a0 + k][1], b_lines[b0 + k][1]))
        elif tag == "replace" or (a1 > a0 and b1 > b0):
            ai = [i for _s, idx in a_lines[a0:a1] for i in idx]
            bj = [j for _s, idx in b_lines[b0:b1] for j in idx]
            sub = SequenceMatcher(None, "".join(s for s, _ in a_lines[a0:a1]),
                                  "".join(s for s, _ in b_lines[b0:b1]), autojunk=False)
            for blk in sub.get_matching_blocks():
                for t in range(blk.size):
                    mapping[ai[blk.a + t]] = bj[blk.b + t]
    return mapping


def _char_mapping_full(text, boxes, in_removed, new_text, new_boxes):
    """Corrispondenza della 0.80 (SequenceMatcher sull'intera pagina): resta per i collaudi di confronto."""
    from difflib import SequenceMatcher
    orig_idx = [i for i in range(len(text)) if not _is_sep(boxes, i) and not in_removed(i)]
    new_idx = [j for j in range(len(new_text)) if not _is_sep(new_boxes, j)]
    mapping = {}
    sm = SequenceMatcher(None, "".join(text[i] for i in orig_idx), "".join(new_text[j] for j in new_idx), autojunk=False)
    for blk in sm.get_matching_blocks():
        for t in range(blk.size):
            mapping[orig_idx[blk.a + t]] = new_idx[blk.b + t]
    return mapping


def _place_labels(page, fitz, text, boxes, removed, items):
    """Secondo passaggio: inserisce le etichette nello spazio realmente rimasto libero.

    MuPDF 1.28, rimuovendo glifi da una stringa di testo, sposta a sinistra il resto della riga della larghezza
    del primo glifo rimosso. Invece di usare le coordinate originali, si rilegge la pagina e si misura il vuoto
    tra il carattere precedente e quello successivo; l'etichetta viene poi inserita senza rimuovere altro testo."""
    from bisect import bisect_right

    removed = sorted(removed)
    starts = [a for a, _ in removed]

    def in_removed(i):
        k = bisect_right(starts, i) - 1
        return k >= 0 and removed[k][0] <= i < removed[k][1]

    new_text, new_boxes, _sizes = extract_chars(page, fitz)
    mapping = _char_mapping(text, boxes, in_removed, new_text, new_boxes)

    n = len(text)
    placed = 0
    for s, e, r, label, size_hint in items:
        prev = None
        i = s - 1
        while i >= 0 and not _is_sep(boxes, i):
            if not in_removed(i):
                prev = i
                break
            i -= 1
        j = s
        while j < e and not _is_sep(boxes, j):
            j += 1
        nxt = None
        if j == e:
            k = e
            while k < n and not _is_sep(boxes, k):
                if not in_removed(k):
                    nxt = k
                    break
                k += 1
        x0 = new_boxes[4 * mapping[prev] + 2] if prev in mapping else r.x0
        x1 = new_boxes[4 * mapping[nxt]] if nxt in mapping else r.x1
        if prev is not None and prev not in mapping:
            x0 = r.x0
        if nxt is not None and nxt not in mapping:
            x1 = r.x1
        gap = fitz.Rect(x0 + 0.25, r.y0, x1 - 0.25, r.y1)
        if gap.width < 2 or gap.is_empty:
            continue
        fs = _fit_fontsize(fitz, label, gap, size_hint)
        if fs < MIN_LABEL_FS:
            # spazio stretto: corpo minimo leggibile, area allargata simmetricamente (massimo 12 pt in tutto;
            # in questo passaggio non si rimuove testo, al piu' l'etichetta sfiora i caratteri vicini)
            need = _text_width(fitz, label, MIN_LABEL_FS) / 0.90 + 0.5
            extra = need - gap.width
            if extra > 12 or gap.height < MIN_LABEL_FS * 1.25:
                continue
            gap = fitz.Rect(gap.x0 - extra / 2, gap.y0, gap.x1 + extra / 2, gap.y1)
            fs = MIN_LABEL_FS
        page.add_redact_annot(gap, text=label, fontname="helv", fontsize=fs, fill=False,
                              text_color=(0, 0, 0), cross_out=False)
        placed += 1
    if placed:
        # nessuna rimozione: le aree sono gia' vuote, si inserisce solo il testo delle etichette
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                              text=fitz.PDF_REDACT_TEXT_NONE)


def _restore_page(page, fitz, text, boxes, sizes, repls):
    if not repls:
        return
    removed, items = [], []
    for s, e, word in repls:
        rects = span_rects(boxes, s, e, fitz)
        if not rects:
            continue
        removed.append((s, e))
        items.append((s, e, rects[0], word, _max_size(sizes, s, e)))
        for r in rects:
            page.add_redact_annot(r, fill=False, cross_out=False)
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                          text=fitz.PDF_REDACT_TEXT_REMOVE)
    _place_labels(page, fitz, text, boxes, removed, items)


def _replace_embedded(doc, name, data, info, new_name=None):
    fname = new_name or info.get("filename") or name
    try:
        doc.embfile_upd(name, buffer_=data, filename=fname, ufilename=fname, desc="")
        return
    except Exception:
        pass
    # PyMuPDF 2.0: embfile_upd puo' fallire con bytes -> si rimuove e si riaggiunge il file
    doc.embfile_del(name)
    # la descrizione (testo libero, possibile dato personale) non viene ricopiata
    doc.embfile_add(name, data, filename=fname, ufilename=fname, desc="")


def _drop_embedded(doc, name):
    """Toglie un allegato del documento; se non ci riesce il file non riesce (l'allegato resterebbe in chiaro)."""
    try:
        doc.embfile_del(name)
    except Exception as e:
        raise ProcessingError(f"PDF con un allegato che non si puo' ne' elaborare ne' togliere ({name}: {e}).") from None


def _process_attachments(doc, ctx, fitz):
    # File incorporati (portfolio / allegati del documento)
    try:
        names = list(doc.embfile_names())
    except Exception:
        names = []
    for name in names:
        ctx.check()
        try:
            info = doc.embfile_info(name) or {}
            fname = info.get("filename") or info.get("ufilename") or name
            data = doc.embfile_get(name)
        except Exception as e:
            if ctx.anonymize:
                _drop_embedded(doc, name)
                ctx.note(f"Allegato incorporato illeggibile rimosso per sicurezza ({name}: {e}).")
            continue
        base = str(fname).replace("\\", "/").split("/")[-1] or "allegato.bin"
        if is_supported(base):
            try:
                from . import transform_filename
                new_data, out_name = process_bytes(data, base, ctx.child())
                clean_name = transform_filename(out_name or base, ctx)
                _replace_embedded(doc, name, new_data, info, new_name=clean_name)
                common.log(f"PDF: allegato incorporato elaborato ({base}).")
                continue
            except Exception as e:
                reraise_control(e)
                reason = str(e)
        else:
            reason = "formato non supportato"
        if ctx.anonymize:
            _drop_embedded(doc, name)
            ctx.note(f"Allegato incorporato rimosso per sicurezza ({base}: {reason}).")
    # Annotazioni "file allegato"
    for pno in range(len(doc)):
        page = doc[pno]
        try:
            atts = [a for a in page.annots() if a.type[0] == fitz.PDF_ANNOT_FILE_ATTACHMENT]
        except Exception:
            atts = []
        for a in atts:
            try:
                fi = a.file_info or {}
                base = str(fi.get("filename") or "allegato.bin").replace("\\", "/").split("/")[-1]
                data = a.get_file()
                if is_supported(base):
                    from . import transform_filename
                    new_data, out_name = process_bytes(data, base, ctx.child())
                    # anche il nome del file («CV Mario Rossi.pdf») passa dal filtro, come per gli allegati del documento
                    clean_name = transform_filename(out_name or base, ctx)
                    a.update_file(buffer_=new_data, filename=clean_name, ufilename=clean_name)
                    # la descrizione (testo libero: di solito il nome originale del file) non viene conservata;
                    # update_file ignora una descrizione vuota, quindi si toglie la chiave
                    typ, val = doc.xref_get_key(a.xref, "FS")
                    fs = _xref_of(val) if typ == "xref" else None
                    if fs and _has_key(doc, fs, "Desc"):
                        doc.xref_set_key(fs, "Desc", "null")
                    elif typ == "dict" and "/Desc" in val:
                        doc.xref_set_key(a.xref, "FS/Desc", "null")
                    continue
                if ctx.anonymize:
                    page.delete_annot(a)
                    ctx.note(f"Allegato in annotazione rimosso per sicurezza ({base}: formato non supportato).")
            except Exception as e:
                reraise_control(e)
                if ctx.anonymize:
                    try:
                        page.delete_annot(a)
                    except Exception:
                        raise ProcessingError(f"PDF con un allegato in annotazione che non si puo' ne' elaborare ne' "
                                              f"togliere ({e}).") from None
                    ctx.note(f"Allegato in annotazione rimosso per sicurezza ({e}).")
