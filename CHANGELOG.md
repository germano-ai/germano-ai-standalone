# Changelog

 *Read this in other languages: [English](CHANGELOG.en.md)*

Tutte le modifiche a questo progetto saranno documentate in questo file.
Il formato è basato su [Keep a Changelog](https://keepachangelog.com/it-IT/1.0.0/).

## [2.10] - 2026-12-06

### Aggiunto
- **Assistente interattivo «Occhialoni» (`static/assistant.js`, `static/assistant.css`, Dashboard, Remote Control e Germano Client):** un paio di occhialoni animati propone un aiuto adatto alla scheda aperta e, con «Mostrami come farlo», salta a destra e a sinistra vicino ai pulsanti veri spiegando ogni passo (10 percorsi guidati), con un link «Approfondisci nella Knowledge Base» alla fine di ogni fumetto. Si chiude con la × sempre presente o con Esc, si riapre dall'icona in alto, si spegne con l'opzione `enable_assistant` (Impostazioni, `config.json`, `client_config.json`). Italiano e inglese, rispetta la riduzione del movimento, nessuna risorsa esterna.
- **Ricerca nella Guida (`templates/guide.html`, `GUIDA_OFFLINE.html`):** barra di ricerca sempre visibile, istantanea e offline, senza accenti né maiuscole, a più parole con sinonimi e risultati ordinati, estratti evidenziati, conteggio, scorciatoie `/` e `Ctrl+K`, indirizzi `?q=` e `#ancora`. Capitolo 3 della Guida sull'assistente e sulla ricerca.

### Cambiato
- **Guida riorganizzata e integrata nella grafica dell'app (`templates/guide.html`, `GUIDA_OFFLINE.html`, guida online):** da 17 a 14 capitoli in 5 aree (Per iniziare, Uso quotidiano, Protezione e modelli, Rete e sviluppatori, Supporto) con la FAQ in fondo; «In sintesi» in ogni capitolo, indice laterale per aree con il capitolo in lettura evidenziato e i suoi sottotitoli, filtri per area anche nella ricerca, riquadri apribili per i payload lunghi e per le domande frequenti (aperti da soli quando un risultato o un'ancora li riguarda), pulsanti «Copia» funzionanti anche dalla rete locale e da `file://`, precedente/successivo, stampa con tutto aperto. Dentro la Dashboard e il Remote Control la guida usa i colori e i caratteri dell'app e non mostra la navbar del sito; aperta da sola ha un'intestazione compatta con IT/EN. Tutte le ancore usate dall'assistente e i vecchi indirizzi (`#cartelle`, `#setup-editor`, `#developer-guide`…) continuano a funzionare. Corretti nel testo: Vault cifrato a riposo (non «in chiaro»), firma Ed25519 degli aggiornamenti, 11 modelli inclusi.

### Verificato
- Suite end-to-end `test_turno43.py` (API + Edge headless CDP su Dashboard, Remote Control, Germano Client, `/guide`, `GUIDA_OFFLINE.html` via `file://` e sito online desktop/mobile): `347/347` controlli superati, `0` errori console JS, `49/49` ancore preservate.

## [2.00] - 2026-11-29

### Cambiato
- **Addio a PyTorch, transformers ed EasyOCR (`germano/engine.py`, `germano/engine_onnx.py`, `requirements.txt`, `build/scarica_dipendenze.py`):** tutti i modelli girano in ONNX Runtime (testo, OCR, firme, targhe) o in OpenCV (volti); i tokenizer usano la libreria `tokenizers`. Parità verificata bit per bit con la 1.10 sugli `input_ids`, sugli offset e sugli span (Italian NER: 34 finestre, 6.531 token, 0 differenze; Privacy Filter: 7.412 token, 0 differenze). Stesso richiamo sul corpus di collaudo (`172/177`), `-13%` di tempo, `-274 MB` di memoria. Il runtime Python di Windows passa da `1.275 MB` a `587 MB`; le librerie offline di Linux da `810` a `551 MB`, quelle di macOS da `401` a `224 MB`.
- **OCR 100% ONNX (`models/rapidocr-ppocrv5`, `models/rapidocr-ppocrv6`, `ocr_mode`):** l'ensemble ora unisce `PP-OCRv5 Mobile Latin` e `PP-OCRv6 small` (due generazioni, errori diversi) e rilegge le righe che contengono codici (codice fiscale, IBAN, targhe) con il riconoscitore `PP-OCRv6 medium`: `60/60` dati sul corpus delle scansioni e nessun dato leggibile dopo l'oscuramento. L'opzione «Solo EasyOCR» diventa «Solo PP-OCRv6 small» (`secondario`); un `config.json` con `"ocr_mode": "easyocr"` continua a funzionare.
- **Firme: due rilevatori in unione (`models/signature-detection`):** `Conditional-DETR-50` (tech4humans) e `RF-DETR` (bluecopa), entrambi Apache 2.0, con un margine di sicurezza attorno al riquadro. Su 111 documenti reali coprono il `96,9%` delle firme. Il modello precedente (YOLOS-Tiny) sulle stesse pagine non ne trovava nessuna: **chi usava la 1.10 per oscurare le firme deve ricontrollare i documenti già elaborati.**
- **Targhe: due YOLOv9 in unione (`models/plate-detection`, licenza MIT):** richiamo `98,0%` e copertura `97,7%` su 300 foto reali, `60/60` sulle targhe italiane di prova (prima `97,0%`, `86,2%`, `46/60`), in `0,18 s` a foto invece di `4,1 s`. Il modello precedente non aveva una licenza dichiarata.
- **Firewall di Windows (`germano/netcheck.py`, `server.py`, `germano_install.py`):** l'installer non crea più regole e non chiede più i permessi di amministratore per farlo. Le due regole (porta della Dashboard in TCP, porta del rilevamento in UDP, solo reti private e di dominio) nascono quando si accende la modalità Server, con il pulsante «Sistema il firewall» o da sole al primo passaggio; Windows chiede i permessi per il solo `netsh`. La regola ampia delle versioni precedenti viene tolta.
- **Aggiornamenti (`germano/updater.py`, `germano/update_keys.py`, `germano/ed25519.py`, client compreso):** l'indice `version.json` deve essere accompagnato da `version.json.sig`, firma Ed25519 fatta con una chiave che resta solo al fondatore. Senza firma valida un aggiornamento viene segnalato ma non scaricato né installato da solo. L'aggiornamento automatico è spento finché non lo si accende; dopo un aggiornamento la versione precedente resta sul disco fino al primo avvio riuscito.
- **Predefiniti più prudenti:** registro delle sessioni del Proxy spento (e, se acceso, cifrato, con scadenza, cancellato insieme al Vault); Harness senza strumenti né permessi automatici (la modalità permissiva vale per una sola richiesta, non si salva, non esiste con il profilo PA); ripristino MCP dall'intero Vault spento (serve l'ambito della propria anonimizzazione).
- **Sistema 2 (`germano/system2_resolver.py`, `models/qwen3.5-0.8b`, `runtime/llama`):** Qwen3.5-0.8B nella quantizzazione `Q6_K` (`639 MB` invece di `812`) con `llama.cpp b12780`, una domanda alla volta e senza cache dei prompt. Sull'insieme di calibrazione portato a 682 casi (357 dati veri, 325 falsi positivi): `0` dati veri rilasciati, margine `0,177` sulla soglia del profilo PA, `13` falsi positivi rilasciati con il profilo PD (prima `6`), `611 ms` a domanda invece di `1.060`. Il risultato è ripetibile: una domanda alla volta dà sempre la stessa probabilità, mentre con due domande in parallelo, come fino alla 1.10, la stessa domanda si spostava fino a `0,08`. Qwen 4: al 28 novembre 2026 non esiste un modello piccolo a pesi aperti.
- **Server diviso in moduli (`server.py`, `germano/web/`):** il file unico da 4.991 righe è diventato un punto d'ingresso di un centinaio di righe più 18 moduli per argomento (20 file con `__init__.py` e `security.py`, incluso `bp_addons.py`): stesse rotte di base più le API locali delle estensioni, stessi nomi per chi importa `server`.

