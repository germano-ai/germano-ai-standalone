"""Modelli locali in ONNX Runtime: testo (Italian NER XXL, Privacy Filter Q4, GLiNER2-PII) e visione (firme, targhe).
Esecuzione in C++ senza GIL (parallela fra thread). Dalla 2.00 questo modulo dipende solo da NumPy, ONNX Runtime e
`tokenizers` (la libreria in Rust): niente `transformers`, niente PyTorch.

- OnnxTokenClassifier (Italian_NER_XXL_v2): entita' raggruppate come la strategia «simple», finestre da 512 token
  con passo 64 (le stesse che produceva transformers.AutoTokenizer: parita' verificata sugli input_ids, sugli offset
  e sugli span, vedi il manifesto del modello).
- OnnxPrivacyFilter (openai/privacy-filter, ONNX ufficiale Q4): classificazione BIOES (B-/I-/E-/S-).
- OnnxGLiNER2 (GLiNER2-PII multilingua di Fastino): 31 categorie predefinite piu' le categorie personalizzate
  zero-shot dell'utente (regole e limiti in germano/custom_labels.py).
- OnnxDetrDetector e OnnxRfDetrDetector (firme), OnnxPlateDetector (targhe): pre e post elaborazione in NumPy;
  DetectorUnion unisce piu' rilevatori dello stesso dato con un margine di sicurezza, LazyDetector li carica al primo
  uso e li scarica quando restano inattivi.
"""
import json
import os
import re
import sys
import threading
import time
import unicodedata

import numpy as np

from . import custom_labels as _labels   # il nome «custom_labels» e' anche un parametro di predict

try:
    import onnxruntime as ort
except ImportError:
    ort = None

try:
    from tokenizers import Tokenizer as _HfTokenizer
except ImportError:
    _HfTokenizer = None

MAX_LENGTH = 512
STRIDE = 64
# Thread di calcolo delle sessioni (2.00, MOT-07). SPINNING=False: i thread di una sessione in attesa non girano a
# vuoto, cosi' piu' sessioni nello stesso processo non si contendono i processori. Il motore imposta questi valori
# all'avvio secondo il numero di processori (engine.Engine.load).
SPINNING = True

GLINER2_DEFAULT_LABELS = _labels.DEFAULT_LABELS
# Categorie personalizzate (2.00, MOT-09): finche' il prefisso unico (31 predefinite + personalizzate) resta entro
# questo numero di subword si fa UNA passata, come nella 1.10 (misura del turno 40: stesso richiamo, 187/192, una
# trappola toccata in meno e il 10% di tempo in meno rispetto alle due passate). Oltre, le personalizzate si cercano
# in una passata a parte, cosi' non tolgono spazio e contesto alle predefinite nel prefisso di ogni finestra.
GLINER2_SINGLE_PASS_MAX_PREFIX = 230


def make_session(path, threads):
    """Sessione ONNX Runtime su CPU con i thread indicati (una sola configurazione per tutti i modelli)."""
    if ort is None:
        raise RuntimeError("onnxruntime non installato.")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = max(1, int(threads))
    opts.inter_op_num_threads = 1
    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    if not SPINNING:
        opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return ort.InferenceSession(path, opts, providers=["CPUExecutionProvider"])


def load_tokenizer(model_dir, max_length=None, stride=0):
    """Tokenizer «fast» letto direttamente da tokenizer.json con la libreria `tokenizers`. Con max_length produce le
    finestre sovrapposte (Encoding.overflowing) esattamente come transformers con truncation, stride e
    return_overflowing_tokens; senza, nessun troncamento. Mai riempimento: ogni finestra ha la sua lunghezza."""
    if _HfTokenizer is None:
        raise RuntimeError("libreria tokenizers non disponibile.")
    path = os.path.join(model_dir, "tokenizer.json")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"tokenizer.json mancante in {model_dir}")
    tok = _HfTokenizer.from_file(path)
    tok.no_padding()
    if max_length:
        tok.enable_truncation(max_length=int(max_length), stride=int(stride))
    else:
        tok.no_truncation()
    return tok

