# Germano AI - La Privacy Documentale, nell'Era dell'Intelligenza Artificiale.

 *Read this in other languages: [English](README.en.md)*

**Versione 2.10** (6 dicembre 2026): **assistente interattivo «Occhialoni»** (aiuto contestuale con guide passo-passo «Mostrami come farlo» che saltano sui pulsanti reali) e **Knowledge Base offline/online riorganizzata in 14 capitoli e 5 aree**, integrata nella grafica dell'app con **ricerca istantanea e 8 filtri per area**. La **2.00** (29 novembre 2026) aveva introdotto: **tutti i modelli in ONNX Runtime, senza PyTorch**, firme e targhe con rilevatori nuovi, Vault cifrato, aggiornamenti firmati, manifesti dei modelli (dettagli sotto). La 1.10 (25 novembre 2026) aveva introdotto: **motore di anonimizzazione potenziato con 3 ensemble ONNX locali** — Testo a 3 modelli paralleli (*Privacy Filter ONNX Q4* ~645 MB RAM + *Italian NER XXL* + *GLiNER2-PII ONNX* con **categorie personalizzate zero-shot**), OCR Ensemble (*PP-OCRv5 + PP-OCRv6*, fino al 100% dei PII su scansioni) e Audio Ensemble (*NVIDIA Parakeet TDT 0.6B v3 + Whisper*, con cross-redazione fuzzy dei PII parlati). Vedi [Novità della 1.10](#novità-della-110-motore-potenziato-con-3-ensemble-onnx--categorie-personalizzate-zero-shot) e il [CHANGELOG](CHANGELOG.md).

*<span style="color: #007bff; font-weight: bold;">Caso d'Uso 1</span>: Hai semplicemente un gran numero di documenti da anonimizzare sul tuo computer o server o NAS. Germano funziona in modalità standalone e restituisce i documenti anonimizzati; supporta molti formati ed è altamente configurabile. Tu semplicemente copi la cartella contenente i file dentro ad input e ricevi i file anonimizzati nella cartella output. Germano mantiene la struttura della directory e delle sottocartelle originali. Germano anonimizza testo, prompt e volti ed è compatibile con il GDPR; Germano è un'applicazione Windows locale e offline (non richiede accesso ad internet per funzionare).*

*<span style="color: #007bff; font-weight: bold;">Caso d'Uso 2</span>: Vuoi usare la potenza di un LLM online (chatgpt, gemini, claude, copilot, deepseek..) ma i tuoi documenti o il testo che scrivi nel prompt contengono dati personali che non vuoi o non puoi inviare all'AI (come da normativa vigente per la Pubblica Amministrazione)? Germano anonimizza questi dati per te: con **Chatbot e Agenti AI** parli direttamente con l'AI che preferisci (e con la **Glass Window** vedi in tempo reale cosa le arriva), oppure si integra come Proxy API Locale con gli strumenti che già usi e che permettono di cambiare l'indirizzo del servizio: Claude Code, Codex, OpenCode, Aider e gli altri. Se sul prompt scrivi "Mario Rossi" se ne accorge e lo sostituisce con [PERSONA_1] prima che venga inviato all'LLM online. In questo modo l'AI online avrà in input solo i documenti e i testi anonimizzati.*

Germano AI è una potente suite open-source progettata per **l'anonimizzazione intelligente** e massiva di documenti e flussi di testo. Basata su motori di Intelligenza Artificiale locale, garantisce la totale privacy dei dati elaborando i file **100% offline** (senza inviare dati al cloud) ed è pronta all'uso al primo colpo anche su un PC con **Windows 11 Vanilla** appena installato, senza richiedere connessione Internet né installazioni preliminari.