### Aggiunto
- **Estensione Google Chrome (Google Workspace + Web) e Plugin Microsoft Office (`addons/chrome-extension/`, `addons/office/`, `germano/addons_manager.py`, `germano/web/bp_addons.py`):**
  - **Estensione Chrome Manifest V3 (100% locale):** supporto dedicato a **Google Docs, Google Sheets, Google Slides, Gmail, Google Forms, Keep, Calendar, Drive** e qualsiasi pagina web, CRM o chat AI; pulsante grande **«🛡️ Anonimizza tutto»**, «Solo selezione», «Ripristina» in 1 clic e **rotellina `⚙️` configurabile** per scegliere quali delle 19 categorie (e categorie personalizzate zero-shot) oscurare, nel rispetto del profilo PA.
  - **Plugin nativi Microsoft Word, Excel e PowerPoint (Office Web Add-in, zero macro VBA):** gruppo **Germano AI** sulla scheda Home e pannello laterale unificato su listener HTTPS loopback (`127.0.0.1:8184` Suite / `8364` Client, certificato locale autofirmato generato senza dipendenze esterne); Word preserva formattazione/tabelle/intestazioni, Excel preserva tutte le formule `=...`, PowerPoint elabora tutte le slide, con la stessa rotellina `⚙️` 19 categorie e ripristino 1-clic.
  - **Installabili sia nella Suite sia nel Client in 3 modi (zero nuovi popup):** tramite flag CLI dell'installer e del launcher (`--install-chrome`, `--install-word`, `--install-excel`, `--install-powerpoint`, `--install-office`, `--install-all-addons` e `--uninstall-*`, più `client.py addons`), direttamente nel **primo popup di configurazione iniziale già esistente** e nella nuova sezione **Impostazioni › Estensioni e plugin**.
  - **Sicurezza CORS/CSRF rigorosa:** `/api/addons/v1/*` rifiuta con HTTP 403 ogni sito web esterno e accetta solo estensioni browser o taskpane Office locali con `X-Germano-Addon`; il ripristino usa solo la mappa di sessione del plugin (mai l'intero Vault).
- **Vault cifrato a riposo (`germano/secretbox.py`, `germano/vault.py`):** su Windows con DPAPI (legato all'utente), su Linux e macOS con una chiave nella cartella dati protetta dai permessi del sistema. I Vault esistenti vengono convertiti da soli al primo avvio; «Svuota Vault» cancella in modo sicuro (`secure_delete`, `VACUUM`) anche le copie di lavoro.
- **Schede dei modelli e manifesti (`germano/model_registry.py`, `build/genera_manifesti.py`):** ogni modello ha un `germano.json` con fonte, licenza verificata e impronta SHA-256 di ogni file. Un modello attivo i cui file non corrispondono al manifesto non viene usato: il motore non parte e dice quale file ripristinare. `python -B -m germano.model_registry --verifica` ricontrolla tutte le impronte.
- **Politica uniforme quando un modello manca:** testo, OCR primario, volti, firme e targhe bloccano il documento con un errore chiaro; i secondi motori degli ensemble (OCR, audio) vengono dichiarati nello stato e, con «ensemble completi obbligatori» (sempre nel profilo PA), sono un errore; il Sistema 2 lascia oscurato ogni caso dubbio.
- **Memoria su richiesta:** i rilevatori di firme e targhe entrano in memoria al primo uso ed escono dopo 10 minuti di inattività; all'avvio il motore stima la memoria necessaria e avvisa se il computer non basta.
- **Segreto di sessione locale (`local_session`, `germano/web/security.py`):** sui computer con più utenti (Windows Server, Desktop remoto) chi arriva da `127.0.0.1` deve presentare il segreto dell'avvio. La finestra di Germano lo riceve da sola con un biglietto monouso; gli strumenti dello stesso utente lo leggono da `state/local_session.json`. Spento di serie.
- **Tetto alle connessioni (`max_connections`):** il server HTTP serve al massimo 96 connessioni insieme (prima un thread per connessione, senza limite).
- **Pagine ruotate e scansioni fitte:** le pagine di lato o capovolte vengono raddrizzate prima di OCR, volti, firme e targhe; i PDF scansionati vengono resi fino a 300 dpi.
- **Whisper large-v3-turbo come modello opzionale:** se la cartella `models/whisper-large-v3-turbo` esiste, la trascrizione lo usa al posto di Whisper small (più accurato sui dati dettati e sulle telefonate, circa 2,4 volte più lento). Non è incluso nei pacchetti.
- **Strumenti per chi costruisce (`build/`):** `sincronizza_alberi.py` (allinea Linux, macOS e gli specchi suite/client), `coerenza_sorgenti.py` esteso alle 12 coppie specchio, `genera_manifesti.py`, `firma_aggiornamenti.py` e `cancello_pacchetto.py`: un solo cancello per `.exe`, `.deb` e `.pkg` (programma completo, tutti i file elencati nei manifesti dei modelli, nessuna libreria tolta, nessuna cache di Python).

### Corretto
- **Audio:** la ricerca dei dati dettati (IBAN, email, codice fiscale, partita IVA, telefono) passava un argomento sbagliato alle regole e poteva non trovarli; nell'ensemble viene ora oscurato anche ciò che i modelli riconoscono nel segmento scelto visto da solo (prima solo ciò che riconoscevano nell'altro trascritto).
- **Cache dei testi già protetti (Proxy, Harness):** ora si svuota quando cambiano le impostazioni che influiscono sul risultato (prima una categoria personalizzata nuova non valeva per i testi già visti).
- **Categorie personalizzate:** un solo tetto (20 etichette da 60 caratteri) in tutto il programma; le etichette scartate vengono restituite con il motivo invece di essere tagliate in silenzio; etichette lunghe non moltiplicano più le chiamate al modello (da 340 a 4-8 per blocco nei casi peggiori).
- **Dashboard:** le caselle dei controlli nascono spuntate; il motore si può avviare solo dopo il caricamento delle impostazioni; «Avvia motore» non riscrive più `config.json`; due finestre aperte non si sovrascrivono le impostazioni.
- **Profilo PA:** impone anche gli ensemble completi di OCR e audio.
- **Proxy:** il testo viene raccolto da tutti i campi della richiesta tranne quelli esclusi (prima solo da un elenco di campi noti); i riferimenti a file già caricati presso il fornitore (`file_id`, `file_url`, `container_id`) vengono rifiutati come le immagini remote.
- **Modalità Client:** il server scelto resta fissato (indirizzo e identificativo); un server diverso che risponde alla ricerca automatica non riceve il token finché non lo si conferma.
- **DeepSeek:** indirizzo dell'API compatibile Anthropic corretto.
- **Sistema 2, memoria:** `llama-server` teneva in memoria gli stati dei prompt già visti fino a 8 GB (valore predefinito di llama.cpp, mai limitato da Germano): con molti casi dubbi il processo arrivava a `7,4 GB`. La cache è disattivata e il picco misurato è `849 MiB`.

### Rimosso
- PyTorch, torchvision, transformers, safetensors, EasyOCR, SciPy, scikit-image e le loro dipendenze; i modelli `models/easyocr`, YOLOS-Tiny e YOLOS-Small; la scelta della precisione FP32/BF16 (non ha più effetto); `openpyxl`, `python-docx`, `python-pptx` (mai usate).

### Verificato
- Suite `test_v200_completa.py`: `292/292` controlli in 10 sezioni (firma, fiducia, firewall, registro dei modelli, Fase A, scomposizione del server, Vault, controlli statici, motore reale, server vivo con Edge). Regressioni dei turni 36, 37 e 38 eseguite sulla 2.00: `77/77` controlli in 4 suite, con 10 adattamenti dichiarati per i comportamenti cambiati di proposito.
- Sistema 2: `0` dati veri rilasciati su 357 e margine `0,177` sulla soglia del profilo PA con Qwen3.5-0.8B `Q6_K`, `llama.cpp b12780`, una domanda alla volta.
- Audio con il motore reale: 8 registrazioni con IBAN, email, codice fiscale, partita IVA e telefoni dettati; dei 20 dati a formato fisso capiti dai motori ne restano leggibili `0` nella trascrizione consegnata.

## [1.10] - 2026-11-25

### Aggiunto
- **Testo: Ensemble a 3 modelli ONNX in parallelo senza GIL (`germano/engine_onnx.py`, `germano/engine.py`, `germano/common.py`, `germano/detect.py`):**
  - **Privacy Filter 1.5B ONNX Q4 ufficiale (`models/privacy-filter`):** passa dai pesi PyTorch BF16/FP32 (`2,8 GB` su disco, `5,3 GB` RAM in FP32) al modello ufficiale ONNX Q4 (`917 MB` su disco, **`~645 MB` di RAM**, `-88%`), con caricamento parallelo di tutti i modelli del testo e OCR in **~10 s** e fallback automatico a PyTorch se presente manualmente.
  - **GLiNER2-PII ONNX (`models/gliner2-pii`, `enable_model_gliner2`):** terzo modello neurale ONNX quantizzato (`446 MB`, 31+ categorie PII multilingua, finestra scorrevole con overlap 30 parole oltre 510 subword) eseguito in parallelo a Privacy Filter Q4 e Italian NER XXL v2 ONNX, portando la copertura sui documenti difficili al **99,09% (`109/110`)** con round-trip Vault al **100%**.
  - **Categorie personalizzate zero-shot (`custom_pii_labels`, `censor_custom` → `[DATO_PERSONALIZZATO_N]`):** consente di indicare in *Impostazioni › Protezione e modelli* fino a 20 tipi di dato specifici del proprio dominio separati da virgola (es. *numero pratica, codice cliente, nome progetto*) rilevati zero-shot da GLiNER2-PII, protetti in `NEVER_RELEASE` nel Sistema 2 e ripristinati automaticamente dal Vault.
- **OCR Ensemble parallelo (`RapidOCR PP-OCRv5 Mobile Latin` + `EasyOCR`, `models/rapidocr-ppocrv5`, `ocr_mode`):** aggiunto `RapidOCR PP-OCRv5` ONNX (`13,3 MB`, Apache 2.0) in esecuzione parallela con `EasyOCR` con fusione intelligente dei riquadri (`ensemble` predefinito: **100% `60/60`** PII su 6 scansioni realistiche storte/fax/multilingua; selezionabile in *Impostazioni › Sistema e registro* anche `rapidocr` — **4,5× più veloce**, `59/60` = `98,3%` — o `easyocr`).
- **Audio Ensemble offline (`NVIDIA Parakeet TDT 0.6B v3` + `Whisper Small`, `models/parakeet-tdt-0.6b-v3`, `speech_engine`):** aggiunto `Parakeet TDT 0.6B v3` ONNX INT8 (`670 MB`, CC-BY-4.0, 25 lingue europee) nel worker isolato `speech_worker.py` e in `formats/audio.py` con scelta per segmento del trascritto più accurato e cross-redazione fuzzy (cifre ≥6 e nomi/enti) dei PII parlati (`ensemble` predefinito; selezionabile anche `parakeet` — **5× più veloce**, `5,8 s` su 36 s di parlato — o `whisper` per 99 lingue).
- **Supporto `reasoning_effort` per `Inkling 2` (Thinking Machines Lab):** aggiunto riconoscimento in `germano/providers.py` per endpoint locali e OpenRouter.

### Migliorato
- **Interfaccia Dashboard bilingue IT/EN (`templates/index.html`, `static/script.js`):** nuovi controlli con tooltip completi IT/EN e rispetto di `lock_settings`/profilo PA per `enable_model_gliner2`, `censor_custom`, `custom_pii_labels`, `ocr_mode` e `speech_engine`.
- **Motore condiviso Server/Client (`germano/daemon_api.py`, `germano/remote_engine.py`, `server.py`):** inoltro di `enable_model_gliner2`, `custom_pii_labels`, `ocr_mode` e `speech_engine` (con `alt_segments`) tra Client e Server LAN e aggiornamento di `/api/v1/status` (`gliner2_pii`, `ocr_rapidocr`).
- **Installer più compatto (-735 MB sui modelli):** nonostante l'aggiunta di 3 nuovi modelli (11 modelli locali totali), la cartella `modelli/` scende da `4,29 GB` a **`3,55 GB`** con 0 nuove dipendenze binarie compilate (6 wheel 100% pure-Python identici su Windows, Linux e macOS).
- **Documentazione offline e online (`GUIDA_OFFLINE.html`, `templates/guide.html`, `README.md`, `README.en.md`):** aggiornati tutti i capitoli su modelli (11 modelli in 3 ensemble ONNX), 19 categorie + zero-shot, prestazioni e requisiti RAM.

### Verificato
- Collaudo end-to-end sul motore reale v1.10 (`test_v110_motore_reale.py`): caricamento parallelo di tutti gli 11 modelli/ensemble in **10 s** (`onnx-q4` ~645 MB RAM), **109/110 (99,09%)** sui 12 documenti difficili con round-trip Vault 100%, categorie personalizzate zero-shot (`[DATO_PERSONALIZZATO_1]` + `NEVER_RELEASE`), OCR `rapidocr` **59/60 (98,3%)** e `ensemble` **60/60 (100%)** + oscuramento visivo `process_image`, Audio `ensemble` e `parakeet` **0 leak** su 3 registrazioni (inclusa telefonata rumorosa 8 kHz), API `/api/settings` e controlli UI Edge headless.
- Suite di non-regressione completa **66/66 OK** su `germano.ai-1.10` (`test_fable_phase2.py` **42/42 OK**, `test_fable_audit.py` **10/10 OK**, `test_audit_fixes_100.py` **14/14 OK**), coerenza 6 alberi **4/4**, 9 guide identiche con parità IT/EN **15/15** capitoli, `0` `__pycache__`.

## [1.00] - 2026-11-22

### Migliorato
- **Dock rapido modello ed effort nella barra del compositore (`static/harness.js`, `static/harness.css`, `remote/harness.js`, `remote/harness.css`):** i due pulsanti separati *Modello* e *Parametri* sono stati unificati in un'unica capsula compatta a segmenti (`[ ● Sistema ⌄ | Modello ▾ | effort ▾ | ⚠️ ]`) che consente di cambiare **modello** ed **effort** (o `reasoning_effort` / `thinking`) direttamente dalla barra in un clic, con adattamento immediato dei livelli al modello scelto.
- **Menu AI unificato con schede immediatamente configurabili per ogni sistema disponibile:** aprendo il menu compaiono insieme tutti i sistemi rilevati e pronti (es. Antigravity CLI, Claude Code, modelli locali avviati, servizi cloud con chiave), ciascuno dotato subito sotto al proprio nome dei controlli rapidi `[ Modello ▾ ]`, `[ effort ▾ ]` e del pulsante `[ Parametri ▾ ]` per espandere inline i parametri avanzati (permessi, YOLO, strumenti CLI, turni massimi, temperatura, token massimi, `Ripristina predefiniti`). Ogni sistema si configura sul posto in modo del tutto indipendente (es. Antigravity su un modello/effort e Claude Code su un altro) anche prima di selezionarlo.
- **Popolamento immediato del catalogo Antigravity CLI (`server.py`, `static/harness.js`):** avvio immediato non bloccante del refresh di `agy models` alla prima apertura e aggiornamento automatico del dock appena pronto (~1–2 s), senza attendere il ciclo periodico di 12 s.
- **Prestazioni rilevamento & desktop (`germano/detect.py`, `germano/speech_worker.py`, `germano_desktop.py`):** sostituito `EMAIL_RE` quadratico con `email_spans()` lineare e indicizzato `Propagator` ad albero (20.000 indirizzi in <1 s invece di 149 s); conversione audio `float32` sul posto senza copie intermedie; `_browser_procs` interroga solo i processi browser (15 ms → 1,2 ms/ciclo).
- **Guida offline e online (`GUIDA_OFFLINE.html`, `templates/guide.html`):** indice sinistro *sticky* solo in modalità desktop (`>= 993 px`) con navbar ferma in cima allo scroll ed evidenziazione precisa del capitolo attivo.

### Corretto
- **Layout su schermi stretti (`<= 1180 px`, `static/harness.css`, `remote/harness.css`):** corretta la griglia CSS dell'Harness quando la barra delle conversazioni è aperta in sovrapposizione su mobile/tablet (`grid-template-columns: minmax(0, 1fr)`), garantendo area chat a piena larghezza e popover sempre nel viewport (`0 px` overflow a 390 px e 360 px).
- **Hardening completo di sicurezza, affidabilità, privacy e parser (audit architetturali completi su suite, motore, proxy, tutti i formati, client, build e frontend):**
  - *CSRF, Host, Limiti & Auth:* validazione rigorosa `Host`, `Origin` (porta esatta) e `Sec-Fetch-Site` su tutte le mutazioni di `server.py` e `client_ui.py`; limiti body per-rotta estesi a tutte le `/api/*` e applicati anche su `Transfer-Encoding: chunked` con risposte `413` sempre JSON; campi multipart testuali fino a 8 MB e taglio cronologia lato client (`historyFor`); cap allegati 150 MB controllato prima della lettura in RAM; `LoginLimiter` atomico, cap sessioni, revoca web+MCP su `delete_user` e `Sessions._load()` resiliente su file corrotti.
  - *Motore, Sistema 2, Proxy, Harness & Vault:* fail-closed in `classify_many()` e `scan_image()` se Privacy Filter, Italian NER o OCR attivi non sono caricati; precedenza assoluta di `NEVER_RELEASE` sulle regole in Sistema 2, chiave `llama-server` passata via `LLAMA_API_KEY` (non in argv) e sanitizzazione prompt-injection sul contesto grezzo; pulizia surrogati UTF-16 isolati prima di tokenizer/JSON/NDJSON/SSE; fail-closed `415` su URL media esterni e `data:<mime>;base64,...` sotto chiavi arbitrarie in `proxy.py` + fix `StreamRewriter` (`tool_calls: null` e `flush()`); watchdog locale a inattività (`300 s`, tetto `LOCAL_RUN_MAX = 3600 s`) vs tetto totale LAN; gestione `restore_text` overflow senza 500, snapshot atomico `BEGIN...COMMIT` in `VaultReader._update()`, `begin_job()`/`clear()`, `flush()` prima della consegna file, `path_too_long()` solo Windows, `_THREAD_LANG`, `_session_log` e `run.abort("error")`.
  - *MCP/UTCP:* `generation` propagata a `SCOPES.create()` in `germano_anonymize_file` e `germano_workflow_roundtrip`; `HEAD /mcp/sse` senza apertura sessioni + `SseHub._drop_unattached()`; `MAX_BATCH=32` e `drop_principal()`.
  - *Parser multi-formato (tutti i 16 moduli):* protezione zip-bomb, rifiuto nomi duplicati ZIP e rimozione `huge_tree` (OOXML/ODF/markup/detection); UTF-16/UTF-32 senza BOM, CSV `doublequote=True` e blob `data:`/Base64 in JSON/XML/HTML; EML con header RFC 2047 decodificati a elenco aperto, `message/rfc822` codificati e fail-closed su errore applier; OOXML (`displayName` solo `<person>`, `app.xml`, commenti PPT, grafici/chartex, formule/convalide/celle numeriche/pivot, rinomina fogli, `word/settings.xml`, immagini opache rimosse); ODF (celle valore → testo, nomi fogli, `ObjectReplacements`, firme, OLE); RTF (`\uc` limitato, commenti/`\info`/`\sp`, immagini `\pict` analizzate o rimosse, surrogati `\u`); immagini (commenti JPEG/GIF ripuliti, fail-closed su immagini corrotte); PDF (ritaglio `/CropBox`, `/Alt`/`/ActualText`, `/Thumb`/`/DSS`/`/Perms`/`/XFA`/`/Sig`, `Info` pulito, allegati/link); P7M (`sniff_ext` + profondità BER); 7-Zip senza doppio conteggio e numeri lunghi XLS.
  - *Updater, AI Assist, Client, Build & Frontend:* host esatto `download.germano.ai`, `version.json` in flusso (cap 1 MB), SHA-256 obbligatorio + ri-verifica prima di `Popen()`, Authenticode fail-closed RDN esatto per Ollama; `agy_refresh` ripristina `busy` su qualsiasi errore; `providers.py` riporta sempre il motivo dopo 4 adattamenti HTTP 400; `safe_filename` esteso e `recover_probe` in `germano_install.py`; `germano-client` con `_NoRedirect`, `/api/harness/v2/param_schema`, gestione `ClientError`/`UpdateError`/`502`/stdout MCP puro JSON-RPC; `crea_version_json.py` confronta SHA-256 anche a parità di dimensione; frontend `harness.js`/`remote.js`/`script.js` con fix Stored XSS sui contatori `usage`/meta (`num()`), segnaposto PUA preservati nello syntax highlighter, wipe completo cross-user (Glass Window + Sanitizzazione manuale) al logout/cambio utente, badge Markdown `[![Logo](img)](url)`, autolink, `isTableSep` lineare, `refreshTargets` e `pollStatus(fresh)` coalesced.

### Verificato
- Suite di verifica completa **66/66 OK** (`test_fable_phase2.py` **42/42 OK** con controprova **0/42** sul codice precedente, `test_fable_audit.py` **10/10 OK**, `test_audit_fixes_100.py` **14/14 OK**), 5 suite live Edge headless su Dashboard/Remote/Client/Harness (**5/5 OK**), collaudo documenti reali DOCX/XLSX/PPTX, coerenza 6 alberi **4/4**, 164 `.py`, 9 guide identiche con parità IT/EN **15/15** capitoli, `0` `__pycache__`.

## [0.99] - 2026-11-21

### Migliorato
- **Parametri dinamici relativi al modello scelto (`germano/harness.py`, `germano/providers.py`, `server.py`, `static/harness.js`, `remote/harness.js`):** il selettore *Parametri* mostra ora **solo i parametri realmente supportati dal singolo modello selezionato**, con valori ammessi, range, visibilità condizionale (`show_if`/`hide_if`), predefiniti ottimali e salvataggio separato in `localStorage` per coppia `(destinazione, modello)`:
  - **Antigravity CLI (`agy`):** raggruppamento automatico dell'output di `agy models` per modello base (da 27 varianti duplicate agli 11 modelli base con etichette leggibili) estraendo i livelli di `--effort` reali di ciascuno (`Gemini 4 Neon`/`Hydrogen`: `low..xhigh`, default `xhigh`; `Gemini 3.8 Flash`/`Carbon`/`Argon`/`Claude Opus 5.5`/`Sonnet 5.5`: `low..high`, default `high`; `Orchestrator` e `GPT-OSS 120B (Medium)`: nessun campo sforzo). Migrazione trasparente di eventuali ID con suffisso salvati in precedenza (es. `gemini-3.8-flash-medium` → `gemini-3.8-flash`).
  - **Claude Code (`claude-code`):** elenco aggiornato (`fable`, `opus`, `sonnet`, `haiku`, `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`, `claude-opus-4-7`, `4-6`, `haiku-4-5`) con sforzo `--effort` differenziato per famiglia (es. `fable`/`opus`/`4.7+`/`5.x` fino a `xhigh`/`max`; `haiku-5-5` fino a `high`; nessun `--effort` su `claude-haiku-4-5` e modelli `3.x`/`4.5`).
  - **Tutti i 19 servizi API e locali:** profili dedicati per modello (es. OpenAI `gpt-5.4`/`5.2` con `max_completion_tokens` e `temperature`/`top_p` visibili solo quando `reasoning_effort=none`; `o1`/`o3`/`o4-mini` senza `temperature`/`top_p`; `gpt-4o`/`4.1` senza `reasoning_effort`; Anthropic `5.x`/`4.7+` senza `temperature`/`top_p`, `4.6` con `temperature` 0–1 nascosta se `thinking=enabled`, `haiku-4-5` senza `effort`; `deepseek-reasoner`/`kimi-k3` senza `temperature`/`top_p`; `glm-5.3` senza `enable_thinking=off`; `mistral` `temperature` 0–1.5; modelli locali di ragionamento con `reasoning_effort`, chat standard senza).
  - **Nuova rotta `GET /api/harness/v2/param_schema?target=...&model=...`:** consente all'interfaccia di adattare i parametri in tempo reale anche per modelli personalizzati digitati a mano o caricati via *Elenca*.

### Corretto
- **Antigravity CLI (`agy.exe`) in modalità YOLO locale (`germano/harness.py`):** rimosso `"toolPermission": "auto"` da `AGY_SESSION_SETTINGS_YOLO` (rifiutato dal parser `--settings` di `agy`) e omesso `--mode auto` quando è già attivo `--dangerously-skip-permissions` (`permission_mode = always-proceed`, zero avvisi e zero conflitti `--model`/`--effort`).

### Verificato
- Collaudo end-to-end su binario reale `agy.exe` (**13/13** combinazioni modello + `argv` accettate con `rc=0` e 0 conflitti), suite backend su tutti i 19 servizi + CLI, collaudo UI live in Edge headless su `cli:agy`, `cli:claude-code`, `cloud:openai` (incluso modello custom via `/api/harness/v2/param_schema`) e `cloud:anthropic` (0 errori console, 0 overflow a 1280 px e 390 px), coerenza 6 alberi **4/4**, 164 `.py`, parità guida IT/EN **15/15** capitoli.

## [0.98] - 2026-11-21

### Migliorato
- **Menu modelli pulito all'apertura (`static/harness.js`, `static/harness.css`, `remote/harness.js`/`.css`):** aprendo il selettore delle AI in basso a destra vengono mostrati immediatamente **solo i modelli rilevati e pronti all'uso** (modelli locali in esecuzione, CLI rilevate come Antigravity CLI e Claude Code, servizi cloud già configurati e *Solo protezione*). Tutti gli altri servizi non avviati o senza chiave API sono raccolti nella riga collassabile **› Altri modelli e servizi**, chiusa di default e apribile con un clic sulla freccina (o automaticamente durante la ricerca).
- **Tendina completa dei modelli (`<select>`) con etichette leggibili (`germano/ai_assist.py`, `server.py`, `static/harness.js`):** sostituito l'`<input list>` (`<datalist>`) con un vero `<select>` sia nel selettore AI sia nel popover *Parametri*, così cliccando la tendina compaiono **sempre tutte le opzioni disponibili** indipendentemente dal modello già selezionato (ad es. tutti i 27 modelli di Antigravity CLI con nome leggibile e ID, come *Gemini 4 Neon (XHigh)*, *Claude Opus 5.5 (High)*, *Gemini 3.8 Flash (Medium)*, più *Predefinito (auto)* e *Altro modello (scrivi nome)…* per nomi personalizzati).
- **Aggiornamento reattivo elenco modelli:** il rilevamento periodico aggiorna automaticamente la tendina appena i modelli di `agy models` terminano il caricamento in background, senza chiudere i campi in modifica.

### Verificato
- Collaudo UI in Edge headless sul selettore modelli (menu collassato solo rilevati, espansione via freccina, tendina completa a 29 opzioni su Antigravity CLI con `gemini-3.8-flash-medium` già attivo, 0 errori console, 0 overflow a 1280 px e 390 px): **7/7** superati; suite backend effort+YOLO **85/85**; coerenza 6 alberi **4/4**, 164 `.py`, parità guida IT/EN **15/15** capitoli.

## [0.97] - 2026-11-20

### Aggiunto
- **Sforzo di ragionamento (`reasoning_effort`) per Qwen e per tutti i modelli:** nel selettore *Parametri* della chat protetta (**Dashboard**, **Remote Control** e **Germano Client**), lo **Sforzo di ragionamento** compare ora come primo controllo su **tutti i 19 servizi API cloud e modelli locali** (Qwen, Qwen Token Plan / Qwen4-Max, Qwen Coding Plan, GLM / Z.ai, OpenAI, Anthropic, Google Gemini, DeepSeek, Grok / xAI, OpenRouter, Kimi / Moonshot, Meta Muse, Mistral, Perplexity, Groq, Ollama, LM Studio, Jan), oltre alle CLI **Claude Code** e **Antigravity (`agy`)**.
- **Gamma completa di livelli (`none`, `low`, `medium`, `high`, `xhigh`, `max`):** per tutti i servizi compatibili OpenAI (cloud e locali) sono disponibili tutti i livelli da `none` (disattivo) fino a `xhigh` e `max`; per **Anthropic API** il livello selezionato (`low`…`max`) viene inviato nativamente come `output_config: {"effort": ...}` (affiancato a `thinking` / `thinking_budget`); per **Qwen** e **GLM** affianca `enable_thinking` (`on`/`off`), omettendo `reasoning_effort` se `enable_thinking` è impostato esplicitamente su `off`.

- **Predefiniti massimi pronti all'uso (effort massimo + YOLO locale):** tutti i modelli partono con lo sforzo di ragionamento al massimo supportato (`max` su Claude Code, Antigravity CLI e Anthropic API; `xhigh` su Qwen e su tutti gli altri 18 servizi cloud e locali, con step-down automatico se un modello non accetta il livello). Su questo computer (solo locale) **Claude Code** e **Antigravity CLI (`agy`)** partono in modalità YOLO (`--dangerously-skip-permissions`, strumenti abilitati e `--mode auto` su `agy`), sempre disattivabile dal selettore *Parametri* riportando `restricted`/`strict` e sempre bloccata (`403`) per i client della rete.

### Migliorato
- **Fallback e step-down resiliente su HTTP 400 (`chat` e `stream_chat`):** se un modello o un endpoint rifiuta un livello di effort superiore a quello supportato (ad es. `max` su un modello che accetta fino a `xhigh` o `high`), Germano scala automaticamente al livello inferiore supportato (`max` → `xhigh`/`high`, `xhigh` → `high`) prima di omettere il campo; la stessa gestione resiliente vale ora sia per lo streaming sia per le chiamate sincrone e include `output_config`.
- **Etichette UI chiare:** nel selettore parametri il valore `none` di `reasoning_effort` viene mostrato come *none · disattivo* / *none · off* (distinto da *none · solo testo* degli strumenti CLI).

### Verificato
- Collaudi automatici sui 19 servizi (`param_schema_for`, `validate_params`, `_apply_params`, `_adapt_400_body`, step-down `max`/`xhigh`/`high`/omit, coerenza Qwen/Anthropic/Ollama, anti-injection) e coerenza dei 6 alberi (`4/4`, `164` file `.py`, parità guida IT/EN `15/15` capitoli).

## [0.96] - 2026-11-20

### Aggiunto
- **Selettore dei parametri del modello (Dashboard, Remote Control e Germano Client):** accanto al selettore AI/modelli in basso a destra compare un secondo pulsante compatto (*Parametri*) con riepilogo dei valori attivi, indicatore di avviso quando sono attive opzioni avanzate della CLI, scelte rapide del modello sincronizzate col selettore esistente, persistenza per destinazione (`localStorage`) e *Ripristina predefiniti*.
- **Parametri per Claude Code CLI (`cli:claude-code`):** modelli rapidi (`default`, `opus`, `sonnet`, `haiku`, `claude-opus-4-6`, `claude-sonnet-4-6`, `claude-haiku-4-5` + campo libero), sforzo di ragionamento (`--effort`: `low`, `medium`, `high`, `xhigh`, `max`), modalità permessi (`restricted` predefinito sicuro, `default`, `acceptEdits`, `plan`, `dontAsk`, `bypassPermissions`), *Salta i permessi* (`--dangerously-skip-permissions`, solo locale), strumenti CLI (`none` / `default`, solo locale), turni massimi (`--max-turns` 1–50) e modello di riserva (`--fallback-model`).
- **Parametri per Antigravity CLI (`cli:agy`):** sforzo di ragionamento (`--effort`), mantenendo sempre gli strumenti bloccati (`toolPermission: "strict"`).
- **Parametri per servizi API e modelli locali:** `temperature` (0.0–2.0), `max_tokens` (256–32768 UI / fino a 65536 server), `top_p` (0.0–1.0), `reasoning_effort` (OpenAI, OpenRouter, xAI, Gemini, DeepSeek), `thinking` + `thinking_budget` (Anthropic, adeguando `max_tokens` e omettendo `temperature`/`top_p` quando attivo), `enable_thinking` (Qwen, GLM). Fallback resiliente su HTTP 400 per campi opzionali non accettati dal provider (inclusa rinomina `max_tokens` → `max_completion_tokens` su OpenAI).
- **Trasparenza e sicurezza:** `param_schema` esposto in `GET /api/harness/v2/targets`; validazione stretta lato server in `POST /api/harness/v2/run` (whitelist rigorosa, nessuna command injection; dalla LAN le opzioni locali non compaiono nello schema e vengono respinte con `403`, i valori non validi con `400`). Nella Glass Window compaiono la riga di comando/JSON completa, il riepilogo *Parametri usati* e l'avviso quando il profilo sicuro della CLI è disattivato.

### Migliorato
- **Documentazione offline e online riorganizzata:** rimosse le premesse lunghe e i riferimenti a singole versioni/novità dalla guida, organizzando ogni argomento nel proprio capitolo (15 capitoli in parità IT/EN).
- **Interfaccia mobile della Dashboard e popover:** risolto lo scorrimento orizzontale dell'intestazione sotto i 390 px (pulsanti compatti a sole icone ≤720 px) e aggiunto il posizionamento automatico (`clampPop`) per mantenere i popover dei selettori sempre dentro lo schermo.

### Verificato
- Collaudi automatici backend dei parametri e della sicurezza: **127/127** superati; non-regressione assistente AI: **72/72**; interfaccia in Edge headless IT/EN (1280/390/360 px): **40/40** (0 errori console); coerenza 6 alberi (`4/4`, 164 file `.py` compilati senza errori).

## [0.95] - 2026-11-14
Germano AI v0.95 - **Server MCP e UTCP: Germano nei flussi di lavoro in ingresso e in uscita**. Claude Desktop, Claude
Code, Google Antigravity, Cursor, Windsurf, Visual Studio Code, Gemini CLI, n8n, agenti e script usano Germano come
strumento: **in ingresso** anonimizza testi e documenti, ispeziona i dati personali e blocca le fughe prima che
qualcosa esca; **in uscita** ripristina i dati originali nelle risposte. Gli stessi 8 strumenti sono offerti dal
Server MCP (Streamable HTTP, SSE e stdio), dal manuale UTCP, da OpenAPI e da nuove API REST, con un solo registro e le
stesse regole di sicurezza. Motore di protezione, modelli locali e formati sono quelli della 0.91.

### Aggiunto - Server MCP (Model Context Protocol)
- **Streamable HTTP** su `http://127.0.0.1:8181/mcp`: `POST` (JSON-RPC 2.0, anche in lotti; notifiche e risposte del
  client → `202 Accepted`), sessioni con `Mcp-Session-Id` (sessione scaduta → `404`, il client ripete `initialize`),
  `DELETE /mcp` chiude la sessione, `GET /mcp` con `Accept: text/event-stream` → `405` (nessun flusso spontaneo dal
  server), `GET /mcp` da browser → descrizione JSON.
- **SSE legacy** (revisione 2024-11-05, per n8n e i client meno recenti): `GET /mcp/sse` apre il flusso e annuncia
  l'endpoint, `POST /mcp/messages?session_id=...` → `202` e la risposta arriva sul flusso.
- **stdio**: `server.py --mcp-stdio` (o `python -m germano.mcp_server` dalla cartella del programma). Sullo stdout
  solo messaggi JSON-RPC. Se Germano è aperto con la stessa cartella dati fa da **ponte** verso `/mcp` (stesso motore,
  stesse statistiche); altrimenti lavora **nel proprio processo**: avvia il motore alla prima richiesta e lo chiude con
  il client MCP. Un solo motore per cartella dati (blocco `state/daemon.lock`); il Vault è scritto solo dal motore
  (SQLite in WAL) e letto dagli altri processi. Opzioni `--mcp-bridge` (solo ponte) e `--mcp-inprocess`. Il server
  scrive la propria porta in `state/server.json` per il ponte.
- **Revisioni del protocollo:** 2025-11-25, 2025-06-18, 2025-03-26 e 2024-11-05, negoziate in `initialize` (una
  revisione sconosciuta riceve la 2025-11-25). La revisione 2026-07-28 elimina l'handshake: i client «dual-era» (es.
  SDK Python ufficiale `mcp` 2.3) provano `server/discover`, ricevono un errore classico e tornano da soli a
  `initialize` — verificato.