GLINER2_TO_GERMANO = {
    "person": "private_person", "full_name": "private_person",
    "date_of_birth": "DATA_NASCITA", "sensitive_date": "private_date",
    "email": "private_email", "phone_number": "private_phone",
    "address": "private_address", "street_address": "private_address",
    "city": "LUOGO", "postal_code": "CODICE_POSTALE",
    "government_id": "plates_docs", "national_id_number": "cf_iva",
    "passport_number": "plates_docs", "drivers_license_number": "plates_docs", "license_number": "plates_docs",
    "tax_id": "cf_iva", "tax_number": "cf_iva",
    "iban": "account_number", "bank_account": "account_number", "account_number": "account_number",
    "payment_card": "account_number", "card_number": "account_number", "card_cvv": "account_number",
    "ip_address": "IP", "password": "secret", "secret": "secret", "api_key": "secret", "access_token": "secret",
    "medical_condition": "medical", "medication": "medicine", "license_plate": "plates_docs",
}

_COMBINING_MARKS = "".join(
    chr(c) for c in range(sys.maxunicode + 1) if unicodedata.category(chr(c)).startswith("M")
)
_GL2_WORD_RE = re.compile(
    rf"(?:https?://[^\s]+|www\.[^\s]+)|[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{{2,}}|@[a-z0-9_]+|"
    rf"[\w{_COMBINING_MARKS}\u200c\u200d]+(?:[-_][\w{_COMBINING_MARKS}\u200c\u200d]+)*|\S",
    re.IGNORECASE,
)


def parse_custom_labels(raw):
    """Etichette personalizzate accettate (regole e limiti in custom_labels: le stesse della configurazione)."""
    return _labels.parse(raw)