> Sviluppato orgogliosamente in Italia da **[Yes Consulting](https://www.yesc.it/)**

---

## Quickstart (Come funziona)

Germano si apre sulla scheda **Chatbot e Agenti AI**, dove parli con l'AI che preferisci e Germano oscura i dati personali prima che escano. Accanto, la scheda **Sanitizzazione Manuale & Vault** conserva tutto il lavoro in blocco sui file.

1. Apri **Germano AI** dal collegamento sul Desktop o dal menu Start (Windows), da Launchpad o dalla cartella Applicazioni (macOS) oppure dal menu delle applicazioni (Linux): si apre direttamente in una finestra dedicata (senza finestre nere di terminale né browser esterni; la **X rossa** in alto a destra chiude completamente l'intero programma e tutti i processi di calcolo in background). Alla prima apertura scegli la modalità operativa (nel dubbio lascia **Standalone**: tutto resta sul tuo computer).
2. **Parla con un'AI, protetto:** scegli il modello **in basso a destra** (sono selezionabili solo le AI rilevate: Claude Code, Antigravity CLI, i modelli locali di Ollama, LM Studio e Jan, i servizi via API con una chiave; le altre restano in grigio con il motivo e, accanto, il pulsante dell'**Assistente di configurazione** che le installa o le configura), scrivi (**Invio** invia, **Maiusc+Invio** va a capo) e allega file con la graffetta o trascinandoli. All'AI arrivano solo le etichette (es. `[PERSONA_1]`); la risposta arriva in streaming, con Markdown e codice evidenziato, già con i tuoi dati veri.
3. **Verifica con la Glass Window:** il pulsante **Glass Window** in alto a destra apre un pannello trasparente che mostra in tempo reale tutto ciò che viene comunicato al modello (testo originale, dati intercettati dal filtro di privacy e dal Vault, testo effettivamente inviato, payload HTTP/CLI grezzo, stream della risposta) e permette di **interrompere l'operazione** in qualsiasi momento.
4. **Anonimizza file in blocco:** nella scheda **Sanitizzazione Manuale & Vault** trascina documenti o intere cartelle sul riquadro **input** (oppure copiali nella cartella **`input`**): Germano li anonimizza e salva i documenti puliti in **`output`**, con la stessa struttura di sottocartelle; gli originali vanno in **`processed`**, i file non elaborabili in **`failed`** con il motivo e il pulsante **Rimetti in coda**. I quattro riquadri sono un'anteprima delle cartelle vere, come in un file manager.

 **Tip Produttività:** il motore di protezione si avvia da solo al primo invio o quando aggiungi documenti; finché è spento nessun dato esce. Puoi aggiungere file *mentre il software sta già lavorando*: vengono messi in coda senza riavviare nulla. **Esporta elenco** salva in CSV (per Excel) l'elenco dei documenti pronti o non riusciti, e il riquadro **«Sanitizzazione manuale di un testo»** anonimizza al volo un testo da incollare in qualsiasi AI (e ripristina la risposta).

 **[SCARICA GERMANO AI STANDALONE](https://download.germano.ai)**

---

## Novità della 2.10: Assistente interattivo «Occhialoni» e Knowledge Base integrata

- **Assistente contestuale «Occhialoni» (Dashboard, Remote Control e Client):** si attiva automaticamente, propone domande sul contesto attuale e con **«Mostrami come farlo»** salta a destra e a sinistra vicino ai pulsanti veri guidandoti passo dopo passo (10 percorsi guidati), con link diretto alla Knowledge Base alla fine di ogni fumetto, pulsante **×** sempre presente e interruttore nelle Impostazioni (`enable_assistant`).
- **Guida riorganizzata e integrata nell'app:** 14 capitoli in 5 aree (dall'avvio rapido alle API, FAQ in fondo), «In sintesi» in testa a ogni capitolo, ricerca istantanea con filtri per area, esempi lunghi e FAQ in riquadri apribili, pulsanti «Copia»; nella Dashboard e nel Remote Control ha la stessa grafica dell'app, aperta da sola (`GUIDA_OFFLINE.html`) ha un'intestazione compatta. Funziona senza Internet.

## Novità della 2.00: tutto in ONNX, firme e targhe rifatte, fiducia e manifesti

- **Niente più PyTorch, transformers ed EasyOCR:** testo, OCR, firme e targhe girano in ONNX Runtime; il runtime di Windows pesa meno della metà (587 MB invece di 1.275) e il motore usa 274 MB di memoria in meno, con lo stesso richiamo sui documenti di collaudo.
- **OCR:** ensemble *PP-OCRv5* + *PP-OCRv6 small* con rilettura dei codici (codice fiscale, IBAN, targhe); pagine ruotate raddrizzate, scansioni rese fino a 300 dpi.
- **Firme:** due rilevatori in unione (*Conditional-DETR-50* e *RF-DETR*) coprono il 97% delle firme dei documenti reali di prova; il modello precedente non ne trovava. **Ricontrolla i documenti con firme elaborati con la 1.10.**
- **Targhe:** due *YOLOv9* (licenza MIT) in unione: più richiamo, 20 volte più veloci.
- **Fiducia:** Vault cifrato a riposo, aggiornamenti accettati solo con firma Ed25519, firewall di Windows aperto solo in modalità Server e solo sulle due porte di Germano, segreto di sessione locale per i computer con più utenti, manifesto con licenza e impronta SHA-256 per ogni modello.
- **Predefiniti più prudenti:** aggiornamento automatico, registro delle sessioni e strumenti dell'Harness spenti finché non li si accende.
- **Sistema 2:** Qwen3.5-0.8B in versione *Q6_K* con llama.cpp aggiornato, una domanda alla volta: decisioni ripetibili, il 42% più rapide, memoria sotto 1 GB (prima fino a 7 GB sui lavori lunghi) e nessun dato vero rilasciato sui 357 casi di calibrazione.
- **Server in moduli:** il file unico del server è diviso in 18 moduli (`germano/web/`), con le stesse rotte e le stesse API.
- **Estensione Google Chrome (Google Workspace + Web) e Plugin Microsoft Office (Word, Excel, PowerPoint):** disponibili sia nella Suite sia nel Client, con pulsante **«Anonimizza tutto»**, **rotellina `⚙️`** per scegliere quali delle 19 categorie (e categorie personalizzate) oscurare, ripristino 1-clic e installazione tramite flag CLI (`--install-chrome`, `--install-word`, `--install-excel`, `--install-powerpoint`, `--install-office`, `--install-all-addons`), nel primo popup di configurazione o in *Impostazioni › Estensioni e plugin*.

## Novità della 1.10: motore potenziato con 3 ensemble ONNX + categorie personalizzate zero-shot

Il motore locale di Germano (100% offline, senza GPU) passa a **3 ensemble paralleli ONNX** con **11 modelli locali** e un installer ancora più compatto e leggero in RAM:

- **Testo — Ensemble 3 modelli ONNX + Categorie personalizzate zero-shot:** *Velvet Privacy Filter 1.5B* usa ora il modello ufficiale **ONNX Q4** (~645 MB di RAM invece di 5,3 GB, avvio in ~10 s) in parallelo senza GIL con *Italian NER XXL ONNX* e il nuovo **GLiNER2-PII ONNX** (31+ classi multilingua), raggiungendo il **99,1%** sui documenti difficili con 0 leak e sbloccando le **categorie personalizzate zero-shot** (`custom_pii_labels` → `[DATO_PERSONALIZZATO_N]`, es. *numero pratica, codice cliente, nome progetto*, mai rilasciate dal Sistema 2 e ripristinate dal Vault).
- **OCR — Ensemble PP-OCRv5 + PP-OCRv6:** il nuovo *RapidOCR PP-OCRv5 Mobile Latin* (ONNX, 13 MB) lavora in parallelo con *EasyOCR* fondendo tutti i riquadri rilevati (**100%** di copertura PII su scansioni, fax e foto storte); in *Impostazioni › Sistema e registro* è selezionabile anche il solo *RapidOCR PP-OCRv5* (**4,5× più veloce**, 98,3% PII) o il solo *EasyOCR*.
- **Audio — Ensemble NVIDIA Parakeet TDT 0.6B v3 + Whisper Small:** il nuovo *Parakeet TDT v3* (ONNX INT8, 25 lingue europee) affianca *Whisper Small* con selezione del trascritto migliore per segmento e cross-redazione fuzzy dei PII parlati (nomi, telefoni, P.IVA) anche in registrazioni rumorose; selezionabile anche il solo *Parakeet v3* (**5× più veloce**) o il solo *Whisper* (99 lingue).

Dettagli e misure complete nel [CHANGELOG](CHANGELOG.md).

---

## Novità della 1.00: dock rapido modello ed effort + menu unificato per ogni sistema

Il selettore AI (in **Dashboard**, **Remote Control** e **Germano Client**) unifica modello e parametri in un solo punto ancora più veloce e leggibile:

- **Cambio modello ed effort già nella barra in basso:** nella capsula compatta in basso a destra (`[ ● Sistema ⌄ | Modello ▾ | effort ▾ | ⚠️ ]`) cambi modello e sforzo di ragionamento in un clic senza aprire il menu; i livelli si adattano automaticamente al modello scelto.
- **Tutti i sistemi disponibili subito configurabili nel menu:** aprendo il menu vedi insieme tutte le AI rilevate e pronte (es. *Antigravity CLI*, *Claude Code*, modelli locali e servizi cloud configurati), ciascuna con i propri menu rapidi `[ Modello ▾ ]`, `[ effort ▾ ]` e il pulsante `[ Parametri ▾ ]` per aprire inline permessi, YOLO, temperatura, token massimi e *Ripristina predefiniti*. Puoi configurare Antigravity in un modo e Claude Code in un altro in modo del tutto indipendente.

Restano i parametri dinamici specifici per modello della 0.99, i predefiniti massimi, YOLO locale disattivabile, Server MCP e UTCP. Dettagli nel [CHANGELOG](CHANGELOG.md).

---

## Novità della 0.99: parametri specifici per ogni singolo modello scelto

Il selettore **Parametri** (in **Dashboard**, **Remote Control** e **Germano Client**) ora adatta campi, valori ammessi, range e predefiniti al **modello esatto** che hai selezionato, salvando le scelte separatamente per ogni modello:

- **Antigravity CLI (`agy`) dinamica senza conflitti:** i modelli rilevati da `agy models` vengono raggruppati per modello base (es. *Gemini 4 Neon*, *Gemini 3.8 Flash*, *Claude Opus 5.5*, *Orchestrator*, *GPT-OSS 120B*) esponendo solo i livelli `--effort` reali di ciascuno (`low..xhigh` su Neon/Hydrogen, `low..high` su Flash/Carbon/Claude 5.5, nessun campo sforzo su Orchestrator e GPT-OSS 120B), con migrazione automatica degli ID salvati in precedenza e fix YOLO (`always-proceed` senza avvisi).
- **Claude Code e tutti i 19 servizi API/locali:** ogni famiglia mostra solo i parametri validi per quel modello (es. `gpt-5.4` mostra `temperature`/`top_p` solo con `effort=none` e usa `max_completion_tokens`; `o3`/`deepseek-reasoner`/`claude-opus-5-5`/`kimi-k3` nascondono `temperature`/`top_p`; `gpt-4o`/`deepseek-chat`/`claude-haiku-4-5`/`gemini-2.0-flash`/`llama3.2` nascondono `reasoning_effort`; modelli personalizzati supportati in tempo reale via `/api/harness/v2/param_schema`).

Restano il selettore AI pulito della 0.98, i predefiniti massimi, YOLO locale disattivabile, Server MCP e UTCP. Dettagli nel [CHANGELOG](CHANGELOG.md).

---

## Novità della 0.98: selettore AI pulito (solo modelli rilevati) e tendina completa di tutti i modelli

Il menu di scelta del modello in basso a destra (**Dashboard**, **Remote Control** e **Germano Client**) è stato reso più rapido e leggibile:

- **Solo modelli rilevati all'apertura:** aprendo il menu vedi subito le AI pronte all'uso (CLI rilevate come Antigravity CLI e Claude Code, modelli locali avviati, servizi cloud con chiave già configurata e *Solo protezione*).
- **Freccina espandibile per gli altri servizi:** i servizi non avviati o senza chiave API sono raccolti nella riga **› Altri modelli e servizi**, chiusa di default e apribile con un clic (si espande anche in automatico quando cerchi un nome nella barra di ricerca).
- **Tendina completa di tutte le opzioni (`<select>`):** sostituito il vecchio `<datalist>` con una tendina vera che mostra sempre **tutti** i modelli disponibili con nome leggibile e ID (ad es. tutti i 27 modelli di Antigravity CLI, oltre a *Predefinito (auto)* e *Altro modello (scrivi nome)…*), senza filtrarli sul valore già scelto.

Restano tutti i predefiniti della 0.97 (sforzo massimo `max`/`xhigh` per ogni modello, YOLO locale disattivabile per Claude Code e Antigravity CLI, step-down HTTP 400, Server MCP e UTCP). Dettagli nel [CHANGELOG](CHANGELOG.md).

---

## Novità della 0.97: sforzo di ragionamento (`reasoning_effort`) per Qwen e per tutti i modelli

Nel selettore **Parametri** accanto ai modelli (**Dashboard**, **Remote Control** e **Germano Client**), lo **Sforzo di ragionamento** è ora disponibile su **ogni modello e servizio**:

- **Tutti i 18 servizi compatibili OpenAI (cloud e locali):** Qwen (`qwen`, `qwen-token` / Qwen4-Max, `qwen-coding`), GLM / Z.ai, OpenAI, Google Gemini, DeepSeek, Grok / xAI, OpenRouter, Kimi / Moonshot, Meta Muse, Mistral, Perplexity, Groq, **Ollama**, **LM Studio** e **Jan** espongono `reasoning_effort` con i livelli **`none`**, **`low`**, **`medium`**, **`high`**, **`xhigh`** e **`max`**.
- **Anthropic API:** invia il livello scelto (`low`…`max`) come `output_config: {"effort": ...}` in aggiunta a `thinking` e `thinking_budget`.
- **Predefiniti massimi (`max`/`xhigh` + YOLO locale):** ogni modello parte allo sforzo massimo (`max` su Claude Code, Antigravity CLI e Anthropic; `xhigh` su Qwen e su tutti gli altri 18 servizi cloud e locali); su questo computer **Claude Code** e **Antigravity CLI (`agy`)** partono in modalità YOLO (`--dangerously-skip-permissions`, `--mode auto` su `agy`, sempre disattivabile nel selettore e sempre bloccata `403` dalla rete).
- **Step-down e fallback automatico su HTTP 400:** se un modello non accetta un livello alto (es. `max` o `xhigh`), Germano scala automaticamente al livello inferiore ammesso (`xhigh` o `high`) oppure omette il campo opzionale, sia in streaming sia nelle richieste sincrone.

Dettagli e collaudi nel [CHANGELOG](CHANGELOG.md); guida d'uso nel capitolo 2 della Guida.

---

## Novità della 0.96: selettore dei parametri per ogni AI e guida riorganizzata

Accanto al selettore del modello in basso a destra nella chat protetta (**Dashboard**, **Remote Control** e **Germano Client**) compare un **selettore dedicato ai parametri**, adattato dinamicamente all'AI scelta:

- **Claude Code:** modelli rapidi (`default`, `opus`, `sonnet`, `haiku`, `claude-opus-4-6`, `claude-sonnet-4-6`, `claude-haiku-4-5` + campo libero), sforzo di ragionamento (`--effort`: `low`, `medium`, `high`, `xhigh`, `max`), modalità permessi (`restricted` predefinito sicuro, `default`, `acceptEdits`, `plan`, `dontAsk`, `bypassPermissions`), **Salta i permessi** (`--dangerously-skip-permissions`, solo su questo computer), strumenti CLI (`none`/`default`, solo locale), turni massimi (`--max-turns`) e modello di riserva (`--fallback-model`).
- **Antigravity CLI (`agy`):** sforzo di ragionamento (`--effort`), mantenendo sempre gli strumenti bloccati (`strict`).
- **Servizi API e modelli locali:** `temperature`, `max_tokens`, `top_p`, `reasoning_effort` (OpenAI, OpenRouter, xAI, Gemini, DeepSeek), `thinking` + `thinking_budget` (Anthropic) e `enable_thinking` (Qwen, GLM), con fallback automatico se un endpoint rifiuta un campo opzionale.
- **Sicurezza e trasparenza:** i parametri locali avanzati (`skip_permissions`, sblocco permessi/strumenti) non esistono nello schema dalla rete e vengono bloccati con `403`; nella **Glass Window** sono sempre visibili i parametri applicati, il comando/JSON completo e l'eventuale avviso.
- **Documentazione più chiara:** guida offline e online riorganizzata nei 15 capitoli senza lunghe premesse in cima; layout mobile migliorato per intestazione e popover.

Dettagli e collaudi nel [CHANGELOG](CHANGELOG.md); guida d'uso nel capitolo 2 della Guida.

---

## Novità della 0.95: Server MCP e UTCP, Germano nei flussi di lavoro

Germano diventa uno **strumento** per gli altri sistemi: Claude Desktop, Claude Code, Google Antigravity, Cursor, Windsurf, Visual Studio Code, Gemini CLI, n8n, agenti e script lo usano **in ingresso** (anonimizzare testi e documenti, ispezionare i dati personali, bloccare le fughe prima che qualcosa esca) e **in uscita** (ripristinare i dati originali nelle risposte). Motore di protezione, modelli locali e formati sono quelli della 0.91.

- **Server MCP** (Model Context Protocol) su `http://127.0.0.1:8181/mcp` (Streamable HTTP), `/mcp/sse` (SSE per n8n e i client meno recenti) e in **stdio** (`server.py --mcp-stdio`: si collega al Germano aperto o lavora da solo). Revisioni 2025-11-25, 2025-06-18, 2025-03-26 e 2024-11-05; 8 strumenti con schemi di ingresso e di uscita, 4 risorse e 3 prompt.
- **8 strumenti** — ingresso: `germano_anonymize_text`, `germano_anonymize_file`, `germano_inspect_entities` (sola lettura), `germano_leak_check` (anche su payload JSON); uscita: `germano_deanonymize_text`, `germano_deanonymize_file`; verifica e stato: `germano_workflow_roundtrip`, `germano_status`.
- **UTCP 1.0** su `/utcp` e `/.well-known/utcp.json`, **OpenAPI 3.1** su `/openapi.json` e nuove **API REST** `/api/v1/anonymize-text`, `/api/v1/leak-check`, `/api/v1/deanonymize-text`... con lo stesso registro degli strumenti MCP.
- **Impostazioni › Integrazioni MCP e UTCP:** indirizzi e configurazioni da copiare, **Collega con 1 clic** ai client trovati sul PC (con copia di sicurezza del loro file), prova del flusso Ingresso → Uscita, token per la rete.
- **Sicurezza:** se il motore non è pronto la richiesta è bloccata (mai dati in chiaro presentati come sicuri), il Vault non viene mai elencato e il ripristino riguarda solo le etichette presenti; dalla rete servono il token delle integrazioni o una sessione utente e il ripristino vale solo per i dati della propria anonimizzazione; i percorsi dei file sono limitati alle cartelle consentite.

Dettagli, collaudi (anche con le SDK ufficiali MCP e UTCP) e limiti noti nel [CHANGELOG](CHANGELOG.md); manuale completo nella Guida, capitolo 12.

---

## Novità della 0.91: assistente di configurazione delle AI

Accanto a ogni AI, nel selettore dei modelli in basso a destra e tra le **AI rilevate** delle Impostazioni, un pulsante dice che cosa manca per usarla e lo fa con un clic (**Installa CLI**, **Accedi**, **Configura**, **Avvia**, **Installa**, **Scarica modello**, **Recupera chiave**); in *Impostazioni › AI, chiavi e Chatbot* c'è anche il pannello **Assistente di configurazione**. Motore di protezione, modelli locali e formati sono quelli della 0.90.

- **Google Antigravity CLI (`agy`) in Chatbot e Agenti AI:** *Installa CLI* scarica la CLI ufficiale di Google (impronta SHA-512 e, su Windows, firma «Google LLC») e la CLI usa da sola l'**account già collegato in Antigravity Desktop**, condiviso dal portachiavi del sistema: Germano non legge e non copia i token. Il testo parte già protetto, la CLI gira in un profilo isolato senza strumenti (se ne annuncia uno viene interrotta) e la Glass Window dichiara che le istruzioni interne della CLI vanno a Google senza passare dal Proxy. Con la CLI installata, mentre la Dashboard è aperta, Germano verifica circa ogni 10 minuti l'accesso e i modelli dell'account (`agy models`, verso Google, senza testi). Solo per chi usa questo computer, mai per i client della rete.
- **Qwen 4 Max e GLM 5.3:** nuovi servizi **Qwen Token Plan (Qwen4-Max)** con `qwen4-max-preview`, **Qwen Coding Plan**, **GLM (Z.ai)** e **GLM Coding Plan** con `glm-5.3` (anche nel Proxy e nel Remote Control). **Recupera configurazione** collega **senza copiarle** le chiavi già impostate per Qwen Code, Claude Code, OpenCode, Codex, Gemini CLI o nelle variabili d'ambiente: la chiave si legge al momento dell'uso.
- **Modelli locali anche spenti:** Ollama, LM Studio e Jan mostrano i modelli già scaricati sul disco anche quando il servizio è spento, con **Installa Ollama**, **Avvia** e **Scarica modello consigliato** (`qwen3.5:4b`, `gemma4:e4b`, `llama3.2:3b`, `qwen3.5:2b`).
- **Sicurezza:** l'assistente risponde solo a questo computer (mai dalla rete né dal Remote Control), con anti-CSRF e blocco delle impostazioni (`lock_settings`); i download partono solo dopo la tua conferma, in HTTPS e con impronta o firma verificate; nessuna chiave o token arriva alla pagina.

Dettagli, collaudi e limiti noti nel [CHANGELOG](CHANGELOG.md).

---

## Novità della 0.90: più veloce e in parallelo

La 0.90 lavora in parallelo dove prima aspettava, senza cambiare ciò che viene protetto. Misure sullo stesso PC (Intel i5-4570, 4 core, 16 GB di RAM, nessuna GPU) con gli stessi file: i dati oscurati coincidono con quelli della 0.80.

| Prova | 0.80 | 0.90 |
|---|---|---|
| PDF digitale di 12 pagine | 234,6 s | **132,0 s** (-44%) |
| Sistema 2 su un documento di 56 testi | 214,3 s (75 domande al modello) | **52,3 s** (22 domande) |
| Vault con 100.000 voci: salvataggio / lettura | 308 ms / 496 ms | **2 ms / 4 ms** |
| Trascrizione di 284 s di registrazioni | 107-126 s | **66 s** |
| Pagina scansionata (volti, firme, targhe, OCR) | 29,6 s | **26,7 s** |

- **Motore in parallelo:** Privacy Filter e Italian NER analizzano insieme lo stesso testo; ogni modello ha il proprio lock, così OCR, volti, firme e targhe servono richieste diverse nello stesso momento; Italian NER e OCR si caricano mentre si carica il Privacy Filter.
- **Corsia preferenziale (Fast-Lane):** le richieste interattive (Chatbot e Agenti AI, Proxy, API REST, Remote Control, client della rete) passano davanti ai documenti in coda nella cartella `input`.
- **Sistema 2 senza domande superflue:** i dubbi su parole già oscurate altrove nel documento non vengono più chiesti al modello locale (sul corpus di prova erano il 70%); un dubbio non chiesto resta sempre oscurato.
- **Documenti a lotti:** PDF scansionati a finestre di 8 pagine e immagini dei documenti Office a lotti, analizzati in un'unica chiamata.
- **Vault su SQLite (WAL):** `extracted/deanonymize_vault.db` con scritture e letture incrementali, più la copia portabile `deanonymize_vault.json` nel formato di sempre.
- **File per percorso e cache:** fra server e motore i file passano per percorso (niente base64); cronologia e allegati già protetti arrivano dalla cache del Proxy.
- **Audio a lotti:** le registrazioni da 60 secondi in su vengono trascritte da Whisper a lotti di 8 segmenti.
- **Client in parallelo e verificato:** fino a tre file insieme sul Germano Server, che viene messo alla prova con dati finti all'aggancio e ogni 10 minuti.
- **Proxy blindato:** anonimizzati anche gli argomenti degli strumenti degli agenti (`tool_use.input`, `function.arguments`, `functionCall.args`), con un controllo finale che blocca la richiesta se un dato rilevato è rimasto in chiaro.
- **Linux e macOS allineati:** i sorgenti e i pacchetti `.deb` e `.pkg` sono di nuovo identici a quelli Windows in tutti i file comuni.

Dettagli e misure complete nel [CHANGELOG](CHANGELOG.md).

---

## Installazione Multipiattaforma

Tutti gli installer ufficiali sono singoli file pronti all'uso su **[download.germano.ai](https://download.germano.ai/)** e contengono tutto il necessario: il programma, il proprio Python con tutte le librerie e (nella suite) gli 11 modelli IA locali (3 ensemble ONNX, visione e Sistema 2). L'installazione non scarica nulla da Internet e funziona su un sistema appena installato.

| Sistema | Suite completa | Client leggero |
|---|---|---|
| Windows 10/11 e Windows Server 2019/2022/2025 a 64 bit (anche in macchina virtuale) | `germano-2.00.exe` | `germano-client-2.00.exe` |
| macOS | `germano-2.00.pkg` (Apple Silicon, macOS 14 o successivo) | `germano-client-2.00.pkg` (Apple Silicon e Intel, macOS 11 o successivo) |
| Linux Ubuntu/Debian a 64 bit | `germano-2.00.deb` | `germano-client-2.00.deb` |

### Windows (10 / 11 a 64 bit)
1. **Download:** scarica `germano-2.00.exe`.
2. **Installazione:** doppio clic sull'installer. **Appena si apre chiede i permessi di amministratore** (richiesta UAC di Windows: scegli **Sì**): servono a consentire l'accesso dalla rete locale, sempre attivo, con una regola del firewall di Windows valida solo per il Python di Germano e solo per le reti private e di dominio (modalità Server LAN). Il programma si installa per l'utente corrente in `%LOCALAPPDATA%\Programs\Germano AI`, con i collegamenti sul Desktop e nel menu Start, la voce in Impostazioni > App e le cartelle di lavoro in `Documenti\Germano AI`; al termine la finestra dell'installer si chiude e **Germano AI si apre da solo**, con i permessi normali dell'utente. Le librerie Microsoft Visual C++ sono già incluse: non serve installare altro.
3. **Avvio:** collegamento **Germano AI** sul Desktop o nel menu Start (finestra dedicata, senza finestre nere di terminale).
4. **Disinstallazione:** Impostazioni > App > App installate > Germano AI (chiede i permessi di amministratore per togliere la regola del firewall); puoi scegliere se conservare le cartelle di lavoro e il Vault.

### Windows Server e macchine virtuali
- **Windows Server 2019, 2022 e 2025** (Standard e Datacenter) e macchine virtuali **VMware, Hyper-V, Proxmox VE (KVM), VirtualBox** e cloud (AWS, Azure, Google Cloud): nessuna GPU e nessun ridistribuibile da installare (le DLL di Visual C++ sono incluse). Consigliati 8–12 GB di RAM e 4 vCPU: i thread si adattano alle vCPU e il modello principale gira in ONNX Q4 (~645 MB RAM).
- **Senza finestra** (server, Server Core, attività pianificate): `Germano.exe --no-browser --mode=server` avvia server e motore senza finestre e scrive gli indirizzi locali e di rete nel registro e nella console; `Germano.exe --stop` lo arresta. Su Windows Server 2019, che non ha Microsoft Edge, Germano propone da solo di restare attivo così (Internet Explorer non viene usato).
- **Rete**: la regola del firewall vale per le reti private e di dominio; se una scheda è classificata come «Pubblica» (frequente nelle VM), se la regola manca o se i criteri di gruppo ignorano le regole locali, la Dashboard del server lo segnala con il comando per correggerlo. Nelle VM con rete NAT servono l'inoltro della porta TCP 8181 o una scheda in modalità bridge.

L'installer della suite pesa circa 3,4 GB (contiene tutti gli 11 modelli IA in ONNX): al primo doppio clic Microsoft Defender lo analizza e la finestra può comparire dopo qualche secondo. L'installer non ha ancora una firma digitale: se compare «Windows ha protetto il PC» scegli **Ulteriori informazioni > Esegui comunque**.

### macOS
1. **Download:** scarica `germano-2.00.pkg`. La suite completa richiede un Mac con **Apple Silicon** (M1 o successivo) e **macOS 14 Sonoma** o successivo, (la suite completa è collaudata e distribuita solo per Apple Silicon); sui Mac Intel si usa il client leggero `germano-client-2.00.pkg`.
2. **Installazione:** doppio clic sul pacchetto. Alla scelta della destinazione seleziona **Installa solo per me**: `Germano.app` va in `~/Applications` **senza password di amministratore**. Con «Installa per tutti gli utenti» va in `/Applications` e macOS chiede la password. Al termine Germano si apre da solo.
3. **Avvio:** apri **Germano** (`Germano.app`) da Launchpad o dalla cartella Applicazioni. Al primo avvio crea le cartelle di lavoro in `~/Documents/Germano AI` (in `~/Germano AI` se Documenti è sincronizzata con iCloud).
4. **Disinstallazione:** trascina `Germano.app` nel Cestino; le cartelle di lavoro restano dove sono.

Il pacchetto non è ancora firmato da Apple: se macOS ne blocca l'apertura, vai in **Impostazioni di Sistema > Privacy e sicurezza** e scegli **Apri comunque**.

### Linux (Ubuntu / Debian a 64 bit)
1. **Download:** scarica `germano-2.00.deb`, pensato per **Ubuntu 26.04 LTS** e adatto alle distribuzioni basate su Debian con glibc 2.34 o successiva (Ubuntu 22.04 o successive, Debian 12 o successive).
2. **Installazione:** doppio clic sul file (Centro app) oppure da terminale `sudo apt install ./germano-2.00.deb`. Come per ogni pacchetto di sistema viene chiesta la password di amministratore. Il programma va in `/opt/germano`, con la voce **Germano AI** nel menu delle applicazioni e il comando `germano-ai`; non servono altri pacchetti.
3. **Avvio:** dal menu delle applicazioni. Al primo avvio crea le cartelle di lavoro in `Documenti/Germano AI` (la cartella Documenti nella lingua del sistema).
4. **Disinstallazione:** `sudo apt remove germano-ai`; le cartelle di lavoro restano dove sono.

---

## Profili di Conformità (PA vs PD)

Germano AI è progettato per adattarsi sia ad ambienti altamente regolamentati che a professionisti privati tramite due profili specifici selezionabili in tempo reale dalla Dashboard:

### Germano PA (Pubblica Amministrazione)
- A norma **CAD** e **GDPR**.
- Nessuna possibilità per l'operatore di disabilitare filtri di sicurezza cruciali come l'OCR, la biometria facciale o le categorie di dati personali.
- Sicurezza assoluta "by design" per gestire dati ipersensibili dei cittadini.

### Germano PD (Pubblico Dominio)
- Totalmente sbloccato e personalizzabile in tempo reale (Hot-Reload senza riavvio del demone).
- Permette di bilanciare la soglia dei filtri IA, selezionare singolarmente le 18 categorie di dati e i 6 modelli IA (es. disattivare la scansione delle immagini) per ottimizzare i tempi di elaborazione.

---

## Architettura & Modalità Operative (Tri-Mode & Dual Mode)

Germano AI implementa un'architettura ibrida e modulare, configurabile al primo avvio e modificabile in qualsiasi momento nelle Impostazioni (con effetto immediato, senza riavvio):

### Le Tre Modalità Operative:
*   **Standalone (Predefinita e 100% Offline):** tutto viene eseguito in locale su questa macchina in modo ermeticamente isolato. Nessuna porta aperta verso la rete esterna e nessuna ricerca di client. I modelli IA locali sono caricati nella memoria del PC, il Vault delle chiavi resta su disco locale e nessun dato lascia la workstation.
*   **Server LAN (Inference Engine Condiviso):** Germano si mette in ascolto sulla rete locale (porta predefinita **8181**) e risponde al protocollo di rilevamento automatico broadcast UDP (porta **8182**). Offre il motore di inferenza locale, il Proxy AI e il **Remote Control** (da qualsiasi browser della rete, senza installare nulla) a tutte le postazioni e i dispositivi dell'ufficio o dello studio: accesso libero di base, oppure con **utente e password** se l'amministratore attiva la gestione utenti. Si avvia direttamente con `Germano.exe`.
*   **Client (Germano Client Leggero ~28 MB):** applicazione snella e portatile pensata per notebook o postazioni prive di GPU o con risorse limitate. All'avvio individua automaticamente il Germano Server in rete locale e gli delega il calcolo inferenziale dei modelli pesanti. **I documenti originali, i file anonimizzati e il Vault di de-anonimizzazione rimangono rigorosamente sul client**: se il server non è raggiungibile nessun dato lascia la postazione e i file restano in coda.
*   **Server + Client insieme:** la macchina principale condivide il calcolo con la LAN e contemporaneamente elabora la propria coda locale.

### Interfaccia: Chatbot e Agenti AI, più la sanitizzazione manuale
*   **Quattro schede in alto:** **Chatbot e Agenti AI** (predefinita), **Sanitizzazione Manuale & Vault**, **Impostazioni**, **Guida**. La stessa interfaccia è nel **Remote Control** (browser dei dispositivi della rete) e in **Germano Client**. Tema scuro (`#0b0f19`, `#0f172a`, `#1e293b`, accenti `#38bdf8` e `#818cf8`).
*   **Chatbot e Agenti AI:** conversazioni nella barra laterale (ricerca, rinomina, elimina, esporta in Markdown), istruzioni per l'assistente, risposte in streaming con Markdown, evidenziazione della sintassi e **Copia codice**, indicatori di tempo, token, dati oscurati e ripristinati, riquadro di scrittura che cresce con il testo (Invio / Maiusc+Invio), allegati con graffetta o trascinamento, indicatore di protezione e **selettore del modello in basso a destra**: rilevamento automatico ogni 12 secondi delle AI installate (Claude Code, Antigravity CLI, Ollama, LM Studio e Jan con ogni modello installato e, a servizio spento, con i modelli già scaricati sul disco, servizi via API come OpenAI, Anthropic, Meta Muse, Kimi, DeepSeek, Qwen e Qwen 4 Max, GLM 5.3 di Z.ai, Mistral, Grok, Perplexity, Gemini, OpenRouter e Groq); si scelgono solo quelle utilizzabili, le altre (Cursor, Antigravity Desktop, Windsurf, agenti che eseguirebbero comandi…) restano in grigio con il motivo e, quando si può, con il pulsante dell'**Assistente di configurazione** (Installa CLI, Configura, Avvia, Scarica modello, Recupera chiave).
*   **Glass Window (Ispezione Trasparente):** pannello in vetro smerigliato che mostra in tempo reale le cinque fasi di ogni richiesta (testo originale, filtro di privacy e corrispondenze del Vault, testo effettivo inviato, payload HTTP/CLI grezzo con le chiavi oscurate, stream della risposta prima del ripristino), con **Interrompi operazione** (chiude la connessione con il servizio o termina la CLI: «Operazione interrotta dall'utente tramite Glass Window: nessun dato ulteriore è stato trasmesso o ricevuto.»), revisione facoltativa prima dell'invio (**Invia ora**/ **Blocca invio**) e anteprima della protezione mentre scrivi.
*   **Sanitizzazione Manuale & Vault:** l'elaborazione massiva di lotti con i quattro riquadri `input`, `output`, `processed`, `failed` come in un file manager, statistiche in tempo reale (file/minuto, PII rimosse, CPU/RAM), motivi di scarto con **Rimetti in coda**, esportazione in CSV, sanitizzazione manuale di un testo e archivio delle corrispondenze (Vault).
*   **Interfaccia e Tooltips Bilingui al 100% (Italiano / Inglese):** rilevamento automatico della lingua (`it` -> italiano, altrimenti inglese), commutatore IT / EN nella barra superiore e suggerimenti contestuali al passaggio del mouse, disattivabili nelle Impostazioni.

---

## Remote Control: Germano da qualsiasi dispositivo della rete, senza installare nulla

Con la modalità **Server** attiva, da un PC Windows, Mac o Linux, da un tablet o da uno smartphone collegati alla stessa rete locale basta aprire il browser su **`http://<IP-del-server>:8181/`** (si apre il Remote Control, anche all'indirizzo `/remote`; gli indirizzi esatti sono nelle Impostazioni del server). Come il Remote Control di Google Antigravity, il lavoro resta sul server: il dispositivo è una finestra sicura, con **la stessa interfaccia della Dashboard** (Chatbot e Agenti AI, Sanitizzazione manuale, Impostazioni, Guida). Germano Client mostra la stessa pagina sui PC della rete.

- **Chatbot e Agenti AI con la Glass Window:** si sceglie in basso a destra una delle **AI del server, rilevate automaticamente** — le CLI condivise (eseguite dal server senza strumenti: gli agenti che eseguirebbero comandi o modificherebbero file sul server non vengono mai eseguiti per i client, e Antigravity CLI, che usa l'account Google di chi è davanti al server, resta solo per lui), i **servizi di AI via API** filtrati da Germano (Meta Muse con Muse Wonder e Muse Spark, Kimi, DeepSeek, Qwen anche con Qwen 4 Max, GLM 5.3 di Z.ai, Mistral, Grok, Perplexity, Google Gemini, OpenAI, Anthropic, OpenRouter, Groq) e i **modelli locali del server** (Ollama, LM Studio, Jan: nessun dato esce dalla rete locale). Prompt e fino a **12 allegati** vengono anonimizzati dal motore del server prima di uscire; la risposta torna in streaming con i dati originali **della sola richiesta**, e la Glass Window mostra anche da qui ogni passaggio con **Interrompi operazione**. Chiave API: quella dell'utente (resta sul dispositivo, il server non la salva) oppure quella del server, se l'amministratore condivide le AI di questo computer.
- **Sanitizzazione manuale:** file trascinati e restituiti anonimizzati nel loro formato, ripristino di un file restituito da un'AI, testo protetto da copiare in qualsiasi AI e ripristino della risposta, sempre con le corrispondenze conservate solo sul dispositivo.
- **Opzioni di elaborazione del client** (in Impostazioni): soglia di confidenza, modelli attivi, le 18 categorie di dati personali, mascheramento (etichette numerate `[PERSONA_1]` ripristinabili, etichette generiche `[PERSONA]` o oscuramento `████` irreversibili). Valgono solo per le richieste di quel dispositivo, mai per la configurazione del server. **Con il profilo PA (o `lock_settings`) sono disabilitate e in grigio** e il server respinge ogni modifica con `403 Forbidden` (Compliance Lock).
- **Collega gli strumenti del dispositivo:** gli indirizzi del Proxy da usare come Base URL: `/v1` (formato OpenAI), la radice (formato Anthropic) e `/p/<servizio>/v1` per Meta, Kimi, DeepSeek, Qwen, GLM (Z.ai), Mistral, Grok, Perplexity, Gemini, ecc.

**Gestione utenti (facoltativa).** Di base dalla rete si accede senza credenziali. Nella Dashboard del server, in Impostazioni › Modalità e rete › Accesso dalla rete, l'amministratore può creare uno o più utenti e attivare l'accesso con **utente e password**: vale per il Remote Control nel browser (schermata di accesso, cookie di sessione `HttpOnly`) e per Germano Client (`client login`). Le password sono salvate solo come impronta **PBKDF2-SHA256** (600.000 iterazioni, sale casuale); le sessioni durano 30 giorni dall'ultimo uso e si chiudono cambiando la password o eliminando l'utente; dopo 5 tentativi sbagliati l'indirizzo resta bloccato per 10 minuti. Dal computer del server (127.0.0.1) si amministra sempre senza credenziali.

**Sicurezza.** Dalla rete il ripristino dei dati riguarda soltanto le etichette della richiesta stessa: nessun dispositivo può farsi restituire i dati di altri documenti del Vault (nemmeno chiedendo a un'AI di «ripetere [PERSONA_1]»). Dashboard completa, impostazioni, Vault e file restano accessibili solo dal server. In rete locale il collegamento è HTTP, non cifrato: usa Germano su reti fidate.

---

## Funzionalità Principali

*   **100% Offline & pronto su un sistema appena installato:** ogni installer include il proprio Python 3.11 con tutte le librerie (su Windows anche le librerie Microsoft Visual C++ x64, accanto all'interprete: nessun ridistribuibile da installare), l'interfaccia Web priva di CDN esterni e **11 modelli IA locali pre-installati in 3 ensemble ONNX**.
*   **Impostazioni in un solo posto:** **Modalità e rete** (Standalone, Server, Client, accesso dalla rete, gestione utenti), **Protezione e modelli** (profilo, sensibilità, **19 categorie** incluse le **categorie personalizzate zero-shot** e i motori di analisi locali: Nomi, Professioni/Titoli, Indirizzi, Catasto, Codici Fiscali/P.IVA, Email/PEC, Telefoni, IBAN/Conti, Importi/Finanza, Date, Aziende/Enti, Targhe/Documenti, Dati Sanitari (Art. 9 GDPR), Farmaci/Terapie, Dati Giudiziari (Art. 10 GDPR), Stato Civile, Password/Segreti, URL/IP e Categorie Personalizzate `[DATO_PERSONALIZZATO]`), **AI, chiavi e Chatbot** (AI rilevate, chiavi e Assistente di configurazione), **Proxy e API** (indirizzi del Proxy, configurazione per ogni strumento, servizi di destinazione, esempi REST), **Integrazioni MCP e UTCP** (indirizzi MCP, UTCP e OpenAPI, collegamento con 1 clic ai client, prova del flusso Ingresso → Uscita, token per la rete), **Sistema e registro** (scelta motore OCR e motore Audio), **Aggiornamenti** (come la pagina «Informazioni» di Google Chrome) e **Informazioni**.
*   **Guida Completa & Documentazione Offline:** scheda *"Guida"* integrata nella Dashboard (disponibile su `/guide` e come file autonomo `GUIDA_OFFLINE.html`), bilingue (italiano e inglese commutabile all'istante), con spiegazioni a prova di errore, guida alle 5 cartelle, specifiche REST API e setup passo-passo per Google Antigravity (anche Antigravity CLI con lo stesso account), OpenAI Codex, Cursor e Claude Code.
*   **De-Anonimizzazione Automatica tramite Proxy API e Cartelle Interne:** Con l'interruttore *"Ripristino automatico dei dati originali"* attivo (predefinito), Germano memorizza nel Vault locale (`extracted/deanonymize_vault.db`, con la copia portabile `deanonymize_vault.json`) i dati associati a `[PERSONA_1]`, `[INDIRIZZO_1]`, ecc. Nelle integrazioni via Proxy API locale (`/v1/chat/completions`, `/v1/responses`, `/v1/messages` per **Claude Code, Codex, OpenCode, Aider** e gli altri strumenti che accettano un indirizzo del servizio) e nella cartella interna `input/`, le risposte e i file restituiti dall'AI vengono rimessi in chiaro con tutti i dati veri in modo **completamente automatico** (senza mai controllare cartelle esterne al programma).
*   **11 Modelli di Intelligenza Artificiale 100% Offline Integrati in 3 Ensemble ONNX (`models/`):**
    1. **Velvet Privacy Filter 1.5B (ONNX Q4 ufficiale, ~645 MB RAM):** Modello linguistico contestuale multilingue per dati personali (OpenAI Privacy Filter, Apache-2.0).
    2. **Italian NER XXL v2 (ONNX, 58 classi):** Modello specializzato nel dominio legale, sanitario, bancario, catastale e burocratico italiano.
    3. **GLiNER2-PII (ONNX quantizzato, 31+ classi + zero-shot):** Completa l'ensemble a 3 modelli sul testo in parallelo e abilita le **categorie personalizzate zero-shot** (`custom_pii_labels` → `[DATO_PERSONALIZZATO]`).
    4. **PP-OCRv5 Mobile Latin + PP-OCRv6 small (ONNX), con verifica dei codici (PP-OCRv6 medium):** Ensemble OCR parallelo su PDF scansionati e foto; le righe con codici fiscali, IBAN e targhe vengono rilette.
    5. **YuNet Face Detector (OpenCV 5 DNN):** Oscuramento biometrico dei volti e fototessere (`[VOLTO]`).
    6. **Conditional-DETR-50 + RF-DETR (firme):** due rilevatori ONNX in unione. Rilevamento visivo e oscuramento delle firme autografe manoscritte (`[FIRMA]`).
    7. **YOLOv9 s-608 + t-384 (targhe, MIT):** due rilevatori ONNX in unione. Rilevamento visivo e oscuramento delle targhe di veicoli nelle foto (`[TARGA]`).
    8. **NVIDIA Parakeet TDT 0.6B v3 (ONNX INT8, 25 lingue europee) + Whisper Small INT8 (CTranslate2, 99 lingue):** Ensemble audio offline con fusione per segmento e cross-redazione fuzzy dei PII parlati (selezionabile anche il solo Parakeet 5× più veloce).
    9. **Qwen3.5-0.8B (GGUF Q6_K, 639 MB, eseguito da llama.cpp b12780) - Sistema 2:** decide nel contesto i casi dubbi del riconoscimento: lascia in chiaro un dubbio solo se è sicuro che non sia un dato personale, altrimenti resta oscurato.
*   **Gestione Multi-Formato Avanzata con Preservazione Formattazione:**
    *   **PDF & Portfolio PDF:** Censura a livello di carattere, OCR e *censura visiva* sulle scansioni (anche miste con timbro digitale), campi modulo, commenti, segnalibri, metadati e anonimizzazione ricorsiva degli allegati incorporati. Firme digitali PAdES rimosse per evitare inconsistenze.
    *    **Immagini (`PNG`, `JPG`, `JPEG`, `BMP`, `TIFF`, `WEBP`, `GIF`):** OCR locale e oscuramento biometrico di volti, firme e targhe con formato e risoluzione originali; metadati EXIF/GPS rimossi.
    *    **Word (`DOCX`, `DOCM`, `DOC`, `RTF`) & OpenDocument (`ODT`, `ODS`, `ODP`):** Anonimizza e de-anonimizza testi, tabelle, intestazioni, piè di pagina, note, caselle di testo, commenti, note del relatore e oggetti incorporati senza alterare la formattazione, font, grassetti o immagini. `DOC`/`PPT` richiedono Microsoft Office o LibreOffice (salvo che siano RTF/DOCX/HTML rinominati).
    *    **Fogli di Calcolo & Presentazioni (`XLSX`, `XLSM`, `XLS`, `CSV`, `TSV`, `PPTX`, `PPT`):** Oscura e ripristina i dati in celle, nomi dei fogli, grafici, slide, note del relatore e commenti, preservando formule e Macro VBA.
    *   **Audio e Trascrizione Vocale Offline (`MP3`, `WAV`, `M4A`, `OGG`, `FLAC`, `OPUS`, `AAC`, `WMA`, `AMR`, `AIFF`):** Trascrizione automatica 100% in locale tramite modello integrato **Whisper Small INT8** (240 MB), bonifica dei metadati ID3/Vorbis/MP4 ed esportazione della trascrizione anonimizzata `<nome>.trascrizione.txt` con marcatura oraria `[hh:mm:ss]`.
    *   **Web, Dati, Email & Archivi Compressi (`HTML`, `XML`/FatturaPA, `JSON`, `EML`, `P7M`, `ZIP`, `7Z`, `RAR`, `TAR`, `GZ`, `BZ2`, `XZ`):** Elaborazione DOM/MIME nativa, allegati email, file firmati `.p7m` e decompressione sicura ricorsiva multi-formato (con **7-Zip** integrato e protezione anti Path-Traversal / anti Zip-Bomb fino a 4 GB) con ricostruzione dell'albero di cartelle.
*   **Affidabilità e Concorrenza:** motore in parallelo con un lock per modello e corsia preferenziale per le richieste interattive, Vault su SQLite in modalità WAL protetto da accessi concorrenti, elaborazione dei file solo a copia completata per evitare letture parziali, chiusura pulita del motore al termine della sessione.

**Requisiti:** Windows 10/11 o Windows Server 2019 o successivo a 64 bit (anche in macchina virtuale), macOS 14 o successivo su Apple Silicon, oppure Linux Ubuntu/Debian a 64 bit; 8 GB di RAM (16 GB consigliati), almeno 4 processori o vCPU e circa 6 GB di spazio libero (più lo spazio dei documenti); nessuna GPU necessaria. Su Windows l'installer della suite chiede i permessi di amministratore appena si apre (regola del firewall per l'accesso dalla rete locale; il client non li chiede); su macOS («Installa solo per me») non servono; su Linux, come per ogni pacchetto .deb, serve la password di amministratore.

## Integrazione REST API

Germano AI non è solo una Dashboard. Integra il motore di anonimizzazione direttamente nei tuoi flussi documentali (CRM, ERP, Protocollo Informatico) tramite le veloci **API locali sincrone**.

### Endpoint di Anonimizzazione File
```http
POST http://127.0.0.1:8181/api/v1/anonymize
```
Restituisce direttamente il flusso binario del file "pulito". Consulta la **[Documentazione Ufficiale](https://germano.ai/guide.html)** sul nostro sito per esempi di utilizzo.

### Endpoint di Anonimizzazione Testo
```http
POST http://127.0.0.1:8181/api/v1/anonymize_text
```
Riceve un JSON con il campo `{"text": "..."}` e restituisce il testo anonimizzato insieme alla mappa dettagliata delle entità estratte.

### Server MCP, UTCP e API per i flussi di lavoro (dalla 0.95)
```http
POST http://127.0.0.1:8181/mcp                     # Server MCP (Streamable HTTP; SSE su /mcp/sse; stdio: server.py --mcp-stdio)
GET  http://127.0.0.1:8181/utcp                    # manuale UTCP 1.0 (anche /.well-known/utcp.json)
GET  http://127.0.0.1:8181/openapi.json            # OpenAPI 3.1
POST http://127.0.0.1:8181/api/v1/anonymize-text   # e anonymize-file, inspect-entities, leak-check,
                                                   # deanonymize-text, deanonymize-file, workflow-roundtrip
```
Gli stessi 8 strumenti in MCP, UTCP, OpenAPI e REST: in ingresso anonimizzano, ispezionano e controllano le fughe, in uscita ripristinano i dati originali solo per le etichette presenti. Da questo computer non serve alcuna chiave; dalla rete (modalità Server) serve `Authorization: Bearer <token>` con il token di *Impostazioni › Integrazioni MCP e UTCP*. Esempi JSON-RPC, curl, n8n e Python nella Guida, capitolo 12.

---

## Integrazione AI Multipiattaforma: API Proxy Locale

L'anonimizzazione dei dati non è più limitata ai file! Germano AI include un **API Proxy Locale** universale (compatibile con il formato OpenAI) capace di fare da "scudo" totale tra gli strumenti che permettono di cambiare l'indirizzo del servizio (Claude Code, Codex, Aider, Qwen Code, OpenCode, Continue, gli SDK) e l'Intelligenza Artificiale.

### Come funziona lo "Scudo Privacy" Totale
Normalmente, l'IDE invia tutto quello che scrivi nel prompt (o che trascini nella chat) direttamente ai server online.
Configurando il tuo editor per puntare a Germano AI, il flusso cambia completamente:

1. **Intercettazione**: Quando chiedi all'IA qualcosa o alleghi un file, l'IDE invia la richiesta a Germano AI (che gira offline sul tuo PC alla porta 8181).
2. **Censura al Volo**: Germano intercetta la richiesta, estrae i tuoi prompt testuali, li passa al volo al filtro privacy locale, e sostituisce i dati sensibili con etichette indicizzate (es. `[PERSONA_1]`).
3. **Mappatura Tracciabile**: La mappa esatta delle parole sostituite viene salvata in un registro giornaliero (`extracted/proxy_sessions/AAAA-MM-GG.jsonl`), per permetterti di ricollegare facilmente le etichette dell'AI ai dati reali.
4. **Inoltro Sicuro**: Germano inoltra la richiesta "purificata" al vero fornitore LLM (es. OpenAI). Quando l'AI risponderà, utilizzerà a sua volta i tag anonimizzati (es. "Il contratto è intestato a [PERSONA_1]").

L'Intelligenza Artificiale non entrerà **mai** in contatto con i tuoi dati originali, permettendoti di usare prompt estremamente specifici senza violare il GDPR!

### Come Attivarlo (Impostazione Manuale Richiesta)

In **Impostazioni › Proxy e API** la Dashboard mostra gli indirizzi da copiare e, strumento per strumento, dove impostarli (o perché uno strumento non si può proteggere).

1. Avvia Germano AI (collegamento sul Desktop o menu Start su Windows, Launchpad su macOS, menu delle applicazioni su Linux).
2. Configura lo strumento perché usi Germano come indirizzo base del servizio:
   - **Claude Code**: prima di avviarlo imposta `ANTHROPIC_BASE_URL=http://127.0.0.1:8181` (in PowerShell: `$env:ANTHROPIC_BASE_URL = "http://127.0.0.1:8181"`).
   - **OpenAI Codex CLI**: imposta `OPENAI_BASE_URL=http://127.0.0.1:8181/v1`.
   - **Aider, Qwen Code, OpenCode, Continue, SDK OpenAI e Anthropic**: indica come Base URL `http://127.0.0.1:8181/v1` (formato OpenAI) oppure `http://127.0.0.1:8181` (formato Anthropic).
   - **Cursor, Google Antigravity, Windsurf, Claude Desktop**: **non sono proteggibili** con il Proxy (costruiscono i prompt sui propri server o non accettano un indirizzo locale): per lavorare protetto usa **Chatbot e Agenti AI** di Germano. Per Antigravity, dalla 0.91 l'Assistente di configurazione installa **Antigravity CLI**, che in Chatbot e Agenti AI usa lo stesso account di Antigravity Desktop. Dalla 0.95 questi strumenti possono usare Germano come **server MCP** (vedi *Server MCP, UTCP e API per i flussi di lavoro*): la loro chat non diventa protetta, ma l'agente può anonimizzare i documenti prima di leggerli, controllare ciò che invia e scrivere su file i risultati ripristinati.
3. Assicurati di inserire la tua vera API Key (OpenAI o Anthropic) nello strumento. Lo strumento la invierà a Germano AI, che la utilizzerà localmente **esclusivamente** per inoltrare la richiesta al servizio dopo aver concluso l'anonimizzazione dei prompt e dei file.

### "Fail-Safe Privacy" (Hard Block Attivo)
Il nostro Proxy API è progettato con una tolleranza zero per gli errori (Hard Block). 
Se per qualsiasi motivo (es. demone IA spento, formato illeggibile, o file immagine corrotto) il filtro privacy fallisce la scansione, **il Proxy non invierà i tuoi dati originali all'LLM**. La richiesta verrà istantaneamente distrutta e riceverai un messaggio di errore all'interno del tuo editor. Questo garantisce che in nessun caso i tuoi dati in chiaro possano fuggire verso Internet a causa di un malfunzionamento software. Dalla 0.90 vengono anonimizzati anche gli argomenti degli strumenti degli agenti (`tool_use.input`, `function.arguments`, `functionCall.args`) e un controllo finale blocca la richiesta (errore `422`, nulla viene inviato) se un dato rilevato è rimasto in un campo che Germano non può anonimizzare.

---

## Aggiornamenti silenziosi, come Google Chrome

Di default Germano si aggiorna da solo **in silenzio**, senza finestre né avvisi che interrompono il lavoro e senza rinunciare al funzionamento offline:

1. **Solo se il sistema segnala che il PC è connesso a Internet** (circa 20 secondi dopo l'avvio e poi ogni 6 ore), Germano consulta direttamente `https://download.germano.ai/version.json` (l'unica fonte degli aggiornamenti). Su un PC scollegato non avviene alcun tentativo di connessione.
2. Se c'è una versione più recente, l'installer ufficiale (`germano-<versione>.exe`) viene scaricato **in background a bassa priorità** nella cartella tecnica dell'utente (`%LOCALAPPDATA%\Germano AI\update`), controllandone dimensione e struttura (i file di `download.germano.ai` sono considerati attendibili: nessuna verifica manuale).
3. Su Windows l'installer prepara subito la nuova versione, in silenzio e a bassa priorità, in una cartella accanto a quella del programma (`Germano AI.nuovo`), mentre Germano resta aperto e la versione in uso non viene toccata.
4. Al **successivo avvio** la nuova versione prende il posto della vecchia in pochi secondi e Germano si apre già aggiornato. Chi vuole applicarla subito trova soltanto un discreto **«Riavvia per aggiornare»** in alto. Cartelle di lavoro in `Documenti\Germano AI`, Vault (`extracted\deanonymize_vault.db` e la copia `deanonymize_vault.json`) e preferenze `config.json` restano intatti; se qualcosa non va, resta la versione in uso.

In **Impostazioni › Aggiornamenti**, come nella pagina «Informazioni» di Chrome, si vede lo stato: «Germano AI è aggiornato (v2.00)» con l'ora dell'ultimo controllo, «Download dell'aggiornamento in background…» con la barra di avanzamento, «Riavvia Germano per applicare l'aggiornamento». Su macOS e Linux il pacchetto `.pkg` / `.deb` si scarica allo stesso modo e si apre con il programma di installazione del sistema quando lo decidi tu. Germano Client si aggiorna nello stesso modo.

Opzioni (in Impostazioni o in `config.json`): `"auto_update": false` si limita a segnalare la nuova versione, `"check_updates": false` disattiva il controllo. Durante il controllo non viene inviato alcun dato dei documenti né dei testi.

---

## Struttura Cartelle di Lavoro

Per garantire la massima sicurezza, evitare conflitti di permessi amministrativi (UAC) e prevenire sincronizzazioni cloud involontarie dei dati non cifrati, le cartelle operative di Germano risiedono nella cartella personale dell'utente (`Documenti\Germano AI` su Windows, `~/Documents/Germano AI` su macOS e Linux):

- `Documenti\Germano AI\input`: Trascina qui i file da elaborare.
- `Documenti\Germano AI\output`: I file anonimizzati, con formato e layout originale intatti.
- `Documenti\Germano AI\processed`: File originali archiviati a fine lavoro.
- `Documenti\Germano AI\failed`: Documenti corrotti, bloccati o non conformi (visibili nella scheda *Non riusciti* con il motivo).
- `Documenti\Germano AI\extracted`: Report JSON con i log di audit GDPR di cosa è stato anonimizzato e il **Vault**, la tabella che associa le etichette (`[PERSONA_1]`...) ai dati originali e permette di ripristinarli: dalla 0.90 è un database SQLite (`deanonymize_vault.db`) con la copia portabile `deanonymize_vault.json` nel formato di sempre. Il Vault è locale e **non cifrato**: proteggilo come i documenti originali (resta su questo computer e non viene mai inviato a nessun servizio).


---

## Guida per Sviluppatori: Esecuzione dai Sorgenti GitHub

Questo repository GitHub contiene **esclusivamente il codice sorgente pulito** dell'applicazione e gli asset grafici. Per mantenere il repository leggero (< 30 MB) e veloce da clonare, i modelli neurali e i runtime binari **non sono inclusi nei commit di GitHub**.

### Cosa scaricare prima di avviare il codice in locale:

1. **Modelli di Intelligenza Artificiale (`models/`):**
   - Germano richiede gli 11 modelli IA locali (ensemble testo Privacy Filter Q4 + Italian NER + GLiNER2-PII, ensemble OCR PP-OCRv5 + PP-OCRv6, biometria facciale YuNet, rilevamento targhe e firme, ensemble audio Parakeet TDT v3 + Whisper e Qwen3.5 per il Sistema 2).
   -  **[Scarica il pacchetto completo dei Modelli](https://download.germano.ai/)** ed estrailo nella cartella `models/` della piattaforma scelta (es. `windows/germano/models/` o `linux/germano/models/`).
   - *In alternativa:* puoi estrarre la cartella `models/` direttamente da qualsiasi installer ufficiale scaricato da [download.germano.ai](https://download.germano.ai).

2. **Dipendenze e Runtime di Sistema:**
   - **Windows:** Richiede Python 3.11+ a 64 bit e le librerie runtime **[Microsoft Visual C++ Redistributable 64-bit](https://aka.ms/vs/17/release/vc_redist.x64.exe)** (`vc_redist.x64.exe`).
   - **Linux:** Richiede Python 3.11+ (`sudo apt install python3 python3-pip python3-venv`).
   - **macOS:** Richiede Python 3.11+ (Apple Silicon o Intel).

### Come avviare l'ambiente di sviluppo in 4 passi:

```bash
# 1. Clona il repository ed entra nella cartella della piattaforma desiderata
git clone https://github.com/germano-ai/germano-ai-standalone.git
cd germano-ai-standalone/windows/germano  # oppure linux/germano o macos/germano

# 2. Crea e attiva un ambiente virtuale (consigliato)
python -m venv venv
# Su Windows:
venv\Scripts\activate
# Su Linux/macOS:
source venv/bin/activate

# 3. Installa le dipendenze Python
pip install -r requirements.txt

# 4. Posiziona la cartella 'models/' scaricata nella directory corrente e avvia:
python server.py
```
Per avviare invece la versione client leggera:
```bash
cd germano-ai-standalone/windows/germano-client
pip install -r requirements.txt
python client.py
```

### Costruire gli installer

Ogni release ha la stessa struttura: `sorgenti/{windows,linux,macos}/{germano,germano-client}` (il contenuto di questo repository), `modelli/` (gli 11 modelli locali), `dipendenze/{windows,linux,macos}` (Python e librerie per ogni sistema, llama.cpp, 7-Zip) e `releases/`. Gli script di `windows/germano/build/` si eseguono su Windows con il Python del runtime, con `-B` (nessuna cache nei sorgenti), e producono i sei pacchetti autosufficienti:

```bash
python -B build/coerenza_sorgenti.py                    # sorgenti Linux e macOS identici a quelli Windows nei file comuni
python -B build/costruisci_installer_windows.py tutti   # releases/windows/germano-2.00.exe e germano-client-2.00.exe
python -B build/costruisci_deb.py tutti                 # releases/linux/germano-2.00.deb e germano-client-2.00.deb
python -B build/costruisci_pkg.py tutti                 # releases/macos/germano-2.00.pkg e germano-client-2.00.pkg
python -B build/crea_version_json.py                    # releases/version.json: dimensioni e SHA-256 lette dai file
```

I costruttori `.deb` e `.pkg` si fermano se gli alberi Linux o macOS non sono allineati ai sorgenti Windows (il riferimento); l'installer Windows della suite deve restare sotto i 4 GB, il limite degli eseguibili di Windows, e il costruttore lo controlla. `version.json` si pubblica su download.germano.ai per ultimo, dopo i sei pacchetti.

## Licenza e Contribuzione
Questo progetto è orgogliosamente distribuito sotto licenza **GNU GPL v3**. Puoi usarlo gratuitamente anche per scopi commerciali, a patto di mantenere Open Source le tue eventuali modifiche. 
Sei uno sviluppatore? Apri una Pull Request! Vogliamo che la privacy sia un diritto accessibile a tutti.

## Contatti
Hai bisogno di supporto Enterprise, integrazioni personalizzate o assistenza?
- **Sito Web**: [germano.ai](https://germano.ai)
- **Sviluppato da**: [Yes Consulting](https://www.yesc.it/)
- **Email**: [info@germano.ai](mailto:info@germano.ai)