- **Metodi:** `initialize`, `ping`, `tools/list`, `tools/call`, `resources/list`, `resources/read`,
  `resources/templates/list`, `prompts/list`, `prompts/get`, `logging/setLevel`.
- **8 strumenti** con `inputSchema` e `outputSchema` (JSON Schema), `title`, `annotations` (`readOnlyHint`,
  `destructiveHint`, `idempotentHint`, `openWorldHint`) e risultato sia in `structuredContent` sia come testo JSON
  (compatibilità universale); argomenti non validi → risultato con `isError` (non errore di protocollo):
  - **ingresso:** `germano_anonymize_text` (testo o elenco `texts[]`, mascheramento `numbered`/`generic`/`blackout`,
    Sistema 2 facoltativo, `restore_scope` per l'uscita, `mapping` solo su richiesta), `germano_anonymize_file`
    (PDF, Office, OpenDocument, RTF, EML, TXT, CSV, JSON, HTML, XML, immagini con OCR/volti/firme/targhe, audio,
    archivi: da `file_path` o `content_base64`, verso `output_path` o in base64, anteprima del testo anonimizzato),
    `germano_inspect_entities` (posizione, categoria, punteggio e livello Sistema 1/Sistema 2, decisioni del Sistema 2,
    **sola lettura**: nessuna voce nel Vault), `germano_leak_check` (testo o payload JSON qualsiasi, con il percorso
    JSONPath di ogni dato trovato; `safe=true` solo se non resta nulla; valori omessi di default);
  - **uscita:** `germano_deanonymize_text` e `germano_deanonymize_file` (solo le etichette presenti, `restored_count`,
    `unmatched_placeholders`; scrittura su `output_path` consigliata per gli assistenti nel cloud);
  - **verifica e stato:** `germano_workflow_roundtrip` (ingresso → risposta esterna o simulata → uscita, ripristino
    limitato alle etichette del ciclo, controllo che nel testo uscito non resti nulla) e `germano_status` (motore,
    Sistema 1/2, Vault solo con conteggi, indirizzi, invocazioni).
- **Risorse:** `germano://status`, `germano://capabilities`, `germano://utcp-manual`, `germano://workflow-guide`.
  **Prompt:** `sanitize-before-send`, `restore-after-reply`, `workflow-input-output-audit`.

### Aggiunto - UTCP, OpenAPI e API REST per i flussi di lavoro
- **Manuale UTCP 1.0** (`utcp_version` 1.0.1, `manual_version` 1.0.0) su `/utcp`, `/.well-known/utcp.json` e
  `/api/v1/utcp`: solo le chiavi standard (il client TypeScript ufficiale rifiuta quelle in più), un
  `tool_call_template` HTTP per strumento con l'indirizzo costruito dall'host della richiesta, `body_field: "body"`
  (gli argomenti diventano il corpo JSON), `tags` per fase (`input`, `output`, `workflow`, `status`...) e, quando il
  manuale è chiesto dalla rete, autenticazione `api_key` con `Authorization: Bearer ${API_TOKEN}`. Varianti
  `?format=extended` (con `info`, per rs-utcp) e `?format=legacy` (formato 0.1 con `tool_provider`/`provider_type`).
- **OpenAPI 3.1** su `/openapi.json` (8 operazioni, stessi schemi; anche un client UTCP lo registra da solo).
- **API REST:** `POST /api/v1/anonymize-text`, `/api/v1/anonymize-file`, `/api/v1/inspect-entities`,
  `/api/v1/leak-check`, `/api/v1/deanonymize-text`, `/api/v1/deanonymize-file`, `/api/v1/workflow-roundtrip` e
  `GET /api/v1/status` (corpo JSON con gli argomenti, anche nella forma `{"body": {...}}`). Le API locali esistenti
  (`/api/v1/anonymize`, `/api/v1/anonymize_text`, `/api/v1/deanonymize_text`, `/api/v1/deanonymize_file`,
  `/api/status`) restano invariate.
- **Un solo registro** (`germano/integrations.py`) per MCP, UTCP, OpenAPI e REST: stessi nomi, schemi e gestori.

### Aggiunto - Impostazioni › Integrazioni MCP e UTCP
- Indirizzi pronti all'uso (Streamable HTTP, SSE, manuale UTCP, OpenAPI) e comando stdio, con **Copia configurazione
  MCP** (stdio), **Copia configurazione HTTP** e **Copia URL UTCP**; stato dal vivo: strumenti esposti, invocazioni
  (riuscite, bloccate, errori), sessioni MCP aperte, revisioni MCP/UTCP e controllo del manuale UTCP.
- **Collega con 1 clic** per i client trovati su questo computer: Claude Desktop, Claude Code, Google Antigravity,
  Cursor, Windsurf, Visual Studio Code e Gemini CLI. Registra Germano (stdio) cambiando solo la voce «germano», dopo una
  **copia di sicurezza** del file (`.germano-backup-…`, ultime 5); i file con commenti (JSONC) non vengono toccati.
  Stati: Collegato, Da aggiornare, Rilevato, Non rilevato, Da configurare a mano; anche **Scollega**.
- **Prova il flusso Ingresso → Uscita** (tre riquadri: testo uscito anonimizzato, risposta, testo ripristinato) e
  **Controllo fughe**.
- **Token delle integrazioni** (mostra, copia, nuovo), indirizzi di rete in modalità Server, interruttore **Avvia il
  motore automaticamente per i flussi di lavoro** e cartelle consentite per i percorsi dei file. In italiano e inglese.

### Aggiunto - Germano Client
- `client mcp`: Server MCP stdio su questo PC che inoltra al Server MCP del Germano Server, con il token delle
  integrazioni (`client config --api-token <token>`) o la sessione dell'utente; `client utcp` mostra indirizzi
  MCP/UTCP/OpenAPI e strumenti del server (`--json` per il manuale completo).

### Sicurezza
- **Fail-safe:** anonimizzazione, ispezione e controllo delle fughe passano dal motore; se non è pronto la richiesta
  è **bloccata** (`status: "blocked"`, HTTP `503`) e il testo originale non viene mai restituito come sicuro (il
  controllo delle fughe non risponde mai `safe=true` senza motore). Con l'interruttore attivo (predefinito) una
  richiesta MCP/UTCP avvia il motore e ne attende il caricamento (fino a 120 secondi, circa un minuto la prima volta).
- **Vault:** nessuno strumento elenca o scarica il Vault; lo stato riporta solo conteggi per tipo. Il ripristino
  sostituisce solo le etichette presenti nel testo o nel file ricevuto (al massimo 5.000 diverse per testo).
- **Rete locale** (solo con la parte Server attiva): MCP, SSE e API v1 vogliono il **token delle integrazioni**
  (`Authorization: Bearer <token>`, creato da Germano e mostrato solo nella Dashboard) o la sessione di un utente
  (gestione utenti attiva), anche con l'accesso libero; manuale UTCP e OpenAPI restano descrizioni pubbliche senza
  dati. Dalla rete il ripristino richiede il `restore_scope` della propria anonimizzazione (in memoria, 24 ore) o la
  `mapping` del chiamante: mai il Vault intero. Le API locali preesistenti restano solo locali.
- **Percorsi dei file:** `file_path`/`output_path` solo da questo computer, assoluti, dentro Documenti, Desktop,
  Download, le cartelle di lavoro o quelle aggiunte in `integration_allowed_dirs` (config.json); mai Vault e report,
  stato, configurazione, programma, cache e modelli, cartelle o file nascosti; nessuna sovrascrittura senza
  `overwrite`. Un file indicato per percorso senza `output_path` finisce nella cartella `output`.
- **Origine:** MCP (anche SSE), API v1 e pannello accettano solo la stessa origine della Dashboard o nessuna origine
  (client MCP, n8n, curl): una pagina web di un altro sito o di un'altra porta riceve `403`. Il collegamento 1-clic
  risponde solo a questo computer, vuole un corpo JSON e rispetta `lock_settings`.
- Le modifiche per singola richiesta possono solo **aumentare** la protezione (Sistema 2 spento, etichette generiche
  o ████, ispezione senza Vault) e valgono anche con il profilo PA.
- Il testo ripristinato contiene dati personali: descrizioni degli strumenti e istruzioni MCP chiedono agli assistenti
  che girano nel cloud di scriverlo su file (`output_path`) invece di riceverlo.

### Modificato
- Motore (`daemon_api.py`): modifiche per richiesta «solo più protettive» e posizioni dei dati trovati per
  l'ispezione e il controllo delle fughe. `common.py`: impostazioni `integration_token` e
  `integrations_autostart_engine`. La console del server mostra anche gli indirizzi MCP e UTCP.

### Collaudi
- 158/158 controlli end-to-end e di sicurezza sui sorgenti 0.95 (MCP HTTP/SSE/stdio come ponte e nel processo, UTCP,
  OpenAPI, REST, file DOCX e TXT in ingresso e in uscita, percorsi vietati, rete simulata con e senza token, fail-safe
  a motore fermo, collegamento 1-clic su una cartella utente di prova, Germano Client).
- 58/58 con le **SDK ufficiali**: `mcp` 2.3.0 (Streamable HTTP in modalità auto con ripiego da 2026-07-28, SSE, stdio)
  e `utcp` 1.2.0 + `utcp-http` 1.1.15 (registrazione da `/utcp`, `/.well-known/utcp.json` e `/openapi.json`,
  chiamate e ricerca per tag).
- 15/15 dell'interfaccia in Edge headless (italiano e inglese, 1400/860/390 px, nessun errore in console); 72/72 test
  dell'assistente di configurazione della 0.91.

### Limiti noti
- `python-utcp` accetta `http://` solo verso indirizzi di loopback: da un altro computer servono HTTPS (es. un proxy
  inverso con TLS) oppure MCP o le API REST.
- `restore_scope` vive in memoria per 24 ore e si perde al riavvio di Germano: per i flussi lunghi dalla rete chiedi
  `return_mapping: true` e passa `mapping` al ripristino.
- La revisione MCP 2026-07-28 (senza handshake) non è ancora supportata in modo nativo: i client dual-era ripiegano da
  soli sulle revisioni precedenti.
- Il collegamento 1-clic non modifica i file con commenti (es. `mcp.json` di VS Code in JSONC): si copia la
  configurazione a mano.

## [0.91] - 2026-11-14
Germano AI v0.91 - **assistente di configurazione delle AI**. Accanto a ogni AI rilevata Germano dice che cosa manca
per usarla e lo fa con un clic: installa Google Antigravity CLI (`agy`) e la usa in Chatbot e Agenti AI con l'account
di Antigravity Desktop, aggiunge Qwen 4 Max e GLM 5.3, collega senza copiarle le chiavi già configurate in altri
strumenti e rende utilizzabili Ollama, LM Studio e Jan anche quando sono spenti o non ancora installati. Motore di
protezione, modelli locali e formati supportati sono quelli della 0.90.

### Aggiunto - Assistente di configurazione delle AI
- **Pulsante contestuale** sulla riga di ogni AI nel selettore dei modelli in basso a destra e accanto alle **AI
  rilevate** in *Impostazioni › AI, chiavi e Chatbot*: «Installa CLI», «Accedi», «Configura», «Avvia», «Installa»,
  «Scarica modello», «Recupera chiave». Apre la finestra dell'assistente con lo stato verificato (che cosa è
  installato, con quale account, quali modelli), le azioni possibili, l'avanzamento in tempo reale con «Annulla» e le
  pagine ufficiali.
- Nuovo pannello **Assistente di configurazione** in *Impostazioni › AI, chiavi e Chatbot*, con le schede Google
  Antigravity, Qwen, GLM, Ollama, LM Studio e Jan e una scheda per ogni chiave trovata di altri servizi.
- **Sicurezza:** le rotte `/api/ai/assist/*` rispondono solo a questo computer (dalla rete `403`), respingono le
  richieste di siti esterni (anti-CSRF) e, con `lock_settings`, ogni azione; con `GERMANO_OFFLINE=1` nessun download.
  Le azioni sono ricette fisse, senza shell e senza testo dell'utente tra gli argomenti; i download partono solo dopo
  una conferma esplicita, solo in HTTPS da host consentiti e con l'impronta SHA-512 del produttore e/o la firma
  Authenticode verificate (se la verifica fallisce il file viene scartato). Nessuna chiave o token arriva alla pagina o
  ai registri.
- Remote Control e Germano Client non mostrano l'assistente: configura soltanto le AI del computer su cui gira
  Germano.