class OnnxTokenClassifier:
    """Classificatore di token per le entita' personali, raggruppamento B/I come la strategia «simple»."""

    def __init__(self, model_dir, onnx_filename=None, threads=4):
        if ort is None:
            raise RuntimeError("onnxruntime non installato.")
        self.model_dir = model_dir
        names = [onnx_filename] if onnx_filename else ["model.onnx", "model_fp32.onnx"]
        self.onnx_path = None
        for name in names:
            for cand in (os.path.join(model_dir, "onnx", name), os.path.join(model_dir, name)):
                if os.path.isfile(cand):
                    self.onnx_path = cand
                    break
            if self.onnx_path:
                break
        if not self.onnx_path:
            raise FileNotFoundError(f"Nessun modello ONNX valido trovato in {model_dir}")

        self.id2label = {}
        config_path = os.path.join(model_dir, "config.json")
        if os.path.isfile(config_path):
            with open(config_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            self.id2label = {int(k): v for k, v in cfg.get("id2label", {}).items()}

        self.session = make_session(self.onnx_path, threads)
        self.input_names = {inp.name for inp in self.session.get_inputs()}
        self.tokenizer = load_tokenizer(model_dir, MAX_LENGTH, STRIDE)
        self._tok_lock = threading.Lock()

    def windows(self, text):
        """Finestre di un testo: [(input_ids, attention_mask, token_type_ids, offsets)] (la prima e le sovrapposte)."""
        with self._tok_lock:
            enc = self.tokenizer.encode(text)
        return [(e.ids, e.attention_mask, e.type_ids, e.offsets) for e in [enc] + list(enc.overflowing)]

    def predict(self, texts):
        """Per ogni testo: lista di dict {entity_group, score, word, start, end} (offset nel testo originale)."""
        if not texts:
            return []
        per_text = []
        # Una finestra alla volta con la sua lunghezza reale: su CPU il riempimento fino a 512 token costa piu' di
        # quanto renda raggruppare le finestre (misurato: gruppi da 8 piu' lenti delle finestre singole).
        for text in texts:
            wins = []
            for ids, mask, type_ids, offsets in self.windows(text):
                arrays = {"input_ids": ids, "attention_mask": mask, "token_type_ids": type_ids}
                feed = {name: np.asarray([arrays[name]], dtype=np.int64) for name in arrays if name in self.input_names}
                logits = self.session.run(None, feed)[0][0]
                shifted = np.exp(logits - np.max(logits, axis=-1, keepdims=True))   # softmax stabile
                probs = shifted / np.sum(shifted, axis=-1, keepdims=True)
                wins.append(self._window_entities(text, offsets, np.argmax(probs, axis=-1), np.max(probs, axis=-1)))
            per_text.append(self._merge_windows(wins) if wins else [])
        return per_text

    def _window_entities(self, text, offsets, ids, scores):
        entities = []
        cur = None
        for i in range(len(ids)):
            start_char, end_char = int(offsets[i][0]), int(offsets[i][1])
            if start_char == end_char:                  # token speciali e riempimento
                if cur:
                    entities.append(cur)
                    cur = None
                continue
            label = self.id2label.get(int(ids[i]), "O")
            if label == "O":
                if cur:
                    entities.append(cur)
                    cur = None
                continue
            prefix, _, group = label.partition("-")
            if not group:
                group, prefix = prefix, "I"             # etichette senza B-/I-: continuazione (come HuggingFace)
            score = float(scores[i])
            if cur and prefix != "B" and cur["entity_group"] == group:
                cur["end"] = end_char
                cur["scores"].append(score)
                continue
            if cur:
                entities.append(cur)
            cur = {"entity_group": group, "start": start_char, "end": end_char, "scores": [score]}
        if cur:
            entities.append(cur)
        return [{"entity_group": e["entity_group"], "score": float(np.mean(e["scores"])),
                 "word": text[e["start"]:e["end"]], "start": e["start"], "end": e["end"]} for e in entities]

    @staticmethod
    def _merge_windows(windows):
        """Unione delle finestre sovrapposte (come aggregate_overlapping_entities di HuggingFace)."""
        if len(windows) == 1:
            return windows[0]
        ents = sorted((e for w in windows for e in w), key=lambda e: e["start"])
        if not ents:
            return []
        out = []
        prev = ents[0]
        for e in ents[1:]:
            if prev["start"] <= e["start"] < prev["end"]:
                le, lp = e["end"] - e["start"], prev["end"] - prev["start"]
                if le > lp or (le == lp and e["score"] > prev["score"]):
                    prev = e
            else:
                out.append(prev)
                prev = e
        out.append(prev)
        return out


class OnnxPrivacyFilter:
    """OpenAI Privacy Filter 1.5B in ONNX Runtime (onnx/model_q4.onnx): BIOES (B-/I-/E-/S-), ~645 MB RAM, senza GIL."""

    def __init__(self, model_dir, onnx_filename=None, threads=4):
        if ort is None:
            raise RuntimeError("onnxruntime non installato.")
        self.model_dir = model_dir
        names = [onnx_filename] if onnx_filename else [
            "model_q4.onnx", "model_quantized.onnx", "model_q4f16.onnx", "model.onnx",
        ]
        self.onnx_path = None
        for name in names:
            for cand in (os.path.join(model_dir, "onnx", name), os.path.join(model_dir, name)):
                if os.path.isfile(cand):
                    self.onnx_path = cand
                    break
            if self.onnx_path:
                break
        if not self.onnx_path:
            raise FileNotFoundError(f"Nessun modello ONNX Privacy Filter trovato in {model_dir}")

        with open(os.path.join(model_dir, "config.json"), "r", encoding="utf-8") as f:
            cfg = json.load(f)
        self.id2label = {int(k): v for k, v in cfg.get("id2label", {}).items()}
        self.quant_label = "onnx-q4" if "q4" in os.path.basename(self.onnx_path).lower() else "onnx-int8"

        self.session = make_session(self.onnx_path, threads)
        self.tokenizer = load_tokenizer(model_dir)
        self._tok_lock = threading.Lock()

    def encode(self, text):
        """(input_ids, offsets) di un testo, senza token speciali e senza troncamento."""
        with self._tok_lock:
            enc = self.tokenizer.encode(text, add_special_tokens=False)
        return enc.ids, enc.offsets

    def predict(self, texts):
        """Per ogni testo: lista di dict {entity_group, score, word, start, end} (BIOES simple)."""
        if not texts:
            return []
        out = []
        for text in texts:
            if not text or not text.strip():
                out.append([])
                continue
            tok_ids, offsets = self.encode(text)
            if not tok_ids:
                out.append([])
                continue
            ids = np.asarray([tok_ids], dtype=np.int64)
            mask = np.ones_like(ids)
            logits = self.session.run(None, {"input_ids": ids, "attention_mask": mask})[0][0]
            shifted = np.exp(logits - np.max(logits, axis=-1, keepdims=True))
            probs = shifted / np.sum(shifted, axis=-1, keepdims=True)
            pred_ids = np.argmax(probs, axis=-1)
            pred_sc = np.max(probs, axis=-1)
            ents = []
            cur = None
            for i in range(len(pred_ids)):
                sc0, ec0 = int(offsets[i][0]), int(offsets[i][1])
                if sc0 == ec0:
                    if cur:
                        ents.append(cur)
                        cur = None
                    continue
                lbl = self.id2label.get(int(pred_ids[i]), "O")
                if lbl == "O":
                    if cur:
                        ents.append(cur)
                        cur = None
                    continue
                pref, _, grp = lbl.partition("-")
                if not grp:
                    grp, pref = pref, "I"
                sc = float(pred_sc[i])
                if pref == "S":
                    if cur:
                        ents.append(cur)
                        cur = None
                    ents.append({"entity_group": grp, "start": sc0, "end": ec0, "scores": [sc]})
                elif pref == "B" or cur is None or cur["entity_group"] != grp:
                    if cur:
                        ents.append(cur)
                    cur = {"entity_group": grp, "start": sc0, "end": ec0, "scores": [sc]}
                else:
                    cur["end"] = ec0
                    cur["scores"].append(sc)
                    if pref == "E":
                        ents.append(cur)
                        cur = None
            if cur:
                ents.append(cur)
            out.append([{
                "entity_group": e["entity_group"],
                "score": float(np.mean(e["scores"])),
                "word": text[e["start"]:e["end"]],
                "start": e["start"],
                "end": e["end"],
            } for e in ents])
        return out


class OnnxGLiNER2:
    """GLiNER2-PII multilingua (205M, Apache 2.0) in puro ONNX Runtime + tokenizers (zero dipendenze extra).
    Supporta sia le 31 categorie PII ad alta precisione sia categorie personalizzate zero-shot a runtime."""

    def __init__(self, model_dir, onnx_filename=None, threads=4):
        if ort is None:
            raise RuntimeError("onnxruntime non installato.")
        if _HfTokenizer is None:
            raise RuntimeError("libreria tokenizers non disponibile.")
        self.model_dir = model_dir
        names = [onnx_filename] if onnx_filename else ["model.quantized.onnx", "model.onnx"]
        self.onnx_path = None
        for name in names:
            for cand in (os.path.join(model_dir, name), os.path.join(model_dir, "onnx", name)):
                if os.path.isfile(cand):
                    self.onnx_path = cand
                    break
            if self.onnx_path:
                break
        if not self.onnx_path:
            raise FileNotFoundError(f"Nessun modello ONNX GLiNER2 trovato in {model_dir}")
        tok_path = os.path.join(model_dir, "tokenizer.json")
        if not os.path.isfile(tok_path):
            raise FileNotFoundError(f"tokenizer.json mancante in {model_dir}")

        self.tok = _HfTokenizer.from_file(tok_path)
        self._tok_lock = threading.Lock()
        self._word_cache = {}
        self._schema_cache = {}
        self.session = make_session(self.onnx_path, threads)
        self.calls = 0                      # chiamate al modello (per le prove sul numero di finestre)

    def _tok_ids(self, word):
        v = self._word_cache.get(word)
        if v is None:
            v = self.tok.encode(word, add_special_tokens=False).ids
            if len(self._word_cache) < 50000:
                self._word_cache[word] = v
        return v

    def _schema_prefix(self, labels_tuple):
        hit = self._schema_cache.get(labels_tuple)
        if hit is not None:
            return hit
        schema_toks = ["(", "[P]", "entities", "("]
        marker_slots = {1}
        for lbl in labels_tuple:
            marker_slots.add(len(schema_toks))
            schema_toks.append("[E]")
            schema_toks.append(lbl)
        schema_toks.extend([")", ")"])
        prefix_ids, schema_pos = [], []
        for idx, t in enumerate(schema_toks):
            if idx in marker_slots:
                schema_pos.append(len(prefix_ids))
            prefix_ids.extend(self._tok_ids(t))
        prefix_ids.extend(self._tok_ids("[SEP_TEXT]"))
        res = (prefix_ids, np.asarray(schema_pos, dtype=np.int64))
        if len(self._schema_cache) > 64:
            self._schema_cache.clear()
        self._schema_cache[labels_tuple] = res
        return res

    def predict(self, texts, custom_labels=None, threshold=0.55, custom_threshold=0.45):
        """Per ogni testo: lista di dict {entity_group, score, word, start, end}."""
        if not texts:
            return []
        # Le etichette dell'utente passano sempre dalle regole di custom_labels (numero, lunghezza, niente marcatori
        # del modello, niente doppioni delle predefinite, tetto al prefisso): le stesse applicate al salvataggio.
        custom = parse_custom_labels(custom_labels)
        passes = []                          # [(etichette, insieme delle personalizzate)]
        separate = False
        if custom:
            with self._tok_lock:
                both = self._schema_prefix(tuple(list(GLINER2_DEFAULT_LABELS) + list(custom)))[0]
            separate = len(both) > GLINER2_SINGLE_PASS_MAX_PREFIX
        if custom and separate:
            passes.append((list(GLINER2_DEFAULT_LABELS), set()))
            passes.append((list(custom), {c.casefold() for c in custom}))
        else:
            passes.append((list(GLINER2_DEFAULT_LABELS) + list(custom), {c.casefold() for c in custom}))
        plans = []
        for labels, custom_set in passes:
            with self._tok_lock:
                prefix_ids, schema_arr = self._schema_prefix(tuple(labels))
            if len(prefix_ids) > _labels.MAX_PREFIX_SUBWORDS + 64:
                # non deve succedere (il tetto e' gia' applicato alle etichette): mai togliere etichette in silenzio
                raise RuntimeError("Categorie personalizzate troppo lunghe per GLiNER2-PII (prefisso di "
                                   f"{len(prefix_ids)} subword): accorciale nelle Impostazioni.")
            min_thr = min(float(threshold), float(custom_threshold)) if custom_set else float(threshold)
            plans.append((labels, custom_set, prefix_ids, schema_arr, min_thr))
        out = []
        for text in texts:
            best = {}
            for labels, custom_set, prefix_ids, schema_arr, min_thr in plans:
                self._predict_one(text, labels, custom_set, prefix_ids, schema_arr,
                                  float(threshold), float(custom_threshold), min_thr, best)
            out.append([{"entity_group": grp, "score": sc, "word": text[cs:ce], "start": cs, "end": ce}
                        for (cs, ce, grp), sc in sorted(best.items())])
        return out

    def _predict_one(self, text, labels, custom_set, prefix_ids, schema_arr, thr, custom_thr, min_thr, best):
        """Aggiunge a `best` {(inizio, fine, gruppo): punteggio} gli span trovati con queste etichette."""
        if not text or not text.strip():
            return
        norm_text = text if text.endswith((".", "!", "?")) else text + "."
        words = [(m.group().lower(), m.start(), min(m.end(), len(text))) for m in _GL2_WORD_RE.finditer(norm_text)]
        if not words:
            return
        with self._tok_lock:
            word_subs = [self._tok_ids(w) for w, _, _ in words]
        max_sub = 510
        budget = max(32, max_sub - len(prefix_ids))
        pos = 0
        n_total = len(words)
        while pos < n_total:
            ids = list(prefix_ids)
            word_pos, starts, ends = [], [], []
            used = 0
            j = pos
            while j < n_total:
                sub = word_subs[j]
                if word_pos and used + len(sub) > budget:
                    break
                if len(sub) > budget:
                    sub = sub[:budget]
                word_pos.append(len(ids))
                ids.extend(sub)
                starts.append(words[j][1])
                ends.append(words[j][2])
                used += len(sub)
                j += 1
            if not word_pos:
                break
            n_words = len(word_pos)
            input_ids = np.asarray([ids], dtype=np.int64)
            attn = np.ones_like(input_ids, dtype=np.int64)
            twi = np.asarray(word_pos, dtype=np.int64)
            span_probs = self.session.run(None, {
                "input_ids": input_ids, "attention_mask": attn,
                "text_word_indices": twi, "schema_special_indices": schema_arr,
            })[0]
            self.calls += 1
            hit_w, hit_k, hit_l = np.where(span_probs >= min_thr)
            for wi, ki, li in zip(hit_w.tolist(), hit_k.tolist(), hit_l.tolist()):
                end_wi = wi + ki
                if end_wi >= n_words or li >= len(labels):
                    continue
                lbl = labels[li]
                is_cust = lbl.casefold() in custom_set
                sc = float(span_probs[wi, ki, li])
                if sc < (custom_thr if is_cust else thr):
                    continue
                cs, ce = starts[wi], ends[end_wi]
                if ce <= cs:
                    continue
                grp = "CUSTOM_PII" if is_cust else GLINER2_TO_GERMANO.get(lbl, "CUSTOM_PII")
                # Le categorie personalizzate chieste esplicitamente dall'utente restano confermate se prob >= 0.70
                if is_cust and sc >= 0.70:
                    sc = max(sc, 0.88)
                key = (cs, ce, grp)
                if key not in best or sc > best[key]:
                    best[key] = sc
            if j >= n_total:
                break
            # Passo proporzionale alla finestra (2.00, MOT-09): sovrapposizione di 30 parole, ma mai piu' di un terzo
            # della finestra. Prima il passo era «parole - 30» con minimo 1: una finestra da 31 parole o meno (testo
            # fatto di hash, URL, Base64) avanzava di UNA parola per chiamata al modello.
            overlap = min(30, n_words // 3)
            pos += max(n_words - overlap, n_words // 2, 1)


# ------------------------------------------------------------------------------------------------ visione (2.00)
def _nms(boxes, iou_thr=0.5):
    """Riquadri (x0, y0, x1, y1, punteggio) senza doppioni: fra due che si sovrappongono resta il piu' sicuro."""
    out = []
    for b in sorted(boxes, key=lambda r: -r[4]):
        keep = True
        for k in out:
            ix = max(0.0, min(b[2], k[2]) - max(b[0], k[0]))
            iy = max(0.0, min(b[3], k[3]) - max(b[1], k[1]))
            inter = ix * iy
            if inter <= 0:
                continue
            union = (b[2] - b[0]) * (b[3] - b[1]) + (k[2] - k[0]) * (k[3] - k[1]) - inter
            if inter / max(union, 1e-9) >= iou_thr:
                keep = False
                break
        if keep:
            out.append(b)
    return out


_IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_IMAGENET_STD = np.array([0.229, 0.224, 0.225], np.float32)


def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-np.clip(x, -60.0, 60.0)))


def _centers_to_boxes(boxes, scores, w0, h0, min_score):
    """Da (centro x, centro y, larghezza, altezza) normalizzati a [(x0, y0, x1, y1, punteggio)] in pixel, sopra soglia."""
    out = []
    for (cx, cy, bw, bh), sc in zip(boxes, scores):
        if sc >= min_score:
            out.append((float((cx - bw / 2) * w0), float((cy - bh / 2) * h0), float((cx + bw / 2) * w0),
                        float((cy + bh / 2) * h0), float(sc)))
    return out


def pad_boxes(boxes, margin, width, height):
    """Margine di sicurezza: ogni riquadro cresce, su ogni lato, di `margin` volte il suo lato corto (entro l'immagine).
    I rilevatori disegnano riquadri aderenti al segno: per oscurare serve coprire tutto il dato, bordi compresi."""
    out = []
    for x0, y0, x1, y1, sc in boxes:
        m = float(margin) * min(x1 - x0, y1 - y0)
        out.append((max(0.0, x0 - m), max(0.0, y0 - m), min(float(width), x1 + m), min(float(height), y1 + m), sc))
    return out


class OnnxDetrDetector:
    """Rilevatore di firme Conditional-DETR-50 (tech4humans/conditional-detr-50-signature-detector, Apache 2.0),
    esportato in ONNX dai pesi ufficiali (parita' con PyTorch entro 0,1 pixel). La pagina viene portata alla
    dimensione fissa del modello (640 x 640, come nel suo addestramento); uscite: un punteggio per riquadro
    (sigmoide) e i riquadri come centro e dimensioni normalizzati."""

    def __init__(self, path, threads=2):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"modello ONNX mancante: {path}")
        self.path = path
        self.session = make_session(path, threads)
        inp = self.session.get_inputs()[0]
        self.input_name = inp.name
        self.height, self.width = int(inp.shape[2]), int(inp.shape[3])
        self._lock = threading.Lock()

    def detect(self, pil_img, min_score=0.3):
        from PIL import Image
        w0, h0 = pil_img.size
        im = pil_img.convert("RGB").resize((self.width, self.height), Image.BILINEAR)
        arr = (np.asarray(im, np.float32) / 255.0 - _IMAGENET_MEAN) / _IMAGENET_STD
        x = np.ascontiguousarray(arr.transpose(2, 0, 1)[None])
        with self._lock:
            logits, boxes = self.session.run(None, {self.input_name: x})
        return _nms(_centers_to_boxes(boxes[0], _sigmoid(logits[0].max(-1)), w0, h0, min_score))


class OnnxRfDetrDetector:
    """Rilevatore RF-DETR di firme e timbri (bluecopa/rf-detr-stamp-signature-detector, Apache 2.0; conversione ONNX
    di Nurtugang, impronta fissata nel manifesto). Ingresso quadrato fisso (560), ridimensionamento bilineare senza
    antialias (cv2), uscite: riquadri normalizzati e un punteggio (sigmoide) per classe.
    `classes`: indici delle classi da tenere. La classe delle FIRME e' la 1: lo dice la configurazione del modello
    originale e lo conferma la misura sui documenti reali (richiamo 93% con la 1, 10% con le classi 0 e 4 indicate
    dalla scheda della conversione)."""

    def __init__(self, path, threads=2, classes=(1,)):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"modello ONNX mancante: {path}")
        self.path = path
        self.classes = tuple(int(c) for c in classes)
        self.session = make_session(path, threads)
        inp = self.session.get_inputs()[0]
        self.input_name = inp.name
        self.side = int(inp.shape[2])
        self._lock = threading.Lock()

    def detect(self, pil_img, min_score=0.3):
        import cv2
        arr0 = np.asarray(pil_img.convert("RGB"))
        h0, w0 = arr0.shape[:2]
        arr = cv2.resize(arr0, (self.side, self.side), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255.0
        x = np.ascontiguousarray(((arr - _IMAGENET_MEAN) / _IMAGENET_STD).transpose(2, 0, 1)[None])
        with self._lock:
            dets, labels = self.session.run(None, {self.input_name: x})
        scores = _sigmoid(labels[0][:, list(self.classes)]).max(-1)
        return _nms(_centers_to_boxes(dets[0], scores, w0, h0, min_score))


class OnnxPlateDetector:
    """Rilevatore di targhe YOLOv9 «end2end» di open-image-models (licenza MIT): ONNX puro, con la soppressione dei
    doppioni gia' dentro il modello. Ingresso quadrato (lato letto dal modello): immagine adattata con bordo grigio
    («letterbox»). Uscita: righe (lotto, x0, y0, x1, y1, classe, punteggio) nelle coordinate dell'ingresso.
    Le immagini grandi vengono analizzate anche a riquadri sovrapposti, cosi' una targa piccola in una foto ad alta
    risoluzione non scende sotto la dimensione che il modello riconosce."""

    def __init__(self, path, threads=2, tile_over=2.0):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"modello ONNX mancante: {path}")
        self.path = path
        self.session = make_session(path, threads)
        inp = self.session.get_inputs()[0]
        self.input_name = inp.name
        self.side = int(inp.shape[2])
        self.tile_over = float(tile_over)
        self._lock = threading.Lock()

    def _run(self, arr_rgb, min_score):
        import cv2
        h0, w0 = arr_rgb.shape[:2]
        r = min(self.side / h0, self.side / w0)
        nw, nh = max(1, int(round(w0 * r))), max(1, int(round(h0 * r)))
        img = cv2.resize(arr_rgb, (nw, nh), interpolation=cv2.INTER_LINEAR) if (nw, nh) != (w0, h0) else arr_rgb
        canvas = np.full((self.side, self.side, 3), 114, np.uint8)
        dx, dy = (self.side - nw) // 2, (self.side - nh) // 2
        canvas[dy:dy + nh, dx:dx + nw] = img
        x = np.ascontiguousarray(canvas.transpose(2, 0, 1)[None].astype(np.float32) / 255.0)
        with self._lock:
            rows = self.session.run(None, {self.input_name: x})[0]
        out = []
        for row in rows:
            sc = float(row[6])
            if sc < min_score:
                continue
            x0, y0, x1, y1 = [(float(row[1]) - dx) / r, (float(row[2]) - dy) / r,
                              (float(row[3]) - dx) / r, (float(row[4]) - dy) / r]
            x0, y0, x1, y1 = max(0.0, x0), max(0.0, y0), min(float(w0), x1), min(float(h0), y1)
            if x1 - x0 >= 2 and y1 - y0 >= 2:
                out.append((x0, y0, x1, y1, sc))
        return out

    def detect(self, pil_img, min_score=0.4):
        """[(x0, y0, x1, y1, punteggio)] in pixel dell'immagine originale."""
        arr = np.asarray(pil_img.convert("RGB"))
        h, w = arr.shape[:2]
        out = self._run(arr, min_score)
        if max(h, w) > self.side * self.tile_over:        # foto grande: anche a riquadri (2 x 2 o 3 x 3) sovrapposti
            n = 2 if max(h, w) <= self.side * 4 else 3
            th, tw = int(h / n * 1.25), int(w / n * 1.25)
            for iy in range(n):
                for ix in range(n):
                    y0 = min(max(0, int(iy * h / n - (th - h / n) / 2)), h - th)
                    x0 = min(max(0, int(ix * w / n - (tw - w / n) / 2)), w - tw)
                    for bx0, by0, bx1, by1, sc in self._run(arr[y0:y0 + th, x0:x0 + tw], min_score):
                        out.append((bx0 + x0, by0 + y0, bx1 + x0, by1 + y0, sc))
            out = _nms(out, 0.4)
        return out