### Aggiunto - Google Antigravity CLI (`agy`) in Chatbot e Agenti AI
- **Installa CLI** scarica la CLI ufficiale di Google dal manifesto ufficiale (impronta SHA-512; su Windows anche la
  firma Authenticode «Google LLC») ed esegue il passo ufficiale `agy install` (`%LOCALAPPDATA%\agy\bin` nel PATH
  dell'utente; su macOS e Linux `~/.local/bin/agy`).
- La CLI usa **da sola l'account già collegato in Antigravity Desktop**: l'accesso è condiviso dal portachiavi del
  sistema (Gestore credenziali di Windows, Portachiavi Apple, Secret Service). Germano non legge e non copia mai i
  token: controlla solo che l'accesso esista e mostra l'account in forma oscurata. Se manca: «Accedi con Google».
- **Antigravity CLI (agy)** compare nel selettore con i modelli del tuo account e si usa come le altre AI: messaggio,
  cronologia e allegati partono **già protetti** dallo standard input (una riga NDJSON con le sole etichette) e la
  risposta torna con i dati veri.
- **Esecuzione protetta:** profilo isolato (`USERPROFILE`/`HOME` in `state\agy\home`: nessuna impostazione, hook,
  MCP, plugin o regola dell'utente), cartella di lavoro vuota, impostazioni di sessione restrittive
  (`toolPermission: strict`, regole che negano comandi, file, indirizzi web e MCP), istruzione di non usare strumenti
  e **interruzione immediata** se la CLI annuncia comunque uno strumento; la conversazione salvata dalla CLI viene
  tolta a fine risposta.
- **Trasparenza:** con l'account OAuth la CLI parla solo con Google e non si può indirizzare al Proxy di Germano. La
  Glass Window lo dichiara a ogni richiesta: le istruzioni interne della CLI (circa 10.000 token, con il percorso
  della cartella di lavoro) vanno a Google senza passare dal Proxy, mentre il tuo testo, la cronologia e gli allegati
  sono già anonimizzati. Quando la CLI è installata, mentre la Dashboard è aperta Germano verifica circa ogni 10
  minuti l'accesso e i modelli dell'account con `agy models`: la CLI contatta Google, senza testi né dati dei
  documenti.
- Solo per chi usa questo computer: la CLI non viene mai eseguita per i client della rete (dal Remote Control, per i
  modelli Gemini, resta il servizio «Google Gemini»).

### Aggiunto - Qwen 4 Max e GLM 5.3
- Nuovi servizi via API (anche nel Proxy come `/p/<servizio>/v1` e nel Remote Control), con indirizzi e modelli
  verificati sulla documentazione ufficiale il 14/11/2026:
  - `qwen-token` **Qwen Token Plan (Qwen4-Max)**: `qwen4-max-preview` (anteprima fino al 25/11/2026) e `qwen3.8-max`;
  - `qwen` **Qwen (Alibaba Cloud Model Studio)** a consumo: `qwen3.8-max`, `qwen3.7-plus`, `qwen3.8-flash`;
  - `qwen-coding` **Qwen Coding Plan**;
  - `zai` **GLM (Z.ai)** e `zai-coding` **GLM Coding Plan (Z.ai)**: `glm-5.3`.
- **Recupera configurazione** cerca le chiavi già impostate per altri strumenti (variabili d'ambiente dell'utente,
  Qwen Code, Claude Code configurato verso altri fornitori, OpenCode, Codex, Gemini CLI), sceglie il servizio giusto
  dall'indirizzo (piano e regione) e la **collega senza copiarla**: `state\ai_links.json` contiene solo la fonte e il
  nome della variabile, la chiave si legge al momento dell'uso (una chiave cambiata nella fonte vale subito). Le
  regioni non ancora supportate vengono segnalate e non collegate; «Scollega» toglie il collegamento.
- **Installa Qwen Code** (con Node.js, consigliato il 22 o successivo; su macOS anche con Homebrew), per usare Qwen
  Code con il Proxy di Germano.

### Aggiunto - Modelli locali (Ollama, LM Studio, Jan)
- I modelli già scaricati vengono letti dal disco **anche a servizio spento** (Ollama: `~/.ollama/models` o
  `OLLAMA_MODELS`; LM Studio: `~/.lmstudio/models` e la cartella dei download; Jan: la sua cartella dati) e la riga
  del selettore lo indica («N modelli già scaricati»).
- Ollama: **Installa Ollama** (Windows: `OllamaSetup.exe` ufficiale con firma Authenticode «Ollama Inc.»
  obbligatoria, installazione silenziosa per l'utente; macOS e Linux: pagina ufficiale), **Avvia Ollama** e **Scarica
  modello consigliato** (`qwen3.5:4b`, `gemma4:e4b`, `llama3.2:3b`, `qwen3.5:2b`) con l'avanzamento dall'API locale.
- LM Studio: **Avvia server locale** (`lms server start`, oppure l'app); Jan: **Avvia Jan** (con la nota sul Local
  API Server).

### Modificato
- Germano Client: `client launch agy` spiega che la CLI non si può indirizzare al Proxy e indica le alternative.
- Versione 0.91 nei sei alberi dei sorgenti e nei sei pacchetti; la voce «Versione» della scheda Informazioni
  riassume le novità. Guida offline, README e LEGGIMI aggiornati alle novità.

### Collaudi
- Backend dell'assistente: 72/72 prove (fonti delle chiavi in una cartella personale finta, collegamento senza copia
  e chiave cambiata, regioni non supportate, modelli sul disco, profilo `agy`, CLI finta che tenta uno strumento,
  rotte da questo computer e da una rete simulata, CSRF, `lock_settings`, firme Authenticode), ripetute con lo
  stesso esito sui sorgenti 0.91.
- CLI `agy` 1.5.9 reale nel profilo dell'Harness: risposta corretta e conversazione tolta; uno strumento tentato
  (`run_command`) interrotto da Germano prima dell'uso. Richiesta reale con dati sintetici: a Google sono arrivate
  solo le etichette (`[PERSONA_1]`, `[COD.FISCALE/P.IVA_1]`, `[EMAIL_1]`, `[TELEFONO_1]`).
- Sulla vera app 29/29 prove; Remote Control e Dashboard in Edge headless 9/9.

### Limiti noti
- Con Antigravity CLI le istruzioni interne della CLI vanno a Google direttamente (dichiarato nella Glass Window).
- Su macOS la cartella personale di `agy` non viene isolata (il Portachiavi la segue); Linux e macOS verificati solo
  staticamente.
- Installazione reale di Ollama, LM Studio e Jan e chiamate reali a Qwen e GLM non collaudate dal vivo (provati la
  conferma annullata, il download di un modello con un Ollama simulato e i servizi senza chiave).
- `qwen4-max-preview` è un'anteprima fino al 25/11/2026: dopo quella data l'identificativo va aggiornato.

## [0.90] - 2026-11-14
Germano AI v0.90 - **più veloce e in parallelo, a parità di protezione**. Le misure sono state prese sul motore vero
(PC di collaudo Intel i5-4570, 4 core, 16 GB di RAM, nessuna GPU) confrontando 0.80 e 0.90 sugli stessi file: stessi
dati oscurati, tempi più brevi. Il Proxy protegge ora anche gli argomenti degli strumenti degli agenti AI e i pacchetti
Linux e macOS tornano identici a quelli Windows.

### In sintesi: 0.80 e 0.90 sugli stessi file
| Prova | 0.80 | 0.90 |
|---|---|---|
| PDF digitale di 12 pagine (36.600 caratteri) | 234,6 s | **132,0 s** (-44%, stesse 735 voci di audit) |
| Sistema 2 su un documento di 56 testi | 214,3 s, 75 domande al modello | **52,3 s**, 22 domande (stesse decisioni) |
| Vault con 100.000 voci: salvataggio di un dato nuovo | 308 ms | **1,6-2,6 ms** |
| Vault con 100.000 voci: lettura da parte del server | 496 ms | **4,2 ms** |
| Trascrizione di 284 s di registrazioni | 107-126 s | **66 s** (parole sbagliate: 13,3% → 11,6%) |
| Pagina scansionata (volti, firme, targhe, OCR) | 29,6 s | **26,7 s** (-10%, stesse regioni oscurate) |
| Avvio del motore (disco già in cache) | 26,6 s | **24,2 s** (-8%) |
| Etichette in un PDF di 12 pagine (allineamento) | 1,61 s | **0,18 s** (posizioni identiche) |
| Proxy: cronologia già vista / immagine già protetta | 1,15 s / 1,58 s | **0,01 s / 0,01 s** |

### Migliorato - Motore in parallelo
- **Privacy Filter e Italian NER insieme** sullo stesso lotto di testo (il NER gira in ONNX Runtime in un thread a
  parte): dal 5 all'11% in meno sul solo testo secondo il carico del PC, con risultati identici.
- **Un lock per modello** al posto di un lock unico: Privacy Filter, Italian NER, OCR, volti, firme e targhe servono
  richieste diverse nello stesso momento (per esempio l'OCR di una scansione in coda e il testo di una richiesta del
  Proxy).
- **Corsia preferenziale (Fast-Lane)**: le richieste interattive (Chatbot e Agenti AI, Proxy, API REST, Remote Control
  e client della rete) passano davanti ai documenti della cartella `input` su Privacy Filter, OCR e Sistema 2 e
  aspettano al massimo il lotto in corso. Collaudo: tre richieste del Proxy servite in 4,7, 5,7 e 0,3 s mentre un PDF
  di 6 pagine era in elaborazione.
- **Caricamento in parallelo**: Italian NER e OCR si caricano mentre si carica il Privacy Filter.
- **Visione in parallelo**: volti, firme, targhe e OCR di un'immagine o di una pagina lavorano insieme.
- **PDF scansionati a finestre di 8 pagine e immagini dei documenti Office a lotti**: il testo letto dall'OCR viene
  analizzato in un'unica chiamata, con lotti pieni per i modelli e propagazione dei dati fra le pagine.
- **Etichette nei PDF**: allineamento lineare al posto di quello quadratico.

### Migliorato - Sistema 2 senza domande superflue
- Se la stessa parola resta oscurata in un altro punto del documento, le sue occorrenze dubbie non vengono più chieste
  al modello locale (la propagazione le oscurerebbe comunque): sul corpus di prova 61 domande su 87 (il 70%) non
  potevano cambiare l'esito. Copertura confrontata carattere per carattere con la 0.80: 0 caratteri di differenza su
  56 testi. Un dubbio non chiesto resta **sempre** oscurato.
- I dubbi di tutti i testi di una richiesta vanno in un'unica coda, con precedenza alle richieste interattive; se il
  lavoro viene interrotto, i dubbi in coda vengono annullati.

### Migliorato - Vault, file e cache
- **Vault su SQLite in modalità WAL** (`extracted/deanonymize_vault.db`): si scrivono e si leggono solo le voci nuove,
  oltre 100 volte più veloce con un Vault grande. `extracted/deanonymize_vault.json` resta, nello stesso formato, come
  copia portabile (a ogni salvataggio fino a 5.000 voci, poi ogni 5 minuti e alla chiusura del motore); se viene
  sostituito a mano le sue voci vengono importate senza perdere quelle esistenti. Migrazione automatica al primo
  avvio; sui dischi di rete resta il solo JSON. Un errore nella copia JSON non ferma più il lavoro.
- **File fra server e motore per percorso** invece che in base64 dentro JSON (API REST, Remote Control, Proxy,
  allegati, trascrizione condivisa): meno memoria e nessuna codifica per i file grandi; i corpi troppo grandi vengono
  rifiutati prima della lettura sul motore condiviso.
- **Cache del Proxy e degli allegati**: la cronologia che IDE e agenti rimandano a ogni turno non torna al motore (come
  già in Chatbot e Agenti AI); immagini e documenti già protetti arrivano dalla cache (fino a 256 MB, svuotata insieme
  al Vault).

### Migliorato - Audio e modalità Client
- **Trascrizione a lotti**: dai 60 secondi in su Whisper trascrive i segmenti di parlato a lotti di 8
  (`BatchedInferencePipeline`), con ripiego automatico sul modo in serie; le registrazioni brevi restano identiche.
- **Modalità Client in parallelo**: fino a tre file della cartella `input` elaborati insieme sul Germano Server
  (collaudo: 9 file in 1,8 s).
- **Verifica del Germano Server**: all'aggancio e poi ogni 10 minuti il client manda al server una frase di controllo
  con dati finti scelti a caso; se il server non riconosce il nome, non viene usato e nessun dato esce.

### Risolto - Proxy
- I valori sotto chiavi come `name`, `id`, `status`, `detail`, `type`, `format` dentro `tool_use.input`,
  `function.arguments` e `functionCall.args` (Gemini) vengono ora anonimizzati: la busta del protocollo resta intatta,
  gli argomenti degli strumenti sono contenuto dell'utente. Anonimizzati anche il testo citato delle citazioni,
  `metadata`, `user` e il nome dei partecipanti; le risposte non in streaming ripristinano gli argomenti degli
  strumenti.
- Nuovo **controllo finale di non-uscita** (`leak_check`): se un dato appena rilevato resta in un campo non
  anonimizzato, la richiesta viene bloccata (`422`) e non parte nulla. Collaudo «del canarino» su 1.000 richieste
  casuali in 4 formati: 20/20 controlli superati (con la 0.80 i dati di prova uscivano in chiaro in tutti i formati).
- Un argomento con `"type"` non testuale mandava in errore il Proxy.

### Risolto - Altro
- Chatbot e Agenti AI: un errore imprevisto arriva alla pagina come evento, con l'indicazione se qualcosa era già
  stato inviato.
- Sorgenti Linux e macOS di nuovo identici a quelli Windows in tutti i file comuni; i costruttori dei pacchetti `.deb`
  e `.pkg` si fermano se un albero non è allineato (`build/coerenza_sorgenti.py`). Interfaccia del Germano Client
  allineata a quella del server (audio, archivi, Sistema 2 nella Glass Window). `requirements.txt` completi
  (onnxruntime, faster-whisper, ctranslate2, av).
- Documentazione: README, guida, LEGGIMI e CHANGELOG aggiornati alla 0.90 (Markdown di nuovo ben formattato: la
  pulizia della 0.80 aveva tolto gli spazi dopo i grassetti); `VERSION` → `0.90`.

## [0.80] - 2026-11-10
Germano AI v0.80 - **Supporto nativo audio e trascrizione offline**, **apertura e bonifica ricorsiva di archivi compressi**, **correzione e allineamento atomico degli aggiornamenti silenziosi** e perfezionamento del triage Sistema 1 / Sistema 2.

### Aggiunto - Modulo Audio & Trascrizione Vocale Offline
- Supporto per file audio .mp3, .wav, .m4a, .ogg, .flac, .opus, .aac, .wma, .amr, .aiff.
- Trascrizione locale automatica del parlato tramite modello integrato **Whisper Small INT8** (240 MB) eseguito con runtime CTranslate2 su worker dedicato: elaborazione 100% offline, nessun dato trasmesso al cloud.
- Estrazione e bonifica dei metadati e dei tag ID3/Vorbis/MP4/WAV (titolo, artista, autore, commenti, coordinate geografiche) con memorizzazione nel Vault.
- Generazione della trascrizione bonificata <nome>.trascrizione.txt nella cartella output con marcatura oraria dei segmenti [hh:mm:ss]; il file audio originale viene preservato intatto nella cartella processed.
- Supporto diretto per allegati audio in Chatbot e Agenti AI (drag & drop o icona graffetta) con trascrizione contestuale prima dell'invio.

### Aggiunto - Modulo Archivi Compressi (ZIP, TAR, GZ, 7Z, RAR)
- Apertura, ispezione e bonifica ricorsiva per archivi .zip, .tar, .tar.gz, .tgz, .gz, .bz2, .xz, .7z, .rar.
- Riconoscimento del formato tramite magic bytes binari per la massima sicurezza.
- Architettura di decompressione sicura con protezione anti Path Traversal (nessun file estratto con il percorso originale, rifiuto di percorsi con .. o assoluti) e anti Decompression Bomb (limite ratio 200x e tetto massimo 4 GB).
- Integrazione di **7-Zip 26.06** in streaming protetto per i formati .7z e .rar.
- Ricostruzione automatica dell'archivio bonificato nella cartella di destinazione con la medesima alberatura interna; gli archivi .rar vengono ricomposti ed esportati in formato aperto .rar.zip.

### Migliorato - Glass Window e Interruzione Istantanea
- Il pulsante «Interrompi» della Glass Window arresta all'istante (in meno di 0,2 secondi) sia i worker di trascrizione vocale sia le elaborazioni di grandi archivi, liberando subito la memoria e ripulendo l'area temporanea.

### Risolto - Correzione Dimensioni e Verifica Atomica dell'Updater
- Risolto il disallineamento byte in `version.json`: le dimensioni e gli hash SHA256 vengono ora calcolati direttamente dai binari su disco in modo atomico tramite crea_version_json.py, garantendo che l'updater automatico in background stile Chrome convalidi e applichi gli aggiornamenti senza rifiutarli.

## [0.70] - 2026-11-01
Germano AI v0.70 - Nuova architettura **Harness AI**, **Glass Window** trasparente in tempo reale, sanitizzazione
manuale integrata e **aggiornamenti silenziosi stile Google Chrome**. L'interfaccia è stata rivista e semplificata: si
presenta in tutto e per tutto come un harness AI moderno, con sopra la scheda per la sanitizzazione manuale dei file. La
stessa interfaccia è nella Dashboard, nel Remote Control e in Germano Client. Motore, modelli, Proxy, formati e cartelle
di lavoro non cambiano.

### Aggiunto - Chatbot e Agenti AI (nuova scheda predefinita)
- Quattro schede in alto: **Chatbot e Agenti AI** (predefinita), **Sanitizzazione Manuale & Vault**, **Impostazioni**,
  **Guida**; tema scuro (`#0b0f19`, `#0f172a`, `#1e293b`, `#334155`, accenti `#38bdf8` e `#818cf8`).
- Conversazioni nella barra laterale (nuova, ricerca, raggruppate per data, rinomina, elimina; conservate nel profilo
  della finestra, mai nel cloud, oppure solo per la sessione), istruzioni per l'assistente, esportazione in Markdown.
- Risposte in **streaming** con Markdown (titoli, elenchi, tabelle, citazioni), **evidenziazione della sintassi** e
  pulsante **Copia codice**; dati ripristinati evidenziati con l'etichetta di origine, «Mostra etichette»; indicatori di
  tempo totale, primo token, token in ingresso e in uscita, dati oscurati e ripristinati; azioni Copia, Rigenera,
  Modifica.
- Riquadro di scrittura che cresce con il testo (**Invio** invia, **Maiusc+Invio** va a capo), allegati con la
  graffetta o **trascinandoli** (fino a 12), indicatore della protezione e del profilo.
- **Selettore del modello in basso a destra**, con ricerca: solo le AI rilevate e utilizzabili sono selezionabili
  (regola del turno 21), le altre restano in grigio con il motivo e, quando c'è, l'alternativa protetta. Destinazioni:
  *Solo protezione* (copia del testo protetto), modelli locali di **Ollama, LM Studio e Jan** (un'opzione per modello
  installato), **Claude Code** eseguita senza strumenti, servizi via API (OpenAI, Anthropic, Meta Muse, Kimi, DeepSeek,
  Qwen, Mistral, Grok, Perplexity, Gemini, OpenRouter, Groq) con la chiave del computer o una inserita nel selettore.
  Rilevamento automatico ogni 12 secondi e al ritorno in primo piano.
- Il motore si avvia da solo al primo invio; finché non è pronto la richiesta viene bloccata (nessun dato esce).

### Aggiunto - Glass Window (Ispezione Trasparente)
- Pulsante **Glass Window** (anche Ctrl+Maiusc+G) che apre un pannello laterale in vetro smerigliato
  (`backdrop-filter: blur(16px)`) con lo stato della richiesta, il cronometro, il selettore delle richieste della
  sessione e le cinque fasi in tempo reale: **testo originale inserito**, **filtro di privacy Germano e corrispondenze
  del Vault** (categorie, testo evidenziato, tabella originale → etichetta → affidabilità, tempi e cache), ** testo
  effettivo inviato al modello**, **payload HTTP / CLI grezzo** (indirizzo, intestazioni con le chiavi sempre oscurate,
  corpo JSON; per Claude Code comando, variabili, standard input e payload HTTP catturato dal Proxy) e **stream in tempo
  reale della risposta** prima del ripristino (con i frame SSE grezzi a richiesta).
- **Interrompi operazione**: chiude subito la connessione con il servizio di AI (chiusura del socket) o termina la CLI
  con tutti i suoi processi; messaggio «Operazione interrotta dall'utente tramite Glass Window: nessun dato ulteriore è
  stato trasmesso o ricevuto.». Anche chiudere la pagina o la connessione ferma l'esecuzione sul server.
- **Revisione prima dell'invio** (facoltativa): Germano si ferma dopo la protezione e mostra il payload esatto; parte
  solo con **Invia ora**, oppure **Blocca invio**. **Anteprima mentre scrivi** con la Glass Window aperta, senza inviare
  nulla.

### Aggiunto - Sanitizzazione manuale, Remote Control e Germano Client
- La scheda **Sanitizzazione Manuale & Vault** raccoglie il lavoro in blocco della 0.60 (quattro riquadri `input`,
  `output`, `processed`, `failed` come un file manager, tabella dei documenti, rimetti in coda, CSV), la
  sanitizzazione manuale di un testo e l'archivio delle corrispondenze.
- **Remote Control e Germano Client** hanno la stessa interfaccia: Harness AI con selettore e Glass Window (AI del
  server), **Sanitizzazione manuale** con file trascinati e restituiti anonimizzati nel loro formato e ripristino di un
  file restituito da un'AI (solo con le corrispondenze del dispositivo), Impostazioni (AI e chiavi, opzioni di
  elaborazione bloccate con il profilo PA, collegamento degli strumenti; nel Client anche server e aggiornamenti),
  Guida. Il Client inoltra in streaming gli eventi dell'Harness e l'interruzione chiude anche la connessione verso il
  server. Avviso chiaro se il server è di una versione precedente.

### Aggiunto - Aggiornamenti silenziosi, come Google Chrome
- **Attivi di default**, senza banner né finestre: solo quando il sistema segnala la connessione a Internet, Germano
  legge `https://download.germano.ai/version.json`, **scarica in background a bassa priorità** (thread in modalità
  background), controlla dimensione e struttura dell'installer e su Windows **prepara la nuova versione** accanto a
  quella in uso (`Germano AI.nuovo`, installer `--update --silent --stage` a priorità minima) mentre Germano resta
  aperto.
- Al **successivo avvio** il lanciatore applica l'aggiornamento preparato in pochi secondi (`--apply-staged`: verifica
  del contrassegno e delle dimensioni di ogni file, poi scambio rapido delle cartelle) e Germano si apre già aggiornato;
  se qualcosa non va resta la versione in uso. Chi vuole subito trova solo un discreto **«Riavvia per aggiornare»** in
  alto (e un puntino sulla scheda Impostazioni).
- **Impostazioni › Aggiornamenti** come `chrome://settings/help`: «Germano AI è aggiornato (v0.70)» con l'ora
  dell'ultimo controllo, «Download dell'aggiornamento in background…» con la barra, «Riavvia Germano per applicare
  l'aggiornamento», «Controlla ora» e le opzioni. Su macOS e Linux il pacchetto si scarica allo stesso modo e si apre
  quando lo decide l'utente.
- **Germano Client** si aggiorna allo stesso modo (`client_updater.py`, solo libreria standard): download silenzioso e
  aggiornamento al successivo avvio, con l'indirizzo del server e la sessione invariati.

### Aggiunto - API
- `GET /api/harness/v2/targets`, `POST /api/harness/v2/run` (flusso NDJSON: `start`, `original`, `phase`, `entities`,
  `sanitized`, `payload`, `gate`, `delta`, `thinking`, `usage`, `frame`, `cli`, `ping`, `done` / `aborted` / `error`),
  `POST /api/harness/v2/runs/<id>/abort`, `POST /api/harness/v2/runs/<id>/approve`, `POST /api/harness/v2/preview`,
  `GET /api/harness/v2/models`; dalla rete valgono le regole del Remote Control.
- `POST /api/remote/v1/anonymize_file` e `POST /api/remote/v1/restore_file` per la sanitizzazione dei file dai
  dispositivi della rete (opzioni del dispositivo rispettate, blocco PA compreso).

### Sicurezza
- Claude Code dall'Harness: **nessun testo tra gli argomenti** (le CLI installate con npm sono file `.cmd` eseguiti da
  `cmd.exe`, dove un argomento libero potrebbe diventare un comando): richiesta e istruzioni passano solo dallo standard
  input. Profilo locale `--restricted --tools "" --strict-mcp-config --disable-slash-commands --no-session-persistence`,
  profilo per i client `--bare`; il traffico della CLI passa dal Proxy di Germano, che ne cattura il payload per la Glass
  Window (solo da questo computer).
- Pagine con intestazioni CSP (`connect-src 'self'`, `img-src 'self'`); il renderer Markdown parte dal testo già
  «escaped», non carica immagini esterne (un'AI potrebbe usarle per far uscire dati nell'indirizzo) e apre i
  collegamenti a parte.
- Chiavi sempre oscurate nella Glass Window; la chiave inserita da un dispositivo viaggia solo con le sue richieste e il
  server non la salva.
- L'istruzione al modello sulle etichette usa un esempio non ripristinabile (`[CATEGORIA_N]`) e compare solo quando la
  richiesta contiene etichette; il ripristino resta limitato alle corrispondenze della richiesta.
- La cache dell'anonimizzazione (impronta delle impostazioni e del testo) si svuota con il Vault. Dalla rete ogni
  dispositivo o utente può avere al massimo 3 richieste dell'Harness in corso (429 oltre il limite) e solo chi ha avviato
  una richiesta può interromperla o confermarla.

### Modificato
- Niente più selettore Semplice / Avanzata e niente più Studio AI: l'Harness lo sostituisce, i controlli dettagliati
  sono nelle sezioni delle Impostazioni (Modalità e rete, Protezione e modelli, AI chiavi e Harness, Proxy e API,
  Sistema e registro, Aggiornamenti, Informazioni).
- Il Proxy legge gli stream SSE in modo incrementale anche quando il servizio non usa il chunked encoding: i frammenti
  arrivano subito all'editor (prima si attendeva la fine).
- Guida, README, LEGGIMI e CHANGELOG aggiornati; `VERSION` → `0.70`.

## [0.60] - 2026-10-25
Germano diventa una **vera applicazione desktop**, distribuita con **installer in un solo file** per Windows, macOS e
Linux che contengono tutto il necessario e **non scaricano nulla da Internet**. Un solo programma, **`Germano`** (`Germano.exe` su Windows, `Germano.app` su macOS, voce di menu «Germano AI» su Linux): niente finestra nera del
terminale, niente browser con barra degli indirizzi o schede, e la **X rossa chiude tutto**. L'architettura interna non
cambia (stesso motore Python + Flask, demone locale, modelli IA offline, OCR, Proxy API).