class DetectorUnion:
    """Piu' rilevatori per lo stesso dato (firme: Conditional-DETR + RF-DETR; targhe: due YOLOv9 a scale diverse).
    Ogni modello ha la propria soglia; i riquadri si uniscono senza doppioni e crescono del margine di sicurezza.
    Due modelli indipendenti sbagliano su immagini diverse: l'unione e' cio' che alza la copertura (misure del
    turno 40 in esiti/bench_visione2_v200.json)."""

    def __init__(self, parts, margin=0.0):
        self.parts = list(parts)                      # [(rilevatore, soglia)]
        self.margin = float(margin)

    def detect(self, pil_img, min_score=None):
        found = []
        for det, thr in self.parts:
            found.extend(det.detect(pil_img, thr if min_score is None else max(thr, min_score)))
        w, h = pil_img.size
        return pad_boxes(_nms(found, 0.5), self.margin, w, h)


class LazyDetector:
    """Rilevatore caricato al primo uso e tolto dalla memoria dopo `idle_s` secondi senza richieste: i modelli della
    visione servono solo mentre si elaborano immagini e pagine scansionate (bilancio delle risorse della 2.00).
    Se il caricamento non riesce l'eccezione arriva a chi ha chiesto il rilevamento, a ogni uso: nessun risultato
    vuoto al posto di un errore (fail-closed)."""

    def __init__(self, name, factory, idle_s=600.0):
        self.name = name
        self.idle_s = float(idle_s)
        self.loads = 0
        self.error = None
        self._factory = factory
        self._det = None
        self._users = 0
        self._last = 0.0
        self._lock = threading.Lock()

    @property
    def loaded(self):
        return self._det is not None

    def detect(self, pil_img, *args, **kwargs):
        with self._lock:
            if self._det is None:
                try:
                    self._det = self._factory()
                except Exception as e:
                    self.error = f"{type(e).__name__}: {e}"
                    raise
                self.error = None
                self.loads += 1
            det = self._det
            self._users += 1
        try:
            return det.detect(pil_img, *args, **kwargs)
        finally:
            with self._lock:
                self._users -= 1
                self._last = time.monotonic()

    def unload_if_idle(self, now=None):
        """True se il modello e' stato tolto dalla memoria (nessuna richiesta in corso e inattivo da idle_s)."""
        with self._lock:
            now = time.monotonic() if now is None else now
            if self._det is not None and self._users == 0 and now - self._last >= self.idle_s:
                self._det = None
                return True
        return False