### Aggiunto - Installer in un solo file
- **Windows**: `germano-0.60.exe` (suite, ~2,8 GB) e `germano-client-0.60.exe` (~22 MB). L'installer della suite
  **chiede subito i permessi di amministratore** (richiesta UAC appena si apre, con nome e icona di Germano) e consente
  **sempre** l'accesso dalla rete locale: nessuna casella da spuntare, una sola regola del firewall di Windows per il
  Python di Germano, solo reti private e di dominio (le regole aperte delle versioni 0.51/0.52 vengono tolte). Il
  programma si installa comunque per l'utente corrente in `%LOCALAPPDATA%\Programs\…` (gli aggiornamenti automatici non
  chiedono permessi), con collegamenti sul Desktop e nel menu Start, voce in Impostazioni › App e cartelle di lavoro in
  `Documenti\Germano AI`; alla fine la finestra si chiude e **Germano si apre da solo**, con i permessi normali
  dell'utente, senza pagine di istruzioni. Il **disinstallatore** (Impostazioni › App) chiede i permessi all'avvio per
  togliere la regola del firewall e rimuove programma, collegamenti, voce in Impostazioni › App e file tecnici (a scelta
  anche cartelle di lavoro e Vault). Il client non chiede permessi e ha collegamenti propri («Germano AI Client»), così
  le due edizioni possono stare sullo stesso computer. Il runtime include le DLL di Microsoft Visual C++: nessun
  ridistribuibile da installare.
- **Windows, schermata di avvio immediata**: appena si apre l'installer compare subito una finestra «Germano AI» con una
  barra animata, che resta durante la richiesta UAC e l'estrazione e si chiude da sola quando compare la finestra
  dell'installazione. Anche la **richiesta UAC arriva in pochi istanti**: i permessi si chiedono per un piccolo avviatore
  (lo stesso programma senza i dati, pochi KB) invece che per il file da circa 3 GB, che Windows prima verificava per
  intero senza mostrare nulla (27 secondi misurati su un PC di prova). La pagina di conferma non mostra più la nota
  sulla regola del firewall: la regola si crea comunque, in silenzio, con i permessi di amministratore (l'esito resta
  nel registro dell'installazione).
- **macOS**: `germano-0.60.pkg` (Apple Silicon, macOS 14 o successivo) e `germano-client-0.60.pkg` (Apple Silicon e
  Intel, macOS 11 o successivo): pacchetti dell'Installer di macOS con `Germano.app` autosufficiente; con «Installa
  solo per me» nessuna password di amministratore; alla fine Germano si apre da solo (non nelle installazioni da riga di
  comando).
- **Linux**: `germano-0.60.deb` e `germano-client-0.60.deb` per Ubuntu 26.04 LTS e le distribuzioni Debian/Ubuntu a 64
  bit: programma in `/opt`, voce di menu e comando `germano-ai` / `germano-ai-client`, nessuna dipendenza da altri
  pacchetti.
- I pacchetti per macOS e Linux contengono Python 3.11 con le stesse versioni delle librerie collaudate su Windows.

### Aggiunto - Applicazione desktop
- **`Germano.exe`**, unico eseguibile su Windows: lanciatore grafico (nessuna console) che avvia il runtime incluso
  (`runtime\pythonw.exe`) sul gestore della finestra `germano_desktop.py`.
- Un solo nome per entrambe le edizioni: nella **suite completa** apre la **Dashboard unificata** (Standalone offline,
  Server LAN, modalità Client); nel **client leggero** apre il pannello del client (`client_ui.py`: cerca server,
  stato, AI del server, «chiedi a un'AI del server», «proteggi testo/file»).
- **Finestra applicativa dedicata**: Microsoft Edge in modalità app su Windows, WebKit di sistema su macOS, Qt WebEngine
  (incluso nel pacchetto) su Linux; profilo isolato, senza schede né barra degli indirizzi.
- **Chiusura totale con la X rossa**: il gestore ferma in modo pulito **solo** i processi di Germano (server Flask +
  demone IA), senza processi orfani e senza toccare altri processi del sistema.

### Aggiunto - Remote Control: Germano da qualsiasi browser della rete, senza installare nulla
- Con la modalità Server attiva, qualsiasi PC, tablet o smartphone della rete locale apre
  `http://<IP-del-server>:8181/` (pagina `/remote`, mobile e bilingue) e trova: le **AI del server** rilevate
  automaticamente, la **chat protetta** (prompt e fino a 12 allegati anonimizzati dal server prima di uscire, risposta
  con i dati ripristinati e il testo esatto ricevuto dall'AI), **Proteggi e ripristina** per qualsiasi AI (ripristino
  sul dispositivo), le **opzioni di elaborazione** e gli indirizzi del Proxy per gli strumenti del dispositivo.
- **Servizi di AI via API** attraverso Germano: Meta Muse (Muse Wonder, Muse Spark), Kimi (Moonshot AI), DeepSeek, Qwen,
  Mistral, Grok (xAI), Perplexity (Sonar), Google Gemini, OpenAI, Anthropic, OpenRouter, Groq e i modelli locali del
  server (Ollama, LM Studio). Chiave API dell'utente (usata solo per quella richiesta, mai salvata dal server) oppure
  quella del server, se l'amministratore condivide le AI di questo computer. Le CLI del server si eseguono per i client solo se verificate e
  senza strumenti (Claude Code): gli agenti che eseguirebbero comandi o modificherebbero file sul server non vengono mai
  eseguiti, e il Remote Control indica l'alternativa protetta.
- Il **Proxy** inoltra anche ai servizi indicati nel percorso: `http://<server>:8181/p/<servizio>/v1` (es. `/p/deepseek/v1`,
  `/p/moonshot/v1`, `/p/meta/v1`), cosi' Kimi Code, Mistral Vibe, Qwen Code, OpenCode e gli SDK passano da Germano.
- **Germano Client** usa la stessa interfaccia (servita dal client, che inoltra al server): stesse capacità del browser,
  piu' la ricerca del server in rete e l'avvio protetto delle CLI del PC. Nuovi comandi: `client login`, `client logout`,
  `client options`; `client ask` anche con i servizi (`--model`, `--key`).

### Aggiunto - Gestione utenti per l'accesso dalla rete
- Di base dalla rete si accede **senza credenziali**. Nella Dashboard del server (Impostazioni › Accesso dalla rete ›
  Gestione utenti) l'amministratore crea gli utenti e attiva l'accesso con **utente e password**, per il browser
  (schermata di accesso, cookie di sessione `HttpOnly` e `SameSite=Strict`) e per Germano Client (`client login`).
- Password salvate solo come impronta **PBKDF2-SHA256** (600.000 iterazioni, sale casuale) in `config.json`; sessioni
  casuali a 256 bit conservate sul server solo come impronta SHA-256, valide 30 giorni dall'ultimo uso, chiuse cambiando
  la password o eliminando l'utente; 5 tentativi sbagliati in 10 minuti bloccano l'indirizzo per 10 minuti; tempi di risposta uguali
  per utenti esistenti e inesistenti. Senza credenziali le richieste dalla rete ricevono `401`. Dal computer del server
  (127.0.0.1) si amministra sempre senza credenziali.
- La modalità Client della Dashboard accede a un server con la gestione utenti attiva con utente e password (si conserva
  solo la sessione). Se il server rifiuta l'accesso (sessione assente o scaduta) il motore si ferma subito con il
  motivo, senza tentativi ripetuti, e nessun dato viene elaborato; con il ripiego locale attivo si usano i modelli di
  questo computer.

### Aggiunto - Opzioni di elaborazione dei client e blocco del profilo PA
- Dal Remote Control e da Germano Client si scelgono soglia di confidenza, modelli attivi, le 18 categorie di dati
  personali e il mascheramento (etichette numerate ripristinabili, etichette generiche o il nuovo oscuramento `████`):
  valgono solo per le richieste di quel client, la configurazione del server non cambia.
- **Profilo PA o `lock_settings`**: le opzioni sono disabilitate e in grigio nei client, con l'avviso «Bloccato dal
  profilo di conformità PA del Server» (o del blocco dell'amministratore); il server respinge ogni modifica con
  `403 Forbidden` (Compliance Lock) e anche il motore ignora le opzioni dei client.
- Il motore rilegge le impostazioni a ogni richiesta: un cambio di profilo (PA/PD) vale subito, anche per le opzioni
  dei client.

### Aggiunto - Rilevamento delle AI esteso e automatico
- Riconosciute anche: Meta Muse Code (Muse Wonder, Muse Spark), Kimi Code CLI, Qwen Code, DeepSeek (Deep Code, Reasonix),
  Mistral Vibe, Grok Build (xAI), Perplexity (pplx), GitHub Copilot CLI, ChatGPT, Jules, Cursor CLI, Kiro e Kiro CLI,
  Trae, Zed, OpenCode, Goose, Cline, Kilo Code, Amp, Droid, Crush, llama.cpp e Jan, oltre a quelle gia' note.
- Il rilevamento legge anche il PATH salvato nel registro (CLI installate dopo l'avvio di Germano) e funziona anche su
  macOS e Linux (eseguibili senza estensione, app in `/Applications`).
- **«Invia a» solo verso le AI rilevate** (Studio AI, Remote Control e Germano Client): si scelgono solo le CLI e le
  applicazioni installate, i modelli installati di Ollama e LM Studio in esecuzione (un'opzione per modello) e, nel
  Remote Control, i servizi via API con una chiave (del server, oppure inserita sul dispositivo con « Inserisci la
  chiave»); le altre voci restano visibili **in grigio, non selezionabili**, con il motivo («non rilevato», «non in
  esecuzione», «nessun modello installato», «serve la chiave API»). Destinazione predefinita: la prima AI rilevata,
  altrimenti la copia del testo protetto.
- **Rilevamento automatico dei modelli installati**: Germano legge l'elenco dei modelli di Ollama (`/api/tags`) e di
  LM Studio / Jan (`/v1/models`), solo su `127.0.0.1`; le pagine si aggiornano da sole ogni 12 secondi, quando tornano in
  primo piano e all'apertura dello Studio o della chat, senza ricaricare né riavviare Germano (cache del server di 5
  secondi). Se la destinazione scelta sparisce si passa alla prima disponibile, con un avviso. Il server rifiuta comunque
  un modello locale non rilevato (409); `client ask` con un modello locale senza `--model` usa il primo installato.

### Aggiunto - Windows Server e macchine virtuali
- **Windows Server 2019, 2022 e 2025** (Standard e Datacenter) e **macchine virtuali** (VMware, Hyper-V, Proxmox VE /
  KVM, VirtualBox, AWS, Azure, Google Cloud). L'installer controlla la versione vera di Windows e avvisa: «Germano AI
  richiede Windows 10, Windows 11 o Windows Server 2019 o superiori a 64 bit».
- **Senza Microsoft Edge né Chrome** (Windows Server 2019, Server Core) Germano non apre Internet Explorer, che non sa
  mostrare la Dashboard: un avviso indica gli indirizzi da aprire e con OK Germano resta attivo come server senza
  finestra (con Annulla si chiude). Lo stesso se la finestra non si apre (es. criteri aziendali), invece di chiudersi.
  Riconosciuto anche Edge installato per l'utente.
- **Modalità senza finestra** per server, VM e attività pianificate: `Germano.exe --no-browser` (o `--headless`,
  `GERMANO_HEADLESS=1`), `--mode=server` per un solo avvio, `Germano.exe --stop` per arrestarlo; gli indirizzi locali e
  di rete (Remote Control, Proxy) e gli avvisi di rete vanno nel registro e nella console, nessun dialogo. Riaperto dal
  collegamento mentre gira senza finestra, Germano apre solo una finestra sulla stessa Dashboard (nessun secondo server).
  `GERMANO_TECH_DIR` sceglie la cartella tecnica.
- **Thread adattati alle vCPU**: tutti i processori concessi al programma fino a 2, poi uno lasciato libero per server
  web e sistema (su 4 core costa il 2%), al massimo 16; OpenMP, MKL e OpenBLAS impostati prima di caricare PyTorch;
  `"cpu_threads"` in `config.json` o `GERMANO_CPU_THREADS` per sceglierli, `OMP_NUM_THREADS` dell'amministratore
  rispettata.
- **Precisione secondo il processore**: sulle CPU senza BF16 nativo (AVX2, es. Xeon E5 v3/v4) il BF16 è da 4 a 10 volte
  più lento (misurato), quindi si usa FP32 anche con meno di 12 GB di RAM se ce ne sono almeno 7 liberi; se il BF16 non
  funziona Germano passa da solo a FP32, all'avvio o durante l'elaborazione.
- Macchina virtuale, processori, thread e BF16 nativo indicati nel registro del motore e nello stato del motore.
- **Rete e firewall**: nella Dashboard del server, nella console e nel registro, avvisi con il comando per correggere una
  rete classificata come «Pubblica», una regola del firewall mancante, disattivata o per un altro programma, e i criteri
  di gruppo che ignorano le regole locali. Gli indirizzi del Remote Control mettono per primo quello della scheda verso
  la rete (anche schede virtuali) ed escludono gli indirizzi automatici 169.254.x.x.
- **Cartella dati condivisa** (SMB/NFS, dischi virtuali): blocco del sistema operativo sulla cartella dati, un secondo
  motore (anche da un altro computer) viene rifiutato con un messaggio chiaro: il Vault non ha mai due scrittori.
- Runtime autosufficiente verificato: DLL di Visual C++ 2015-2022 incluse (`vcruntime140`, `vcruntime140_1`,
  `msvcp140`, `msvcp140_1`, `msvcp140_2`, `vcomp140`, `concrt140` e le altre) e dipendenze di tutti i 408 binari del
  runtime controllate: le restanti sono componenti standard di Windows.

### Sicurezza
- Dalla rete (Proxy, Remote Control, AI condivise) il ripristino usa **solo le etichette della richiesta stessa**: un
  dispositivo non può più farsi restituire i dati di altri documenti del Vault (es. chiedendo a un'AI di «ripetere
  [PERSONA_1]»). Le richieste fatte dal computer del server continuano a usare l'intero Vault.
- Rimosso il **token condiviso** per i client della rete (`lan_token`, «Nuovo token»): sostituito dall'accesso libero o
  dalla gestione utenti. Il prefisso `/g/<token>/` del Base URL resta, con il token personale della sessione.

### Modificato - Dashboard: anteprima delle cartelle di lavoro
- Al posto della sezione «Elaborazione dei documenti» (area di trascinamento e contatori In attesa / Pronti / Non
  riusciti) c'è un'**anteprima in stile file manager**: quattro riquadri `input`, `output`, `processed` e `failed` con
  il **percorso completo** della cartella sopra ognuno e i file che contengono, aggiornati in tempo reale (i file appena
  arrivati evidenziati, quello in elaborazione in cima a `input`, il motivo dei non riusciti con «Rimetti in coda»).
- I documenti si trascinano direttamente sul riquadro **input** («Trascina i file qui nella cartella di input»); un clic
  su un riquadro o sul suo percorso apre la cartella in Esplora file (Finder su macOS, il file manager su Linux). Testi
  in italiano e in inglese.

### Modificato - Aggiornamenti
- Unica fonte: **https://download.germano.ai/** (`version.json`, in mancanza l'elenco dei file). Niente più Google Drive
  e nessuna impronta SHA-256: i file del server ufficiale sono considerati attendibili, si controlla solo che il
  download sia completo.
- Windows: l'installer della nuova versione si scarica nella cartella tecnica dell'utente e, con «Installa ora» o al
  successivo avvio, aggiorna Germano mantenendo cartelle di lavoro, Vault e impostazioni, poi lo riapre; un
  aggiornamento non riuscito non viene ripetuto a ogni avvio.
- macOS e Linux: la Dashboard indica il nuovo `.pkg` / `.deb` da scaricare e aprire con un doppio clic.

### Modificato
- `VERSION` → `0.60`; `config.json` ai valori predefiniti puliti; testi della Dashboard, della Guida e dei README
  aggiornati (installazione, cartelle di lavoro, Vault in `extracted/deanonymize_vault.json`).
- Struttura della release: `sorgenti/` (solo il codice pubblicabile su GitHub, per Windows, macOS e Linux),
  `dipendenze/` (runtime e librerie per l'uso offline, per sistema operativo), `modelli/` (i 6 modelli IA) e
  `releases/` (i soli installer).

### Corretto
- Un secondo motore avviato per errore sulla stessa cartella dati cancellava, chiudendosi, i file di stato del primo
  (`ready.flag`, `status.json`): ora un'istanza rifiutata non li tocca.

### Rimosso
- Gli eseguibili con nomi diversi (`GermanoServer.exe`, `GermanoClient.exe`, `GermanoClient.app`, `GermanoClient.desktop`):
  esiste solo `Germano`.
- `START.bat` e `START_SERVER.bat`: Germano si installa con l'installer e si avvia dal collegamento; la modalità Server
  si sceglie nelle Impostazioni dell'app.
- I file del client separato (`client.py`, `client_ui.py`, …) dalla suite completa: la suite usa la propria modalità
  Client integrata nella Dashboard.

## [0.52-alpha] - 2026-10-24
Germano lavora ora in quattro **modalità operative**, scelte alla prima apertura e modificabili in qualsiasi momento:
**Standalone** (predefinita, tutto su questo computer), **Server** (offre motore e Proxy agli altri PC dell'ufficio),
**Client** (affida il calcolo dei modelli a un Germano Server della rete) oppure **Server + Client**. Ogni elemento
della Dashboard ha un suggerimento al passaggio del mouse. Runtime e modelli invariati rispetto alla 0.51; funziona
offline su Windows 11 appena installato.

### Aggiunto - Interfaccia bilingue (italiano/inglese)
- Tutta la Dashboard e la Guida offline sono **bilingui**. All'avvio la lingua è scelta dall'indirizzo (`?lang=it|en`),
  poi dalla scelta salvata, infine dalla lingua del browser (italiano se inizia per `it`, altrimenti inglese).
  Le **bandierine  IT /  EN** in alto cambiano lingua all'istante, tooltip compresi; la scelta è ricordata e
  condivisa tra Dashboard e Guida. Le etichette usate nei documenti (`[PERSONA]`, …) e i messaggi del *Registro
  attività* restano in italiano. I messaggi del server verso l'interfaccia seguono l'intestazione `X-Germano-Lang`.

### Aggiunto - AI del Server condivise con i client
- Il Germano Server può **eseguire per i client le proprie CLI di AI** (es. Claude Code): nuovi endpoint
  `GET /api/harness/v1/tools` (elenco delle AI del server e di quali sono usabili da remoto) e
  `POST /api/harness/v1/run` (esecuzione non interattiva, sempre attraverso il Proxy: verso l'AI esce solo testo
  anonimizzato, la risposta torna con i dati reali). Un client senza quella CLI in locale la usa con `client ask`;
  `client models` mostra il catalogo. La condivisione è **disattivata per impostazione predefinita** e si attiva in
  *Impostazioni › Accesso dalla rete* (`share_ai_tools`), perché usa l'account e le credenziali del server. Gli
  strumenti grafici (Antigravity, Cursor, Claude Desktop, Windsurf) sono elencati come non utilizzabili da remoto con
  il motivo. La modalità Client e il motore remoto accettano l'indirizzo del server anche in forma breve
  (`192.168.1.10`) o come Base URL con token copiato dalla Dashboard, con messaggi di rete comprensibili.

### Aggiunto - Modalità operativa all'avvio
- **Finestra di benvenuto** alla prima apertura della Dashboard: tre caselle — **[x] Standalone** (predefinita),
  **[ ] Server**, **[ ] Client** — con la spiegazione di ciascuna; Server e Client si possono scegliere insieme.
  La finestra ricorda che *«Questa modalità è sempre modificabile in qualsiasi momento nelle Impostazioni»*.
  Chiudendola senza scegliere si conferma Standalone e non viene più riproposta.
- Nuovo pulsante **Impostazioni** e indicatore della modalità nella barra in alto (verde = Server, blu = Client,
  arancione = attenzione, es. server non raggiungibile); in Avanzata, il riquadro **Sistema › Rete e modalità
  operativa** riassume ascolto in rete, collegamento al server e token.
- La modalità **si applica subito, senza riavviare Germano**: la Dashboard ascolta sempre e solo su `127.0.0.1`; la
  parte Server aggiunge e toglie dal vivo un secondo ascolto sulla rete (`0.0.0.0`, o l'IP di `bind_host`) e il
  rilevamento UDP. In **Standalone** e in **Client** nessuna porta di Germano è aperta verso la rete. Server e
  Client avviano il motore da soli; cambiando la parte Client il motore si riavvia con il tipo giusto (locale o remoto).
- Con la parte Server attiva le Impostazioni mostrano indirizzi IP, token per i client (con **Nuovo token**, che
  invalida subito il precedente) e stato del rilevamento automatico.
- **`Germano.exe`** ora imposta `GERMANO_MODE=server`: forza la modalità Server solo per quell'avvio, senza
  modificare la scelta salvata (la Dashboard lo segnala). Resta compatibile `GERMANO_HOST=0.0.0.0`.
- Il cambio di modalità, il token e la ricerca dei server sono riservati al computer stesso (`/api/mode`,
  `/api/mode/token`, `/api/remote/servers`, mai dalla rete) e rispettano `lock_settings`: con le impostazioni
  bloccate dall'amministratore la modalità non si cambia, le preferenze dell'interfaccia sì.

### Aggiunto - Modalità Client (motore remoto)
- Nuovo `germano/remote_engine.py`: in modalità Client il demone **non carica i modelli** (pochi MB di memoria
  invece di alcuni GB) e invia al Germano Server soltanto i testi e le immagini da analizzare; riceve posizioni,
  categorie e punteggi. **Vault, etichette, file e ripristino restano su questo computer**: il server non conserva
  nulla dei client e non ne registra i nomi dei file. Il server applica le impostazioni del client (modelli e
  soglia), quindi il risultato coincide con quello del motore locale.
- Il server si trova da solo con il rilevamento UDP (preferendo un server con GPU) oppure si indica l'indirizzo
  nelle Impostazioni, con il pulsante **Cerca server in rete**. Il token del server è obbligatorio.
- **A prova di guasto**: se il server non risponde Germano non invia nulla, il Proxy e lo Studio bloccano la
  richiesta con un messaggio chiaro (HTTP 503) e i documenti restano nella cartella `input` (non tra i non riusciti)
  finché il server torna disponibile; l'elaborazione riprende da sola. Facoltativo: ripiego sul motore locale se
  nessun server risponde all'avvio (`client_fallback_local`).
- Motore condiviso del server: `GET /api/engine/v1/info`, `POST /api/engine/v1/classify` e
  `/api/engine/v1/{ocr,faces,signatures,plates}`, sempre con token. Un server che a sua volta delega il calcolo non
  condivide il proprio motore (niente catene) e nessuna installazione rileva se stessa (`instance_id`).

### Aggiunto - Suggerimenti (tooltips)
- Spiegazione al passaggio del mouse (e con il tasto Tab) su ogni elemento della Dashboard: pulsanti, card delle
  cartelle, statistiche in tempo reale (CPU, RAM, velocità), stato del motore e della modalità, selettori
  Anonimizza file / Studio AI e Semplice / Avanzata, campi degli indirizzi API, modelli, categorie di dati e soglia.
  Attivi per impostazione predefinita, si disattivano nelle Impostazioni (`enable_tooltips`).

### Aggiunto - Modalità Server LAN
- **Rilevamento automatico sulla LAN** (`germano/discovery.py`): un leggero responder UDP sulla porta **8182** risponde ai ping `GERMANO_DISCOVERY_PING` con le informazioni del server (servizio, versione, porta, nome, stato del
  motore condiviso) — mai il token, mai dati personali. Anche `GET /api/discovery` restituisce le stesse informazioni.
  La porta predefinita della Dashboard è ora **8181**.
- **Sicurezza a livelli per l'accesso di rete** (il modello non cambia per chi usa solo `127.0.0.1`):
  - dalla rete, in sola lettura e senza token: Dashboard, `/api/status`, `/api/ai/detect`, `/api/discovery`;
  - dalla rete, con **token condiviso**: il Proxy verso le AI (`/v1/messages`, `/v1/chat/completions`, …),
    `POST /api/studio/send` e il motore condiviso (`/api/engine/v1/…`). Il token si passa nell'intestazione
    `X-Germano-Auth` **oppure** nel Base URL come prefisso `/g/<token>` (così funziona con qualunque CLI, senza
    modificarla). Senza un token valido l'accesso è sempre negato;
  - **solo dal computer del server**: controllo del motore, impostazioni, modalità, file, archivio delle
    corrispondenze e de-anonimizzazione (`/api/v1/deanonymize_*`). I dati reali non sono mai esposti alla rete.
  - Protezione anti DNS-rebinding estesa: si accettano solo host loopback, IP letterali e il nome del computer.
- Il token condiviso viene generato in modo casuale alla prima attivazione della parte Server e salvato in
  `config.json`; `/api/settings` non restituisce più alcun token.
- Nuove impostazioni in `config.json`: `operating_mode`, `first_run_done`, `remote_server`, `remote_token`,
  `client_fallback_local`, `enable_tooltips`, `bind_host`, `discovery_enabled`, `discovery_port`, `lan_token`,
  `server_name`, `instance_id`, `instance_host`.
- Variabile `GERMANO_DATA_DIR`: sposta configurazione, cartelle di lavoro, Vault e registro in un'altra cartella
  (modelli e runtime restano nel programma); consente più istanze indipendenti della stessa installazione.
- La Dashboard, se aperta da un altro computer, mostra gli indirizzi del Proxy con l'IP reale del server.
- **Integrazione Kimi, DeepSeek e Qwen**: aggiunti al catalogo di rilevamento locale (`ai_detect.py`) sia sul server che sul client. Nello Studio AI sono disponibili direttamente come destinazioni di inoltro; nella scheda *Agenti AI e API* sono presenti pulsanti di pre-configurazione rapida a 1 clic per impostare come target OpenAI: OpenAI, DeepSeek (`api.deepseek.com`), Kimi (`api.moonshot.cn`), Qwen (`dashscope.aliyuncs.com`) e Ollama.

### Corretto - dal collaudo client/server del 24/10
- **Privacy: documenti Office e OpenDocument danneggiati non vengono piu' segnati «Pronti» con i dati in chiaro.** Se una parte interna con testo (es. `word/document.xml`, `styles.xml`) non e' leggibile, il file va tra i
  *Non riusciti* con il motivo, invece di essere copiato in uscita senza anonimizzazione.
- Un PDF danneggiato o troncato restava bloccato per sempre nella cartella `input` (con una copia in `failed` e
  senza motivo): ora finisce tra i *Non riusciti* con un messaggio chiaro.
- Immagini e scansioni: quando il dato occupa solo una parte della riga letta dall'OCR, il riquadro nero poteva
  lasciare scoperti il primo o l'ultimo carattere (es. le prime due lettere del codice fiscale dopo «Codice
  fiscale:», l'iniziale di un nome). La posizione ora tiene conto della diversa larghezza dei caratteri.
- Messaggi comprensibili per PDF, immagini e archivi danneggiati (prima: errori tecnici con il percorso completo).
- `Thumbs.db`, `desktop.ini` e i file nascosti non contano piu' come documenti «In attesa»: prima il lotto non
  risultava mai completato e la Dashboard restava su «Documenti in arrivo».
- `GET /api/ai/detect` chiesto dalla rete restituisce nomi e versioni delle AI ma non i percorsi di installazione
  (rivelavano il nome utente di Windows del server).
- **Rilevamento automatico in rete** (modalità Client e Germano Client): su un PC senza un server locale la ricerca si
  interrompeva subito, al primo avviso «porta irraggiungibile» che Windows restituisce per il ping a 127.0.0.1, e
  spesso non trovava i server della LAN. Ora ascolta le risposte per tutto il tempo previsto; vengono scartate anche
  le risposte con una porta non valida.
- `Germano.exe` usa i fine riga di Windows (CRLF), come `Germano.exe`.

### Aggiunto - Germano Client v0.01 (prodotto separato)
- Nuova applicazione **`germano_client`** (cartella a parte), leggerissima: **non contiene modelli** (28 MB di
  runtime). Trova il server sulla LAN da solo (broadcast UDP) con ripiego su `client_config.json` o parametro
  da riga di comando, e incanala le CLI locali (Claude Code, Codex, Aider, Gemini CLI) verso il Proxy del server
  impostando `ANTHROPIC_BASE_URL`/`OPENAI_BASE_URL` con il prefisso `/g/<token>`.
- Lanciatore **`START_CLIENT.bat`** con menu interattivo e comandi `discover`, `status`, `launch <cli>`, `send`,
  `config`. Documentazione in `README.md` e `README.en.md`.

## [0.51-alpha] - 2026-10-22
Versione di consolidamento: audit completo del codice 0.50 (bug verificati con test riproducibili), riscrittura
modulare del motore (`germano/`), Dashboard completamente rinnovata e aggiornamenti automatici. Runtime, librerie e
modelli invariati: funziona offline su Windows 11 appena installato.

### Aggiunto - Nuova Dashboard
- Interfaccia ridisegnata, chiara e sobria, con il logo ufficiale. Selettore **Semplice / Avanzata**; in Modalità
  Avanzata quattro schede: *Elaborazione*, *Agenti AI e API*, *Filtri e modelli*, *Sistema e registro*.
- **Lavoro in blocco**: aggiunta di file o di intere cartelle (trascinamento oppure *Seleziona file* /
  *Seleziona cartella*), pulsanti **Apri cartella input** e **Apri cartella output** (Esplora file), contatori
  *In attesa* / *Pronti* / *Non riusciti*, avanzamento del lotto e riepilogo finale, avviso con *Avvia elaborazione*
  quando ci sono documenti in attesa e il motore è in pausa.
- Tabella **Documenti** con schede *Pronti*, *In attesa*, *Non riusciti* e *Originali* (in Avanzata), filtro per
  nome, cartella o motivo e azioni *Apri*, *Mostra nella cartella*, *Scarica*. I documenti non riusciti mostrano il
  motivo e si rimettono in coda singolarmente o tutti insieme (**Rimetti in coda**); **Esporta elenco** salva la
  tabella in CSV per Excel (separatore `;`, protezione dalla formula injection).
- Per ogni documento elaborato vengono registrati modalità, numero di dati oscurati e tempo (`state/outputs.json`),
  visibili nella tabella.
- Scheda **Agenti AI e API**: indirizzi del Proxy da copiare (formato OpenAI `/v1` e formato Anthropic), tabella con
  dove impostarli in Claude Code, Codex CLI, Cursor, Antigravity, Windsurf, OpenCode, Continue, Aider e negli SDK
  OpenAI e Anthropic, servizi di destinazione ed esempi delle API REST con `curl.exe`.
- Scheda *Sistema e registro*: percorsi delle cartelle di lavoro con i pulsanti *Apri* e *Copia percorso*,
  impostazioni degli aggiornamenti, archivio delle corrispondenze e registro in tempo reale.
- Nuove API locali: `GET /api/folders`, `POST /api/file_action` (mostra/apre un file; si aprono solo documenti, mai
  eseguibili o script), `POST /api/retry_failed`, `GET /api/update/status`, `POST /api/update/check|download|install`.

### Aggiunto - Doppia modalità e Studio AI
- La Dashboard ha ora un commutatore principale **Anonimizza file**/ **Studio AI** (la scelta è ricordata).
- **Anonimizza file**: in cima alla vista, una griglia di **card delle cartelle** (In attesa, Pronti, Errori,
  Originali, Vault/estratti) con i contatori in tempo reale; cliccando una card si apre quella cartella in Esplora
  file. Striscia di **statistiche live**: file elaborati/totali del lotto, PII oscurate, documenti al minuto,
  uso di CPU e RAM, con barra di avanzamento.
- **Studio AI**: si scrive un prompt e si allegano file; il testo e il contenuto degli allegati vengono
  **anonimizzati dal motore locale prima** di essere inoltrati a un'AI. Se il motore non è attivo la richiesta è
  bloccata e **nessun dato lascia il computer**. La conversazione mostra sempre *cosa* viene inviato (già con le
  etichette) e l'elenco dei dati oscurati; pulsante per copiare il testo protetto.
- **Rileva AI**: pulsante che individua le AI e le CLI installate sul computer (Claude Code, Claude Desktop,
  Antigravity, Gemini CLI, Codex, Aider, Cursor, Windsurf, Ollama, LM Studio) leggendo file system e porte locali
  (nessun processo avviato, nessuna rete): chip con spunta verde per quelle pronte e selettore della destinazione.
  Il rilevamento non si limita al `PATH` (Claude Code e Antigravity si installano fuori dal `PATH`).
- **Configurazione Granulare**: pulsante nello Studio che apre un cassetto con i pannelli *Profilo di protezione*,
  *Modelli di analisi* (sensibilità compresa) e *Categorie di dati*, per regolare al volo cosa oscurare.
- Nuove API locali: `GET /api/ai/detect` (elenco delle AI installate, in cache 30 s, `?refresh=1` per riscansionare)
  e `POST /api/studio/send` (protegge prompt e allegati e restituisce il testo pronto da inviare, con i dati oscurati).

### Aggiunto - Aggiornamenti automatici
- **Solo quando Windows segnala che il PC è connesso a Internet** (Network List Manager: la verifica non invia
  pacchetti in rete), 20 secondi dopo l'avvio e poi ogni 6 ore, Germano apre `https://download.germano.ai`, unico
  riferimento per le nuove versioni, che rimanda alla cartella pubblica di Google Drive con i pacchetti, e vi cerca lo ZIP
  `GermanoAI_Release_v<versione>.zip` più recente. Su un PC scollegato non avviene alcun tentativo di connessione.
- Se è più recente della versione installata, il pacchetto viene scaricato (anche oltre la pagina di conferma di
  Google Drive per i file grandi), accettato solo via HTTPS da download.germano.ai e dai domini Google, controllato
  (download completo, impronta SHA-256 se nella cartella c'è anche `<nome dello ZIP>.sha256`, CRC di ogni file dello
  ZIP, VERSION uguale alla versione del nome), estratto e preparato nella cartella `update/`.
- Installazione al successivo avvio di `Germano.exe` oppure subito con *Installa ora e riavvia*: un installatore separato
  sostituisce i componenti del programma, conserva `input`, `output`, `processed`, `failed`, `extracted`, `state` e
  `config.json`, rimette al suo posto la versione precedente in caso di errore e riavvia Germano.
- Opzioni `check_updates` e `auto_update` (anche nella Dashboard, *Sistema e registro → Aggiornamenti*) e pulsante
  *Controlla ora*.

### Corretto - Perdita di dati e privacy
- **DOCX distrutti dall'anonimizzazione**: la v0.50 riscriveva ogni paragrafo con `paragraph.text = ...`, cancellando
  grassetti, font, collegamenti e **le immagini** del documento; l'autore restava nei metadati. Ora Word, Excel e
  PowerPoint vengono modificati direttamente nell'XML: cambia solo il testo personale, il resto resta identico.
- **Parti di documento mai analizzate**: note a piè di pagina, caselle di testo, tabelle annidate, commenti (e i loro
  autori), revisioni, controlli contenuto, forme raggruppate e SmartArt di PowerPoint, note del relatore, grafici,
  intestazioni/piè di pagina ODT (`styles.xml`), metadati (autore, ultimo modificatore, titolo), miniature di anteprima.
- **Modello Italian NER cieco oltre ~512 token**: sui testi lunghi non rilevava nulla dopo le prime righe (test: 0
  entità su 5.500 caratteri, 7 dopo la correzione). Ora il testo è diviso in blocchi sovrapposti.
- **PDF scansionati con timbro digitale** (tipici della PA: protocollo stampato su una scansione): niente OCR, quindi
  il contenuto restava leggibile. Ora l'OCR si attiva quando le immagini della pagina hanno poco testo digitale.
- **Scansioni "ricercabili"**: veniva rimosso solo il livello di testo invisibile, l'immagine restava visibile. Ora i
  pixel sottostanti vengono oscurati.
- **Pagine PDF ruotate**: volti/firme/OCR venivano oscurati nel punto sbagliato (coordinate non de-ruotate).
- **PDF**: campi modulo, commenti e relativo autore, segnalibri, metadati/XMP, link `mailto:`, allegati incorporati
  (anche in sottocartelle, prima causavano un errore) e firme digitali PAdES (con nome e codice fiscale del
  firmatario) ora vengono anonimizzati o rimossi. Un'occorrenza mancata non viene più confusa con un'altra
  (censura a livello di carattere invece di `search_for`).
- **Allegati in chiaro**: le email saltavano gli allegati; gli ZIP copiavano invariati i file non supportati o in
  errore; il Proxy inviava in chiaro immagini e PDF nei formati Anthropic e OpenAI Responses. Ora tutto viene
  anonimizzato, oppure escluso/bloccato (principio fail-safe).
- **Vault che poteva azzerarsi**: scritture concorrenti senza lock e lettura fallita trattata come vault vuoto, poi
  salvato sopra quello buono. Ora: lock, scritture atomiche, copia di sicurezza se il file è illeggibile.
- **Ripristino con dati sbagliati**: le etichette non numerate (`[PERSONA]`) venivano sostituite con l'ultimo nome
  visto. Ora si ripristinano solo le etichette numerate; con lo switch spento il vault non salva più i dati reali.
- **Testi ANSI**: TXT/CSV in codifica Windows-1252 perdevano le lettere accentate (`errors="ignore"`).
- **Commenti HTML** trasformati in testo visibile dopo l'anonimizzazione.
- Le immagini venivano riesportate a 72 dpi (perdita di risoluzione), solo la prima pagina dei TIFF multipagina,
  senza correggere la rotazione EXIF delle foto e mantenendo i metadati GPS.
- Gli originali in `processed/` potevano essere sovrascritti da un file omonimo.

### Corretto - Proxy API (Claude Code, Codex, Cursor, Antigravity)
- **Streaming rotto per Anthropic e OpenAI Responses**: la riga `event:` veniva separata dalla riga `data:`, quindi
  tutti gli eventi arrivavano vuoti e gli SDK andavano in errore al primo evento. Nuovo parser SSE conforme.
- Il testo trattenuto per ricomporre un'etichetta spezzata veniva perso a fine blocco; un unico buffer era
  condiviso tra testo e argomenti dei tool (JSON corrotti). Ora buffer per blocco, svuotati a fine blocco.
- Valori ripristinati negli argomenti JSON dei tool senza escape (virgolette/a capo rompevano il JSON).
- I blocchi `thinking` firmati di Claude venivano modificati (firma non più valida).
- Errori del servizio IA (es. 401) restituiti come stream 200 malformato; header `anthropic-beta` e parametri
  `?beta=true` non inoltrati; `/v1/messages/count_tokens` mancante.
- Prestazioni: una chiamata HTTP al motore per ogni messaggio e nessuna cache; ora un'unica chiamata a batch con
  cache dei blocchi già analizzati.

### Corretto - Stabilità
- Il motore restava attivo (circa 6 GB di RAM) dopo la chiusura della finestra di Germano: ora si chiude da solo.
- Importando `daemon.py`, il server cancellava alla chiusura il PID del motore ancora attivo (possibile doppio motore).
- `.doc`/`.ppt`/`.rtf` tramite Word fallivano sempre nel thread di lavoro (CoInitialize mancante) e rischiavano di
  chiudere il Word già aperto dall'utente; il `.ppt` veniva salvato in formato PPTX con estensione `.ppt`.
- Nomi dei fogli Excel con un dato personale: l'XLSX finiva in `failed` (carattere `[` non ammesso).
- `.xls`: le celle anonimizzate perdevano lo stile.
- File elaborati mentre erano ancora in copia; file temporanei di Office (`~$`) e `Thumbs.db` finivano in `failed`;
  file bloccati rielaborati all'infinito; output parziali in caso di arresto.
- Timeout fisso di 5 minuti: i documenti lunghi fallivano sempre (ora 60 minuti configurabili, annullamento
  cooperativo invece di thread lasciati in esecuzione).
- Accesso concorrente ai modelli da più thread (errori casuali "Already borrowed"): ora serializzato.
- Log letto per intero a ogni secondo e mai ruotato; scansione completa delle cartelle a ogni richiesta di stato.
- `Germano.exe`: controllo `%errorlevel%` dentro un blocco (sempre valutato prima), cartelle di rete non supportate.

### Sicurezza
- Protezione anti DNS-rebinding (solo host locali) e anti CSRF (nessuna azione da siti web esterni) sull'API locale,
  che espone il vault con i dati reali; `/api/start` e `/api/stop` solo in POST.
- API interna del motore su porta dinamica, protetta da token (prima porta 8001 fissa, senza autenticazione).
- Escape HTML nella Dashboard (nomi file e valori del vault).
- Nessun dato dei documenti viene inviato in rete. L'unica connessione automatica è il controllo degli
  aggiornamenti (vedi sopra), solo con Internet segnalato da Windows e disattivabile (`"check_updates": false`).
- Conversioni Office in un processo separato, con macro disattivate e timeout.

### Aggiunto
- **RTF nativo** senza Microsoft Word (su Windows 11 24H2 non c'è più nemmeno WordPad).
- **File firmati `.p7m` (CAdES)**: estrazione e anonimizzazione del documento interno (es. `fattura.xml.p7m`).
- `.doc`/`.ppt`/`.xls` che sono in realtà RTF, DOCX, HTML o XML rinominati vengono riconosciuti senza Office;
  conversione tramite LibreOffice se Microsoft Office non è presente.
- Nuovi formati: `.json`, `.jsonl`, `.tsv`, `.md`, `.log`, codice sorgente, `.gif`, modelli Office (`.dotx`, `.potx`...).
- RegEx validate: IBAN anche con spazi e di tutta Europa (checksum), codice fiscale con omocodia e variante tollerante
  agli errori OCR, P.IVA, carte di pagamento (Luhn), telefoni nei formati reali (`333 123 4567`, `+39`, `02/...`),
  date, targhe, CIE, catasto, ragioni sociali in maiuscolo (`ROSSI SRL`), chiavi API e password.
- **Propagazione**: un nome rilevato in un punto viene oscurato in tutte le altre occorrenze del documento.
- Campi FatturaPA (Nome, Cognome, CodiceFiscale, Indirizzo...) riconosciuti per struttura.
- Precisione automatica del modello principale: FP32 con almeno 12 GB di RAM, BF16 (metà memoria) sotto.
- Dashboard: avanzamento in tempo reale (file e pagina), motivo dei documenti non riusciti, banner di errore del
  motore e di server non raggiungibile, trascinamento di intere cartelle, profilo PA/PD visibile, nuove opzioni
  (precisione, timeout, nomi file anonimizzati, servizio Anthropic separato).
- Blocco amministrativo delle impostazioni (`"lock_settings": true` in `config.json`) per il profilo PA.
- Opzione per anonimizzare anche i nomi di file e cartelle (`anonymize_filenames`).
- Avvio di `Germano.exe` con Germano già aperto: apre la Dashboard esistente invece di dare errore di porta occupata.
- Avvisi di `Germano.exe` per Smart App Control, percorsi troppo lunghi e pacchetto incompleto.
- Proxy: certificati di Windows (reti aziendali con ispezione TLS), log di sessione giornalieri in JSONL.

### Modificato
- `check_updates` è ora attivo di default (prima era spento), con le garanzie descritte sopra; nuovo `auto_update`.
- Etichette della Dashboard: *Avvia motore* / *Arresta motore* al posto di *ATTIVA GERMANO* / *FERMA GERMANO*;
  l'interruttore *Ripristino automatico dei dati originali* si trova sotto il riquadro per aggiungere i documenti.

### Documentazione
- Guida offline bilingue aggiornata e con il tema chiaro della Dashboard: sezione "Novità della v0.51", uso in blocco
  passo per passo, le quattro schede della Modalità Avanzata, aggiornamenti automatici, istruzioni per passare dalla
  0.50 alla 0.51 conservando Vault e impostazioni, endpoint `/api/v1/deanonymize_file`, sicurezza delle API locali,
  campi per i servizi OpenAI e Anthropic nel setup di Claude Code, Codex, Cursor e Antigravity.
- README e changelog anche in inglese (`README.en.md`, `CHANGELOG.en.md`).

## [0.50-alpha] - 2026-10-20
### Architettura Standalone & Compatibilità Windows 11 Vanilla (100% Offline)
- **Zero-Admin Native C++ Runtime Bundling**: Estratte e integrate direttamente in `runtime/` e `runtime/Lib/site-packages/torch/lib/` tutte le 12 librerie dinamiche ufficiali a 64-bit del Microsoft Visual C++ Redistributable (`concrt140.dll`, `msvcp140.dll`, `msvcp140_1.dll`, `msvcp140_2.dll`, `msvcp140_atomic_wait.dll`, `msvcp140_codecvt_ids.dll`, `vcamp140.dll`, `vccorlib140.dll`, `vcomp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`, `vcruntime140_threads.dll`) insieme alle librerie di sistema `pywin32` (`pythoncom311.dll`, `pywintypes311.dll`). Questo risolve definitivamente gli errori `ImportError: DLL load failed` / `WinError 126` su installazioni **Windows 11 Vanilla** appena formattate, anche quando l'utente avvia `Germano.exe` senza privilegi di Amministratore (UAC).
- **Configurazione `python311._pth` Isolata**: Aggiornato il file di path del runtime embedded per includere `..`, `Lib` e `Lib\site-packages` con `import site` attivo, garantendo la risoluzione deterministica dei moduli indipendentemente dalla working directory o da installazioni Python di sistema preesistenti.
- **Launcher `Germano.exe` Riprogettato**: Riscritto lo script di avvio con codifica UTF-8 (`chcp 65001`), variabili d'ambiente rigorose per l'isolamento offline (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `HF_HUB_DISABLE_TELEMETRY=1`, `EASYOCR_MODULE_PATH`), pre-flight check dell'interprete embedded e verifica opzionale non bloccante delle librerie VC++.

### Aggiornamento Completo Software, Dipendenze e Modelli IA
- **Aggiornamento Integrale dello Stack Python (39 Pacchetti)**:
  - **AI & Deep Learning**: `torch` aggiornato a `2.14.1+cpu`, `torchvision` a `0.29.1`, `transformers` a `5.20.2`, `tokenizers` a `0.23.3`, `huggingface_hub` a `2.2.0`, `safetensors` a `0.7.0`, `numpy` a `2.4.4`, `scipy` a `1.17.1`, `scikit-image` a `0.26.0`.
  - **Documenti, PDF & Immagini**: `PyMuPDF` (`pymupdf`) aggiornato a `2.0.0`, `opencv-python-headless` a `5.0.0.93`, `pillow` a `13.0.0`, `lxml` a `6.1.3`, `beautifulsoup4` a `4.15.0`, `pypdfium2` a `5.7.0`, `python-bidi` a `0.6.7`, `pyclipper` a `1.4.0`, `shapely` a `2.1.2`.
  - **Web Server, Rete & Sistema**: `Werkzeug` a `3.1.9`, `requests` a `2.33.1`, `urllib3` a `2.8.0`, `certifi` a `2026.10.19`, `charset-normalizer` a `3.4.7`, `idna` a `3.11`, `pywin32` a `312`, `pip` a `26.2.1`, `setuptools` a `84.2.0`, `wheel` a `0.48.0`.
- **Rimozione Conflitti e Duplicati**: Rimosso il pacchetto obsoleto `torch-directml 0.2.5.dev240914` (che forzava il downgrade di PyTorch alla versione 2.4.1 impedendo il caricamento di `transformers >= 5.14`) e rimosso il duplicato `opencv-python` in favore di `opencv-python-headless 5.0.0.93`.
- **Suite Completa di 6 Modelli IA Pre-Impacchettati 100% Offline (`models/`)**:
  1. `models/privacy-filter` (**Velvet Privacy Filter 1.5B FP16**, `3000 MB`): Modello Transformer contestuale multilingue per il rilevamento semantico di PII.
  2. `models/italian-ner-xxl` (**DeepMount00 Italian NER XXL v2 FP16**, `210.2 MB`): Modello NER specializzato sul dominio legale, sanitario, catastale, bancario e amministrativo italiano (58 classi granulari tra cui `CODICE_FISCALE`, `PARTITA_IVA`, `IBAN`, `MALATTIA`, `FARMACO`, `CARTELLA_CLINICA`, `TRIBUNALE`, `SENTENZA`, `FOGLIO_CATASTALE`, `PARTICELLA_CATASTALE`, `RAGIONE_SOCIALE`). Opera in ensemble con `privacy-filter`.
  3. `models/easyocr` (**EasyOCR CRAFT + Latin G2**, `89.2 MB`): Rilevamento e lettura OCR su PDF scansionati e immagini.
  4. `models/face-detection` (**OpenCV 5.0 YuNet ONNX**, `0.23 MB`): Riconoscimento biometrico e oscuramento dei volti (`[VOLTO]`) tramite `cv2.FaceDetectorYN`.
  5. `models/signature-detection` (**YOLOS-Tiny Signature Detector FP16**, `12.4 MB`): Rilevamento visivo e oscuramento delle firme autografe e sigle manoscritte (`[FIRMA]`) su contratti e PDF scansionati.
  6. `models/plate-detection` (**YOLOS-Small License Plate Detector FP16**, `58.5 MB`): Rilevamento visivo e oscuramento delle targhe automobilistiche (`[TARGA]`) nelle fotografie e perizie.

### Nuove Funzionalità e Bugfix Backend (`daemon.py` & `server.py`)
- **Hot-Reload Dinamico della Configurazione (`reload_settings`)**: Il demone in background ora controlla il timestamp di modifica di `config.json` ad ogni ciclo e ad ogni richiesta API. Cambiare profilo (`PA` / `PD`), soglia IA o filtri selettivi nella Dashboard applica le modifiche **in tempo reale** senza dover riavviare il demone e ricaricare i modelli in RAM.
- **Correzione Elaborazione Immagini Raster in `process_pdf`**: Risolto l'errore `RuntimeError: is no PDF` durante l'applicazione delle annotazioni di censura (`add_redact_annot` / `apply_redactions`) su file immagine (`.png`, `.jpg`, `.jpeg`, `.bmp`, `.tiff`, `.webp`) convertendo il buffer in PDF in-memory durante la fase di redazione e riesportando l'immagine nel suo formato nativo originale a fine elaborazione.
- **Miglioramento Precisione NLP & Unione Token BPE**:
  - Rimossi gli spazi iniziali/finali inclusi dal tokenizzatore BPE di GPT-2 (`privacy-filter`), evitando che la sostituzione mangi gli spazi tra le parole (es. `"Il signor[PERSONA]"` -> `"Il signor [PERSONA]"`).
  - Unione automatica di token consecutivi appartenenti alla stessa categoria separati da spazio (es. Nome + Cognome uniti in un singolo `[PERSONA_1]` anziché `[PERSONA_1] [PERSONA_2]`).
  - Filtro anti-falsi positivi sui sub-token corti (<= 3 caratteri) interni alle parole comuni italiane (es. la sottostringa `ita` dentro il verbo `abita`).
  - Applicazione effettiva di `filter_and_format_spans` anche sui PDF digitali e sulle scansioni OCR, sostituendo i vecchi `[REDACTED]` generici con le etichette contestuali specifiche (`[PERSONA]`, `[EMAIL]`, `[COD.FISCALE/P.IVA]`, ecc.) e rispettando i 9 filtri selettivi.
- **Correzione Bug `PID_FILE` in `server.py`**: Risolto un `NameError` negli endpoint `/api/check_orphans` e `/api/kill_orphans` in cui `PID_FILE` non era definito nello scope globale di `server.py`.
- **Nuove API Dashboard in `server.py`**:
  - `POST /api/settings`: Salvataggio istantaneo della configurazione su `config.json` senza riavvio del demone.
  - `POST /api/upload_files`: Caricamento diretto di più file dalla Web UI alla cartella `input/`.
  - `GET /api/files`: Elenco dettagliato (nome, dimensione, data, conteggio entità censurate dal report di audit) dei file nelle cartelle `input`, `output`, `processed` e `failed`.
  - `GET /api/download/<folder>/<filename>`: Download immediato dei documenti elaborati direttamente dal browser.
  - `POST /api/open_folder`: Apertura nativa delle cartelle di lavoro in Esplora File di Windows.
  - `POST /api/clear_logs`: Pulizia immediata del log del terminale.

### Nuova Interfaccia Grafica Web (100% Offline, Slider Semplice/Avanzata & Zero CDN)
- **Slider Superiore ` Modalità Semplice` / ` Modalità Avanzata`**:
  - **Modalità Semplice ("A prova di errore", Zero Gergo Tecnico)**: Interfaccia guidata pensata per chiunque, priva di termini tecnici (niente parole come *"Demone"*, *"PID"*, *"OCR"*, *"Regex"*, *"Threshold"* o *"Proxy"*). Pulsante principale immediato (`▶ ATTIVA GERMANO` / `■ FERMA GERMANO`) con **Auto-Start intelligente** (se l'utente trascina un file o clicca su *"Proteggi Testo"* mentre il programma è in pausa, Germano si attiva da solo automaticamente).
  - **Modalità Avanzata con Controllo Totale dei 6 Modelli IA (+ RegEx) e delle 18 Singole Funzionalità/Categorie**:
    - **Blocco 1 — 7 Interruttori per i Singoli Modelli e Motori Locali**:
      1.  **Velvet Privacy Filter 1.5B FP16** (`enable_model_velvet`)
      2.  **DeepMount00 Italian NER XXL v2 (58 Classi)** (`enable_model_italian_ner`)
      3.  **EasyOCR (CRAFT + Latin G2)** (`enable_ocr`)
      4.  **YuNet Biometria Volti (OpenCV 5 DNN)** (`enable_faces`)
      5.  **YOLOS-Tiny Signature Detector (Firme Autografe)** (`enable_signatures`)
      6.  **YOLOS-Small License Plate Detector (Targhe in Foto)** (`enable_plate_vision`)
      7.  **Motore RegEx Italiano Deterministico** (`enable_regex`)
    - **Blocco 2 — 18 Grandi Schede Checkbox per le Singole Funzionalità e Categorie di Dati**:
      1.  **Nomi Propri e Cognomi** (`censor_person` → `[PERSONA_N]`)
      2.  **Professioni, Avvocati, Notai e Titoli** (`censor_profession` → `[PROFESSIONE/TITOLO_N]`)
      3.  **Indirizzi Fisici, Vie, CAP e Luoghi** (`censor_address` → `[INDIRIZZO_N]`)
      4.  **Dati Catastali e Immobiliari (Foglio, Particella, Subalterno)** (`censor_cadastre` → `[CATASTO_N]`)
      5.  **Codici Fiscali e Partite IVA** (`censor_cf_iva` → `[COD.FISCALE/P.IVA_N]`)
      6.  **Email e Caselle PEC** (`censor_email` → `[EMAIL_N]`)
      7.  **Telefoni, Cellulari e IMEI** (`censor_phone` → `[TELEFONO_N]`)
      8.  **IBAN, Carte, Conti e Banche** (`censor_account` → `[CONTO/CARTA_N]`)
      9.  **Importi Monetari, Valute e Tassi Mutuo** (`censor_financial` → `[IMPORTO/FINANZA_N]`)
      10.  **Date di Nascita, Età, Scadenze e Orari** (`censor_date` → `[DATA_N]`)
      11.  **Aziende, Ragioni Sociali, Società ed Enti** (`censor_org` → `[AZIENDA/ENTE_N]`)
      12.  **Targhe Testuali, CIE, Passaporti e Patenti** (`censor_plates_docs` → `[TARGA/DOCUMENTO_N]`)
      13.  **Malattie, Diagnosi e Cartelle Cliniche (Art. 9 GDPR)** (`censor_medical` → `[DATO_SANITARIO_N]`)
      14.  **Farmaci, Terapie, Dosaggi e Posologia** (`censor_medicine` → `[FARMACO/TERAPIA_N]`)
      15.  **Tribunali, Sentenze e Procedimenti (Art. 10 GDPR)** (`censor_legal` → `[DATO_GIUDIZIARIO_N]`)
      16.  **Stato Civile e Regime Patrimoniale** (`censor_civil_status` → `[STATO_CIVILE_N]`)
      17.  **Password, PIN e Chiavi Segrete** (`censor_secret` → `[SEGRETO_N]`)
      18.  **Indirizzi IP, MAC e Link Web (URL)** (`censor_url` → `[URL_N]`)
    - Pulsanti rapidi di preset: *" Tutto Attivo (Profilo PA / GDPR)"*, *" Solo Dati Essenziali"*, *" Deseleziona Tutto"*.
- **Sistema Automatico di De-Anonimizzazione ("Rimetti a posto automaticamente i dati veri nel ritorno dall'AI")**:
  - **Switch Globale in Testata**: Permette di attivare/disattivare il ripristino automatico dei dati originali senza alcun passaggio manuale e senza mai accedere a cartelle esterne al programma.
  - **Vault Persistente delle Corrispondenze (`extracted/deanonymize_vault.json`)**: Ogni entità nascosta viene sostituita con un tag univoco numerato (`[PERSONA_1]`, `[PERSONA_2]`, `[EMAIL_1]`, `[INDIRIZZO_1]`) e salvata localmente nel Vault.
  - **Proxy API Bidirezionale Automatico per Harness AI (`/v1/chat/completions`, `/v1/responses`, `/v1/messages`)**: Integrazione nativa trasparente con **Google Antigravity**, **OpenAI Codex CLI**, **Cursor**, **Windsurf**, **Claude Code** e **OpenCode**. Il Proxy anonimizza i messaggi e i file in uscita verso il Cloud e **rimette automaticamente al loro posto tutti i dati veri** nelle risposte e negli argomenti `tool_calls` (`write_file`, `edit_file`, `apply_patch`) di ritorno dall'AI, incluso il supporto **Streaming SSE con buffer di ricomposizione (`StreamTagBuffer`)** per i tag spezzati tra più token.
  - **Riconoscimento Automatico nella Cartella Interna `input/` e Dropzone**: Caricando un file o incollando un testo contenente etichette del Vault nella Dropzone o nella cartella `input/`, Germano lo riconosce automaticamente e ripristina i dati originali.
- **Eliminazione Totale Dipendenze CDN Esterne**: Rimossi tutti i riferimenti a `cdnjs.cloudflare.com` (FontAwesome) e `fonts.googleapis.com` (Google Fonts) da `templates/index.html` e `static/style.css`. Tutte le icone sono ora **SVG/ vettoriali native** e la tipografia utilizza lo stack nativo di Windows 11 (`Segoe UI Variable Display`, `Cascadia Mono`, `Consolas`).
- **Pulsante e Manuale Offline Completo Bilingue (`/guide` & `GUIDA_OFFLINE.html`)**: Aggiunto nella testata della dashboard il pulsante *"Guida & Docs"* che apre la guida offline bilingue (italiano e inglese commutabile all'istante). La guida illustra dapprima i concetti base a prova di errore della Modalità Semplice e il funzionamento delle 5 cartelle interne (`input`, `output`, `processed`, `failed`, `extracted`), prosegue con i controlli dettagliati della Modalità Avanzata (i 7 modelli IA locali e le 18 categorie granulari), e contiene le specifiche complete delle API REST e le istruzioni passo-passo per il Proxy con Google Antigravity, OpenAI Codex CLI, Cursor, Windsurf e Claude Code.

### Pre-Distribution Bug Audit & Certificazione Windows 11 Home 100% Offline (Air-Gapped)
- **Escape del Titolo Finestra in `Germano.exe`**: Sostituito `&` con `^&` in `TITLE Germano AI v0.50-alpha - Local Privacy Engine ^& API Proxy` per prevenire l'errore di sintassi della shell `cmd.exe` (`'API' non è riconosciuto come comando interno o esterno`) al doppio clic dell'utente.
- **Risoluzione Race Condition di Avvio & File Lock (`server.py` e `daemon.py`)**:
  - Scrittura immediata del PID (`proc.pid`) in `daemon.pid` al momento dello spawn del processo in `server.py` e alla prima riga di `main()` in `daemon.py` prima del caricamento di PyTorch (5–10s), evitando duplicazioni di processi in background dovute a doppi clic o upload immediati.
  - Chiusura esplicita del descrittore `log_f` nel processo padre in `server.py`, prevenendo lock su `daemon.log` e consentendo la pulizia dei log senza conflitti di condivisione file su Windows.
- **Filtro Post-Merge Etichette di Campo (`daemon.py`)**: Aggiunta la bonifica post-unione dei token su parole chiave di campo (`IBAN`, `CF`, `P.IVA`, `TEL`, `PEC`, `EMAIL`, `BIC`), evitando che frammentazioni sub-word del modello BERT italiano scambino tali etichette per nomi propri di persona (`[PERSONA]`).
- **Verifica Completa in Ambiente Air-Gapped Windows 11 Vanilla**:
  - Simulazione rigorosa con blocco a livello socket di qualsiasi traffico IP esterno a `127.0.0.1`.
  - Isolamento totale di `USERPROFILE`, `APPDATA`, `LOCALAPPDATA`, `HF_HOME`, `TORCH_HOME` in directory temporanea vuota per certificare l'assenza di dipendenze da cache utente preesistenti o connessioni internet.
  - Test superato al 100% su caricamento dei 6 modelli, anonimizzazione e de-anonimizzazione automatica (file `DOCX`, testo e streaming SSE del Proxy API per Antigravity/Codex/Cursor/Claude Code), e rispetto del limite Windows `MAX_PATH` (percorso massimo di 148 caratteri).

## [0.48-alpha] - 2026-08-01
### Modelli IA & Esecuzione Offline
- **Aggiornamento Modello NLP (`models/privacy-filter`)**: Convertito il modello `velvet-privacy-filter` (1.5B parametri) da FP32 (`5.99 GB`) a `float16` nativo (`model.safetensors` da `3.00 GB`), dimezzando lo spazio su disco e l'occupazione di memoria senza perdita di accuratezza.
- **Integrazione Pesi OCR Offline (`models/easyocr`)**: Pre-impacchettati i modelli `craft_mlt_25k.pth` (rilevamento testo) e `latin_g2.pth` (riconoscimento caratteri) per l'esecuzione offline di EasyOCR.
- **Prerequisiti Windows**: Aggiunto l'installer ufficiale `vc_redist.x64.exe` nella cartella `prerequisites/` e forzate le variabili d'ambiente `HF_HUB_OFFLINE=1` e `TRANSFORMERS_OFFLINE=1`.

## [0.47-alpha] - 2026-05-26
### Refactoring & Bugfix
- **daemon.py**: Risolta la massiccia duplicazione del codice di oscuramento su tutti i formati file (TXT, DOCX, XLSX, PPTX, ecc.) delegando l'elaborazione ad una singola funzione unificata (`anonymize_string`).
- **daemon.py**: Corretto un grave bug nei PDF (falsi positivi) per cui venivano oscurate *tutte* le occorrenze testuali di una parola anche se l'IA ne aveva segnalata solo una specifica. Ora viene indicizzata e processata l'occorrenza corretta con tolleranza ai whitespace.
- **server.py**: Migliorate le prestazioni generali e la stabilità; eliminate chiamate shell lente e rischiose a `tasklist` e `taskkill` sostituendole con API native `psutil`.
- **server.py**: Risolto il rischio di file lock nell'API `api_anonymize` e migliorato il loop di polling (da 1 a 0.5 secondi, e controllo di chiusura atomico sul file di origine).
- Sincronizzata la versione dell'app (`APP_VERSION`) in `server.py` che era rimasta indietro alla 0.18.

## [0.46-alpha] - 2026-05-26
### Architettura Web
- Incorporato l'intero codice e dizionario di traduzione Javascript (`script.js`) all'interno dei tag `<script>` nei file HTML (`index.html` e `guide.html`), eliminando il file esterno per avere i file HTML completamente autonomi e auto-contenuti.

## [0.45-alpha] - 2026-05-26
### Bugfix & Web
- Terzo hotfix su `script.js`: corretta una doppia virgola (`,,`) sfuggita durante il fix precedente che impediva la validazione sintattica stretta di Node.js e manteneva rotto il rendering del sito per alcuni browser.

## [0.44-alpha] - 2026-05-26
### Bugfix & Web
- Secondo hotfix su `script.js`: ripristinata la virgola mancante a fine blocco JSON della traduzione "Casi d'uso" che mandava in errore di sintassi l'interprete Javascript bloccando il sito.

## [0.43-alpha] - 2026-05-26
### Documentazione e Testi
- Riscritti integralmente i testi per i Casi d'Uso 1 (Standalone) e 2 (Proxy API) nel sito web, inserendo esempi espliciti come "[PERSONA 1]" e "Mario Rossi", e aggiornate di conseguenza le traduzioni e i file README.

## [0.42-alpha] - 2026-05-26
### Bugfix & Web
- Hotfix critico su `script.js`: corretta la formattazione JSON (apici doppi all'interno di stringhe) che impediva il corretto caricamento del file Javascript e bloccava il rendering della lingua sulla pagina web.

## [0.41-alpha] - 2026-05-26
### Documentazione e UI
- Invertiti i due Casi d'Uso: il funzionamento "Standalone" massivo è ora il Caso d'Uso 1, mentre il funzionamento "Proxy API" è il Caso d'Uso 2.
- Uniformato lo stile dei due titoli e rimossa l'icona della lampadina per un aspetto più pulito.

## [0.40-alpha] - 2026-05-26
### Interfaccia Utente & Testi
- Sostituito "Esempio d'uso" con "Caso d'uso" nel sito web.
- Evidenziato testualmente il "Caso d'Uso 2" colorandolo di blu per dargli risalto visivo e rimosso il "Tu" iniziale per un tono più professionale.

## [0.39-alpha] - 2026-05-26
### Documentazione
- Aggiunta la dicitura "Caso d'Uso 2" nella descrizione, esplicitando il funzionamento offline per la scansione massiva di directory e cartelle.

## [0.38-alpha] - 2026-05-26
### Documentazione
- Corretta la descrizione del caso d'uso nei file README (it/en) e sulla landing page (it/en), per chiarire esplicitamente che l'applicativo funziona in modalità standalone.

## [0.37-alpha] - 2026-05-26
### Sicurezza
- **Fail-Safe Privacy (Hard Block) su Proxy API**: Implementato un blocco rigoroso nel `server.py`. Ora, se il demone IA fallisce l'anonimizzazione del testo o va in timeout durante l'offuscamento di un'immagine Base64, il Proxy distrugge la richiesta e solleva un errore 500, bloccando categoricamente l'invio dei dati originali all'LLM. Precedentemente l'API restituiva i dati in chiaro in caso di crash per non bloccare l'IDE.
- Aggiornata la documentazione e la guida web sul sito ufficiale per informare gli utenti di questa misura di sicurezza.

## [0.36-alpha] - 2026-05-26
### Documentazione
- **Migliorata Spiegazione Setup IDE**: Aggiunte istruzioni estremamente dettagliate (sia nei README che sul sito web) per guidare l'utente alla configurazione *manuale* dell'impostazione "Base URL" (o "Custom API URL") nei principali IDE come Cursor, Windsurf e Antigravity. È stato inoltre chiarito esplicitamente il motivo di sicurezza per cui non è possibile fornire uno script automatico per questa operazione.

## [0.35-alpha] - 2026-05-26
### Rimosso
- **Script di Installazione MCP Obsoleti**: Rimossi definitivamente i file `INSTALL_AI_PLUGINS.bat`, `UNINSTALL_AI_PLUGINS.bat` e la cartella `ai_plugins`. Con il passaggio all'architettura Proxy API locale, l'integrazione con gli IDE (Cursor, Windsurf, ecc.) avviene nativamente modificando l'URL di base dell'API nell'editor, rendendo questi script di configurazione MCP inutili.

## [0.34-alpha] - 2026-05-26
### Documentazione
- **Aggiornamento Casi d'Uso e Landing Page**: Rimossi definitivamente i riferimenti al vecchio protocollo MCP. La documentazione (README, Sito Web, Guide) è stata interamente riscritta per riflettere l'integrazione nativa tramite API Proxy Locale. Aggiunta menzione esplicita all'anonimizzazione dei prompt testuali.

## [0.33-alpha] - 2026-05-26
### Modificato
- **Comportamento Proxy**: Rimossa la logica di de-anonimizzazione al volo dalle risposte dell'LLM. Ora l'IA risponde esplicitamente usando i tag (es. `[PERSONA_1]`).
- **Log Sessione Proxy**: La mappa di anonimizzazione generata ad ogni intercettazione viene ora salvata all'interno della cartella `extracted` come file JSON (es. `proxy_session_timestamp.json`).

## [0.32-alpha] - 2026-05-26
### Aggiunto
- **Anonimizzatore Testo Manuale in Dashboard**: Aggiunta una nuova sezione nella UI web (`index.html`) che permette all'utente di incollare direttamente del testo, anonimizzarlo istantaneamente tramite la nuova API `/api/v1/anonymize_text` e copiare il risultato, rendendo l'anonimizzatore utilizzabile anche senza API o integrazioni IDE.

## [0.31-alpha] - 2026-05-26
### Aggiunto
- **API Proxy Locale Universale**: Germano AI ora funge da vero e proprio Proxy API compatibile con lo standard OpenAI. Intercetta automaticamente e anonimizza in RAM tutti i prompt testuali, prima che raggiungano l'LLM, e de-anonimizza al volo le risposte generate (supportando il Server Sent Events - Streaming).
- **Endpoint HTTP Interni in `daemon.py`**: Introdotto un mini-server HTTP su thread dedicato per elaborazioni in tempo reale senza latenze da I/O su disco.
- **Supporto Configurazione Proxy**: Aggiunto campo `target_api_url` in `config.json`.

## [0.30-alpha] - 2026-05-26
### Aggiunto
- **Plugin Installer**: Aggiunto il supporto per Lovable e le estensioni Cline / Roo Code in `install_ai_plugins.py`.
- **Plugin Uninstaller**: Creato lo script `UNINSTALL_AI_PLUGINS.bat` e il relativo backend Python per facilitare la rimozione delle configurazioni dei plugin IA.

## [0.29-alpha] - 2026-05-25
### Modificato
- **Esempio di uso**: Aggiornamento del testo dell'esempio per specificare l'assenza di necessità di connessione internet e generalizzare i casi d'uso.

## [0.28-alpha] - 2026-05-25
### Modificato
- **Esempio di uso**: Revisione del testo per includere l'applicazione Windows e server MCP.

## [0.27-alpha] - 2026-05-25
### Modificato
- **Esempio di uso**: Aggiornato il testo dell'esempio di utilizzo nella landing page e nei file README per riflettere meglio i LLM online e le normative della PA.

## [0.26-alpha] - 2026-05-25
### Aggiunto
- **Esempio di uso**: Aggiunto l'esempio di utilizzo dell'IA pubblica assieme allo scudo privacy di Germano direttamente nella homepage del sito (hero section) e in testa al README principale su GitHub.

## [0.25-alpha] - 2026-05-24
### Aggiunto
- **Controlli Pre-flight Build**: Aggiunto un controllo rigoroso nello script `build_release.py` che impedisce di generare lo zip finale se il Python portatile manca nella cartella `runtime`. Inoltra verifica e aggiorna automaticamente le dipendenze essenziali (`python-pptx`, `pywin32`, `beautifulsoup4`) scaricandole all'interno del runtime portatile prima di procedere al build, garantendo un pacchetto sempre funzionante e standalone al 100%.

## [0.24-alpha] - 2026-05-24
### Rimosso
- **install_deps.bat**: Eliminato lo script di installazione delle dipendenze via pip (`python-pptx`, `pywin32`, `beautifulsoup4`) per garantire che l'ambiente sia nativamente standalone al 100%, pre-impacchettando le librerie nel runtime senza richiedere connessione internet all'utente finale.

## [0.23-alpha] - 2026-05-24
### Aggiunto
- **Traduzione README**: Aggiunto il file `README.en.md` per il supporto in lingua inglese.
- **Language Switcher**: Aggiunti link in cima ai file README (sia in italiano che in inglese) per facilitare il passaggio da una lingua all'altra (`README.md` <-> `README.en.md`).

## [0.22-alpha] - 2026-05-24
### Aggiunto
- **Scansione Automatica Editor**: Aggiunta la funzione di scansione automatica all'avvio dell'installer multipiattaforma. Se non viene trovato alcun editor supportato, il sistema restituisce chiaramente l'errore "Code editor non trovato", ma permette comunque la configurazione manuale.
- **Documentazione Estesa**: Aggiunta la documentazione approfondita sulle integrazioni AI multipiattaforma (lo "Scudo Privacy") sia nel file README.md principale, sia nella Knowledge Base del sito (guide.html).

## [0.21-alpha] - 2026-05-24
### Aggiunto
- **Launcher BAT per l'Installer**: Aggiunto lo script rapido `INSTALL_AI_PLUGINS.bat` nella cartella root `STANDALONE` per permettere agli utenti di avviare l'installer multipiattaforma con un semplice doppio clic, senza dover usare il terminale.

## [0.20-alpha] - 2026-05-24
### Aggiunto
- **Supporto AI Universale (MCP)**: Esteso il supporto del plugin non solo ad Antigravity, ma anche a **Cursor IDE, Windsurf, Claude Code, GitHub Copilot e OpenCode**.
- **Installer Interattivo**: Aggiunto lo script multipiattaforma `install_ai_plugins.py` per generare automaticamente le configurazioni (json/comandi) necessarie ad abilitare il plugin privacy nei vari editor IA.
- **Rinominata la cartella**: La cartella del plugin è stata rinominata da `antigravity_plugin` in `ai_plugins` per riflettere il supporto universale.

## [0.19-alpha] - 2026-05-24
### Aggiunto
- **Plugin per Antigravity**: Aggiunto il supporto nativo ad Antigravity tramite un server MCP dedicato (`mcp_server.py`).
- **Autostart e Webview Automatica**: Il plugin verifica l'esecuzione del demone, lo avvia se necessario, e apre in automatico la Dashboard nel browser predefinito.
- **Tool di Anonimizzazione Obbligatoria**: Esposto il tool `read_anonymized_file` che intercetta i file letti dall'IA forzandoli attraverso le API di censura locale.

## [0.18-alpha] - 2026-05-20
### Modificato
- **Aggiornamento Librerie**: Aggiornate le dipendenze core a versioni stabili più recenti (`openpyxl` a `3.1.5`, `PyMuPDF` a `1.27.2.3`, `transformers` a `5.9.0`, `requests` a `2.34.2`, `numpy` a `2.4.6`, e `pandas` a `3.0.3`) per miglioramenti delle prestazioni e stabilità del demone.
- **Allineamento Versioni**: Allineata la variabile `APP_VERSION` nel backend `server.py` alla versione globale del rilascio (`0.18-alpha`).

## [0.17-alpha] - 2026-05-19
### Aggiunto
- **Supporto Esteso Dati e Web**: Implementata elaborazione nativa per file `.csv` (celle), `.xml` (nodi di testo e tail) e `.html`/`.htm` (manipolazione DOM tramite BeautifulSoup).
- **Archivi Compressi `.zip`**: Il demone ora decomprime automaticamente gli archivi `.zip`, processa iterativamente tutti i file supportati all'interno (immagini, documenti, ecc.) e li ri-assembla in un nuovo archivio `.zip` censurato, mantenendo intatta la struttura delle cartelle interne.
- **Supporto Email (`.eml`)**: Elaborazione nativa dei file email. Censurati gli header (`Oggetto`, `Mittente`, `Destinatario`) e il corpo del messaggio, sia esso in `text/plain` o formattato in `html`.
- **Supporto OpenDocument (`.odt`, `.ods`, `.odp`)**: Accesso diretto agli archivi OpenOffice/LibreOffice tramite modifica nativa del file `content.xml` interno all'archivio, evitando corruzioni o dipendenze esterne.
- **Supporto Legacy Word (`.doc`)**: Aggiunto supporto a documenti Word 97-2003 tramite conversione bidirezionale temporanea in background con `win32com`.

## [0.16-alpha] - 2026-05-19
### Aggiunto
- **Supporto Presentazioni PPTX e PPT**: Aggiunto il pieno supporto alle presentazioni PowerPoint (`.pptx`). Implementata inoltre una logica di conversione automatica "al volo" tramite `win32com` per i vecchi file `.ppt` binari.
- **Supporto Avanzato RTF**: Inserita la logica di fallback tramite `win32com` per convertire i file testuali `.rtf` in formato nativo `.docx` prima dell'anonimizzazione, azzerando le corruzioni della formattazione causate da regex dirette sui tag nativi.
- **PDF Incapsulati e Portfolio**: Implementata, tramite la libreria `PyMuPDF`, l'estrazione e l'anonimizzazione ricorsiva dei documenti `.pdf` allegati all'interno di altri documenti `.pdf` (Portfolio/Embfiles).
- **Oggetti OLE in Office**: Sviluppato l'accesso nativo agli archivi ZIP interni dei file `.docx` e `.xlsx` per individuare, estrarre e oscurare automaticamente i file `.pdf` trascinati o incorporati nelle pagine ("Oggetti OLE/Embeddings"), ri-assemblando poi il documento in modo trasparente.

## [0.15-alpha] - 2026-05-12
### Aggiunto
- **Anonimizzazione Contestuale**: Sostituita l'etichetta fissa `redacted` con tag contestuali dinamici forniti da `privacy-filter` e dalle regex (es. `[PERSONA]`, `[EMAIL]`, `[CODICE_FISCALE]`).
- **Censura Selettiva**: Introdotti 9 switch nella UI della Dashboard per permettere la scelta granulare di cosa anonimizzare e cosa lasciare in chiaro (Nomi, Indirizzi, Email, Telefoni, Carte, Segreti, ecc.).

## [0.14-alpha] - 2026-05-12
### Modificato
- **Design Logo**: Rimossa l'icona a forma di scudo (`fas fa-shield-alt`) e impostato il font a `Pixelify Sans` per un look più pulito, su richiesta esplicita.

## [0.13-alpha] - 2026-05-12
### Modificato
- **Responsività Mobile Completa**: Riscritta intera sezione responsive del CSS con tre breakpoint (900px, 768px, 400px). Navbar, Hero, Griglie PA/PD, Step Flow, Sezione API, Download e Footer ora si adattano perfettamente a smartphone e tablet. La pagina Guida (Knowledge Base) collassa sidebar sopra il contenuto su schermi piccoli.
- **Testi aggiornati**: Pulsante API rinominato in "Manuale e Documentazione" (centrato), titolo download cambiato in "Provalo! (è completamente gratis e Open Source)".
- **Navigazione**: Rimosso tasto Home dal menu, il logo è ora cliccabile e rimanda alla homepage.

## [0.12-alpha] - 2026-05-12
### Risolto
- **Deprecation Warning Transformers**: Risolto un warning a console generato dalla libreria `transformers` sostituendo il parametro deprecato `torch_dtype` con `dtype` durante l'inizializzazione del modello matematico in `daemon.py`.

## [0.11-alpha] - 2026-05-12
### Modificato
- **Miglioramento UI/UX nella Dashboard**: Quando viene selezionato il profilo "Germano PA", i filtri (OCR, Biometrica, Dati Sensibili e Soglia) vengono automaticamente disabilitati. Ora l'interfaccia rispecchia questo blocco "ingrigendo" visivamente i toggle (opacity: 0.5) e mostrando un cursore `not-allowed`. Al passaggio del mouse viene visualizzato un tooltip informativo che spiega all'utente di passare al profilo "Germano PD" per sbloccare le funzionalità.

## [0.10-alpha] - 2026-05-12
### Aggiunto
- **Suite di Sviluppo (Dev Tools)**: Creata la cartella `DEV_TOOLS` esterna al pacchetto dell'utente finale. Contiene lo script `update_and_test.py` che permette agli sviluppatori di aggiornare automaticamente le dipendenze, avviare il backend locale, e stressare l'API `/api/v1/anonymize` inviando documenti mock (generati in `test_files`). Valida infine che i dati sensibili siano stati censurati correttamente nel flusso binario di risposta.

## [0.09-alpha] - 2026-05-12
### Aggiunto
- **API REST Locale Sincrona**: Aggiunto l'endpoint `POST /api/v1/anonymize` al server Flask. Ora software di terze parti (CRM, Gestionali) possono inviare un file a Germano AI e ricevere come risposta HTTP diretta il file PDF/Word anonimizzato, delegando il calcolo asincrono al background.
- **Nuovo Layout Knowledge Base**: Riprogettata la pagina `guide.html` con un vero layout da Knowledge Base (sidebar sticky a sinistra per la navigazione rapida e contenuti estesi a destra).
- **Documentazione API**: Inserita nella KB una sezione dedicata per spiegare le chiamate API con esempi in cURL.
- **Scroll-spy Navigazione**: Aggiunto Intersection Observer in Javascript per evidenziare dinamicamente i link della sidebar durante lo scorrimento della documentazione.

## [0.08-alpha] - 2026-05-12
### Aggiunto
- **Pagina "Documentazione / Guida"**: Creata la pagina `guide.html` nel sito web ufficiale, completamente bilingue, contenente i Primi Passi, Struttura delle Cartelle, Requisiti di Sistema e Tecnologie Utilizzate.
- **Sistema Auto-Update**: Inserito un sistema di notifica automatica in `server.py` e `script.js` (Standalone). All'avvio della dashboard, il sistema verifica l'ultima release dal file `VERSION` su GitHub e mostra un banner se c'è un aggiornamento disponibile.

## [0.07-alpha] - 2026-05-12
### Modificato
- Scambiato l'ordine degli elementi nella navbar: il selettore lingua ora è al centro-destra e il pulsante Download è posizionato all'estrema destra.
- Migliorata la fluidità e il layout della navbar su dispositivi mobili.

## [0.06-alpha] - 2026-05-12
### Modificato
- Rimosse 3 voci superflue dal menu di navigazione ("Cos'è", "PA vs PD", "Casi d'Uso").
- Spostato a destra il pulsante principale "Download" sulla navbar.

## [0.05-alpha] - 2026-05-12
### Aggiunto
- Inserita firma "Sviluppato da Yes Consulting - www.yesc.it" sia nel file README.md del repository GitHub che nel footer dinamico (IT/EN) del sito web ufficiale.

## [0.04-alpha] - 2026-05-12
### Aggiunto
- **SEO Multilingua e Indicizzazione Inglese**: Inseriti tag `hreflang` e traduzione dinamica di `title` e `meta description` tramite manipolazione del DOM.
- **Supporto URL Parameter**: Aggiunta logica `?lang=en` o `?lang=it` con `history.pushState` al click sulle bandierine per permettere la condivisione diretta di una lingua specifica e aiutare l'indicizzazione dei motori di ricerca.

## [0.03-alpha] - 2026-05-12
### Aggiunto
- **Supporto Multilingua (IT/EN)**: Implementata architettura JSON `data-i18n` con rilevamento automatico della lingua via `navigator.language` e selettore bandierine (/).
- **SEO Optimization**: Aggiunti tag meta e Open Graph per una perfetta indicizzazione e condivisione sui social.
- **Spiegazione Licenza GNU GPL v3**: Aggiunto paragrafo esplicativo sui diritti e doveri del software libero.
- **Made in Sassari**: Aggiunto badge nel footer per evidenziare l'origine del progetto in Italia.

## [0.02-alpha] - 2026-05-12
### Aggiunto
- Aggiornamento della Landing Page con specifiche di legge (CAD e GDPR).
- Spiegazione estesa della differenza tra Pubblica Amministrazione (Germano PA) e Pubblico Dominio (Germano PD).
- Inserita sezione di collaborazione Open Source su GitHub.
- Esempio esplicito di censura biometria e OCR su documenti d'identità.

## [0.01-alpha] - 2026-05-11
### Aggiunto
- Prima release Standalone ufficiale.
- Riorganizzazione del layout UI in CSS Grid a colonne.
- Sistema "Killer" di processi orfani all'avvio.
- Gestione timeout, fallback CPU/GPU e quarantena documenti danneggiati.
- Supporto a file PDF, DOCX, XLSX, TXT, RTF.
