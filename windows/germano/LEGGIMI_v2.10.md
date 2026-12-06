# Germano AI 2.10 — Suite completa per Windows

## Installazione
Scarica **`germano-2.10.exe`** da https://download.germano.ai/ e fai doppio clic: è un solo file con tutto il
necessario (programma, Python 3.11 con le librerie e le DLL di Microsoft Visual C++, gli 11 modelli IA locali, tutti in ONNX Runtime, e il Sistema 2) e non scarica nulla. **Non chiede i permessi di amministratore**: dalla 2.00 l'installer non tocca il firewall. Le due regole che servono alla modalità Server (porta della Dashboard in TCP e porta del rilevamento in UDP, solo reti private e di dominio) le crea Germano quando accendi quella modalità: in quel momento Windows chiede i permessi per il solo `netsh`. Si installa per
l'utente corrente in `%LOCALAPPDATA%\Programs\Germano AI` e crea i collegamenti sul Desktop e nel menu Start, la voce in
Impostazioni › App e le cartelle di lavoro in `Documenti\Germano AI`; alla fine la finestra dell'installer si chiude e
**Germano si apre da solo**, senza pagine di istruzioni. L'installer non ha ancora una firma digitale: se compare
«Windows ha protetto il PC» scegli **Ulteriori informazioni › Esegui comunque**.

## Come si usa (plug & play)
Apri **Germano AI** dal Desktop o dal menu Start: è l'**unico** programma (`Germano.exe`). Si apre una **finestra
applicativa dedicata** (niente finestra nera del terminale, niente browser con barra degli indirizzi o schede) con
quattro schede in alto:

- **Chatbot e Agenti AI** (predefinita): scrivi alla tua AI come in un assistente moderno e scegli il modello **in basso a
  destra** (solo le AI rilevate: Claude Code, Antigravity CLI, i modelli di Ollama, LM Studio e Jan, i servizi via API con
  una chiave; le altre restano in grigio con il motivo e, accanto, il pulsante dell'Assistente di configurazione). Germano oscura i dati personali prima dell'invio e li rimette nella
  risposta. Il pulsante **Glass Window** mostra in tempo reale tutto ciò che viene comunicato al modello (testo
  originale, dati oscurati, decisioni del Sistema 2, testo inviato, payload grezzo, risposta grezza) e **Interrompi
  operazione** ferma tutto;
- **Sanitizzazione Manuale & Vault**: quattro riquadri (`input`, `output`, `processed`, `failed`) mostrano, come un
  file manager, i file che entrano, vengono elaborati e si spostano, in tempo reale; per anonimizzare dei documenti
  trascinali sul riquadro **input**. Qui ci sono anche la sanitizzazione manuale di un testo e il Vault;
- **Impostazioni**: modalità e rete, protezione e modelli, AI e chiavi (con l'Assistente di configurazione), Proxy e
  API, integrazioni MCP e UTCP, sistema, aggiornamenti;
- **Guida**: il manuale completo, anche senza Internet.

Modalità operative (si scelgono e si cambiano in qualsiasi momento in Impostazioni › Modalità e rete):

- **Standalone** (predefinita): tutto offline su questo computer;
- **Server LAN**: offre motore, Proxy, AI condivise e il **Remote Control** (da qualsiasi browser della rete:
  `http://<IP-del-server>:8181/`, senza installare nulla, con la stessa interfaccia: Chatbot e Agenti AI con Glass
  Window e sanitizzazione manuale) agli altri PC e dispositivi dell'ufficio; accesso libero di base, oppure con utente e
  password (Impostazioni › Modalità e rete › Accesso dalla rete › Gestione utenti);
- **Client**: affida il calcolo a un Germano Server della rete (Vault e file restano qui); fino a tre file della
  cartella `input` vengono elaborati insieme e il server viene messo alla prova con dati finti all'aggancio e ogni 10
  minuti: se non riconosce i dati, non viene usato.

Per chiudere **tutto** basta la **X rossa**: si fermano anche il server Flask e il motore IA, senza lasciare processi in
memoria.

## Novità della 2.10: Assistente interattivo «Occhialoni» e Knowledge Base integrata
- **Assistente contestuale «Occhialoni»:** si attiva automaticamente, propone domande adatte alla scheda aperta e, cliccando **«Mostrami come farlo»**, salta a destra e a sinistra vicino ai pulsanti veri spiegando cosa premere (10 percorsi guidati). Ha sempre la **×** visibile per chiuderlo, si disattiva dalle Impostazioni (`enable_assistant`) e offre in ogni fumetto il link diretto alla Knowledge Base interna.
- **Knowledge Base offline e online riorganizzata (14 capitoli in 5 aree):** integrata nativamente nella grafica dell'app (senza navbar esterna nella Dashboard e nel Remote Control), con riquadri «In sintesi», esempi e FAQ collassabili, bottoni «Copia», **ricerca istantanea offline** (`/` o `Ctrl+K`) e **8 filtri rapidi per area**.

## Novità della 1.10: motore di anonimizzazione potenziato con 3 ensemble ONNX + categorie zero-shot
- **Testo: Ensemble a 3 modelli ONNX in parallelo + categorie personalizzate zero-shot:** *Privacy Filter 1.5B* passa al
  formato ufficiale **ONNX Q4** (~645 MB di RAM invece di 5,3 GB, avvio in ~10 s) e lavora in parallelo senza GIL con
  *Italian NER XXL* ONNX e il nuovo **GLiNER2-PII ONNX** (31+ classi multilingua), portando il rilevamento fino al 99%
  anche sui testi difficili e sbloccando le **categorie personalizzate zero-shot** (`custom_pii_labels` →
  `[DATO_PERSONALIZZATO_N]`, mai rilasciate dal Sistema 2, ripristinate dal Vault).
- **OCR Ensemble (RapidOCR PP-OCRv5 + EasyOCR):** il nuovo *RapidOCR PP-OCRv5 Mobile Latin* (ONNX, 13 MB) gira in
  parallelo con *EasyOCR* fondendo tutti i riquadri rilevati (fino al 100% dei PII su scansioni, fax e foto storte); in
  *Impostazioni › Sistema e registro* è selezionabile anche il solo *RapidOCR* (4,5× più veloce) o il solo *EasyOCR*.
- **Audio Ensemble (NVIDIA Parakeet TDT 0.6B v3 + Whisper Small):** il nuovo *Parakeet TDT v3* (ONNX INT8, 25 lingue
  europee) affianca *Whisper Small* con fusione per segmento e cross-redazione fuzzy dei dati personali parlati (nomi,
  telefoni, P.IVA) anche in telefonate rumorose; selezionabile anche il solo *Parakeet* (5× più veloce) o il solo
  *Whisper* (99 lingue).

## Novità della 1.00: dock rapido modello ed effort + menu unificato per ogni sistema
Nella barra del compositore in basso a destra puoi cambiare **modello** ed **effort** direttamente in un clic
senza aprire il menu. Aprendo il menu unificato vedi subito insieme tutti i sistemi disponibili (es. Antigravity
CLI e Claude Code), ciascuno con i propri selettori immediati di modello, effort e il pulsante *Parametri* per
espandere inline le opzioni avanzate in modo del tutto indipendente per ogni sistema.

## Novità della 0.99: parametri specifici per ogni modello scelto
Il selettore **Parametri** ora si adatta in tempo reale al **singolo modello selezionato** (salvando le scelte
separatamente per ogni modello): su Antigravity CLI i modelli di `agy models` sono raggruppati per modello base
con i soli livelli `--effort` reali (es. `xhigh` su Neon/Hydrogen, `high` su Flash/Claude 5.5, nessuno su
Orchestrator e GPT-OSS 120B, senza conflitti CLI e con YOLO `always-proceed` corretto); su Claude Code e tutti i
19 servizi API/locali compaiono solo i parametri validi per quel modello (es. `temperature`/`top_p` condizionali su
`gpt-5.4` e `claude-4-6`, nascosti su `o3`/`deepseek-reasoner`/`claude-5.5`; niente `effort` su `gpt-4o`,
`claude-haiku-4-5`, `deepseek-chat`, `llama3.2`).

## Novità della 0.98: selettore AI pulito e tendina completa dei modelli
Aprendo il menu dei modelli in basso a destra vedi subito **solo le AI rilevate e pronte all'uso**; tutti gli altri
servizi non avviati o senza chiave sono raccolti nella riga espandibile **› Altri modelli e servizi** (chiusa di
default, si espande con un clic sulla freccina o digitando nella ricerca). La scelta del modello usa ora una vera
tendina `<select>` che mostra sempre **tutte** le opzioni con nome leggibile e ID (inclusi tutti i modelli rilevati
di Antigravity CLI, più *Predefinito (auto)* e *Altro modello…*).

## Novità della 0.97: sforzo di ragionamento per Qwen e per tutti i modelli
Nel pulsante **Parametri** accanto al selettore del modello, lo **Sforzo di ragionamento** (`reasoning_effort`:
`none`, `low`, `medium`, `high`, `xhigh`, `max`) è ora disponibile su **tutti i 19 servizi API cloud e locali**
(Qwen, Qwen Token Plan / Qwen4-Max, Qwen Coding Plan, GLM, OpenAI, Anthropic via `output_config.effort`, Gemini,
DeepSeek, Grok, Kimi, OpenRouter, Mistral, Meta, Perplexity, Groq, Ollama, LM Studio, Jan), oltre a Claude Code e
Antigravity CLI. Di default ogni modello parte con sforzo massimo (`max` su Claude Code, Antigravity CLI e Anthropic; `xhigh` su
Qwen e sugli altri servizi) e, su questo computer, Claude Code e Antigravity CLI partono in modalità YOLO
(`--dangerously-skip-permissions`, sempre disattivabile nel selettore e sempre bloccata 403 dalla rete).
Se un modello non accetta un livello alto, Germano scala automaticamente al livello inferiore ammesso oppure
omette il campo opzionale senza interrompere la chat.

## Novità della 0.96: selettore dei parametri per ogni AI
Accanto al selettore del modello in basso a destra nella chat compare il pulsante **Parametri**, che si adatta
all'AI scelta: per **Claude Code** modelli rapidi, sforzo di ragionamento (`--effort`: `low`…`max`), modalità
permessi, *Salta i permessi* (`--dangerously-skip-permissions`, solo su questo computer), strumenti CLI, turni
massimi e modello di riserva; per **Antigravity CLI** `--effort`; per servizi API e modelli locali `temperature`,
`max_tokens`, `top_p`, `reasoning_effort`, `thinking`/budget (Anthropic) ed `enable_thinking` (Qwen/GLM). Le scelte
si salvano per destinazione e compaiono sempre nella Glass Window; dalla rete le opzioni locali sono bloccate (403).
La Guida è stata riorganizzata nei 15 capitoli senza premesse superflue in cima.

## Novità della 0.95: Server MCP e UTCP (Germano nei flussi di lavoro)
Claude Desktop, Claude Code, Google Antigravity, Cursor, Windsurf, VS Code, Gemini CLI, n8n, agenti e script usano
Germano come strumento: **in ingresso** anonimizza testi e documenti, ispeziona i dati personali e blocca le fughe;
**in uscita** ripristina i dati originali nelle risposte.

- **Server MCP**: `http://127.0.0.1:8181/mcp` (Streamable HTTP), `/mcp/sse` (n8n e client meno recenti) e stdio
  (`runtime\python.exe -B server.py --mcp-stdio`, che si collega al Germano aperto o lavora da solo);
- **UTCP** su `/utcp` e `/.well-known/utcp.json`, **OpenAPI** su `/openapi.json`, API REST `/api/v1/anonymize-text`,
  `/api/v1/leak-check`, `/api/v1/deanonymize-text` e le altre: gli stessi 8 strumenti ovunque;
- **Impostazioni › Integrazioni MCP e UTCP**: indirizzi da copiare, **Collega con 1 clic** ai client trovati sul PC
  (con copia di sicurezza del loro file di configurazione), prova del flusso Ingresso → Uscita, token per la rete;
- **sicurezza**: motore non pronto = richiesta bloccata, Vault mai elencato, ripristino solo delle etichette
  presenti; dalla rete solo con il token delle integrazioni e solo per i dati della propria anonimizzazione.
  Manuale completo nella Guida, capitolo 12.

## Novità della 0.91: assistente di configurazione delle AI
Accanto a ogni AI (selettore in basso a destra, Impostazioni › AI, chiavi e Chatbot) un pulsante dice che cosa manca e
lo fa con un clic:

- **Google Antigravity CLI (`agy`)**: «Installa CLI» scarica la CLI ufficiale di Google (impronta SHA-512, firma
  «Google LLC») e la CLI usa da sola l'account già collegato in Antigravity Desktop (Gestore credenziali di Windows:
  Germano non legge né copia i token). In Chatbot e Agenti AI riceve solo il testo già protetto, gira senza strumenti
  e la Glass Window dichiara che le sue istruzioni interne vanno a Google senza passare dal Proxy; con la CLI
  installata e la Dashboard aperta, Germano verifica circa ogni 10 minuti l'accesso e i modelli (`agy models`, verso
  Google, senza testi);
- **Qwen 4 Max e GLM 5.3**: servizi Qwen Token Plan (`qwen4-max-preview`), Qwen Coding Plan, GLM (Z.ai) e GLM Coding
  Plan (`glm-5.3`); «Recupera configurazione» collega senza copiarle le chiavi già impostate in altri strumenti;
- **modelli locali**: Ollama, LM Studio e Jan mostrano i modelli già scaricati anche a servizio spento, con «Installa
  Ollama», «Avvia» e «Scarica modello consigliato»;
- **sicurezza**: l'assistente funziona solo su questo PC (mai dalla rete), ogni download chiede conferma e viene
  verificato (HTTPS, impronta o firma).

## Novità della 0.90: più veloce e in parallelo
A parità di protezione (stessi dati oscurati della 0.80), misurato su un PC con Intel i5-4570, 4 core e 16 GB di RAM:

- **motore in parallelo**: Privacy Filter e Italian NER analizzano insieme lo stesso testo e ogni modello ha il proprio
  lock; Italian NER e OCR si caricano mentre si carica il Privacy Filter;
- **corsia preferenziale**: Chatbot e Agenti AI, Proxy, API, Remote Control e client della rete passano davanti ai
  documenti in coda nella cartella `input`;
- **Sistema 2 senza domande superflue**: un PDF digitale di 12 pagine passa da 234,6 a 132,0 secondi (-44%); su un
  documento di 56 testi il Sistema 2 scende da 214,3 a 52,3 secondi con le stesse decisioni;
- **PDF scansionati a finestre di 8 pagine** e immagini dei documenti Office a lotti;
- **Vault su SQLite**: con 100.000 voci un dato nuovo si salva in circa 2 ms invece di 300;
- **audio a lotti**: 284 secondi di registrazioni trascritti in 66 secondi invece di 107-126;
- **Proxy blindato**: anonimizzati anche gli argomenti degli strumenti degli agenti AI, con un controllo finale che
  blocca la richiesta se un dato rilevato è rimasto in chiaro.

## Aggiornamenti silenziosi (come Google Chrome)
Attivi di default. Solo quando Windows segnala la connessione a Internet, Germano controlla
https://download.germano.ai/version.json, scarica la nuova versione in background a bassa priorità, la prepara accanto a
quella in uso e la applica al **successivo avvio** in pochi secondi: nessuna finestra, nessun avviso che interrompe. Al
massimo compare un discreto **«Riavvia per aggiornare»** in alto. Stato e opzioni in Impostazioni › Aggiornamenti.

## Formati audio e archivi compressi (dalla 0.80)
- **File audio** (`.mp3`, `.wav`, `.m4a`, `.ogg`, `.flac` e altri): il parlato viene trascritto offline con il modello
  integrato Whisper Small INT8 (a lotti per le registrazioni lunghe) e i metadati incorporati vengono bonificati; in
  `output` esce la trascrizione anonimizzata `<nome>.trascrizione.txt` con marcatura oraria `[hh:mm:ss]`, l'audio
  originale va in `processed`.
- **Archivi compressi** (`.zip`, `.tar`, `.tar.gz`, `.tgz`, `.gz`, `.bz2`, `.xz`, `.7z`, `.rar`): apertura sicura
  (nessun file estratto con il percorso originale, protezione dalle «bombe» di decompressione fino a 4 GB), documenti
  interni anonimizzati uno per uno e archivio ricomposto in `output` con la stessa struttura (i `.rar` escono come
  `.rar.zip`).

## Dati e privacy
- Cartelle di lavoro in `Documenti\Germano AI`: `input`, `output`, `processed`, `failed`, `extracted` (se Documenti è
  sincronizzata con OneDrive, in `%USERPROFILE%\Germano AI`).
- Il **Vault** (la tabella etichette ↔ dati originali che permette il ripristino) è in `extracted`: dalla 0.90 è il
  database `deanonymize_vault.db` (SQLite), con la copia portabile `deanonymize_vault.json` nel formato di sempre. È
  locale e **non cifrato**: proteggilo come i documenti originali. Per trasferirlo su un altro PC basta copiare
  `deanonymize_vault.json` nella nuova cartella `extracted`: al primo avvio le sue voci vengono importate.
- Impostazioni in `Documenti\Germano AI\config.json`; file tecnici (finestra, registri, aggiornamenti scaricati) in
  `%LOCALAPPDATA%\Germano AI`.
- Server MCP, UTCP e API v1 rispondono di base solo a questo computer; dalla rete (modalità Server) solo con il token
  delle integrazioni o una sessione utente. Il testo ripristinato contiene dati personali: un assistente AI nel cloud
  dovrebbe scriverlo su file (`output_path`) invece di riceverlo.
- All'AI scelta in Chatbot e Agenti AI (o tramite il Proxy) arriva solo testo anonimizzato; la Glass Window non salva
  nulla. Aggiornamenti solo da https://download.germano.ai/; i download dell'Assistente di configurazione partono solo
  su tua richiesta; con Antigravity CLI le istruzioni interne della CLI e la verifica dei modelli vanno a Google.
  Tutto il resto avviene al 100% in locale.

## Disinstallazione
Impostazioni › App › App installate › Germano AI, a scelta conservando le cartelle di lavoro e il Vault. Chiede i
permessi di amministratore per togliere la regola del firewall; rimuove programma, collegamenti, voce in Impostazioni ›
App e file tecnici.

## Windows Server e macchine virtuali
- Supportati **Windows Server 2019, 2022 e 2025** (Standard e Datacenter) e le macchine virtuali **VMware, Hyper-V,
  Proxmox VE (KVM), VirtualBox** e cloud: nessuna GPU e nessun ridistribuibile (le DLL di Visual C++ sono incluse).
  Consigliati 12 GB di RAM e 4 vCPU; thread e precisione si adattano da soli (dettagli nella Guida, capitolo 9).
- **Senza finestra** (server, Server Core, avvio automatico con un'attività pianificata):
  `Germano.exe --no-browser --mode=server`; per arrestarlo `Germano.exe --stop`. Gli indirizzi locali e di rete sono
  nel registro `%LOCALAPPDATA%\Germano AI\desktop.log`. Su Windows Server 2019, che non ha Microsoft Edge, Germano
  propone da solo di restare attivo così.
- **Rete**: la regola del firewall vale per le reti private e di dominio. Se una scheda è «Pubblica», se la regola
  manca o se i criteri di gruppo ignorano le regole locali, la Dashboard del server lo dice con il comando per
  correggerlo; nelle VM con NAT serve l'inoltro della porta TCP 8181 (o una scheda in modalità bridge).

## Client leggero per i colleghi
Per i notebook che si collegano a questo PC c'è l'installer separato **`germano-client-2.10.exe`** (circa 22 MB, senza
modelli, nessun permesso di amministratore): anche lì il programma si chiama **`Germano.exe`** e apre il pannello del
client (collegamento **Germano AI Client**), che è lo stesso Remote Control del browser, con Chatbot e Agenti AI e Glass
Window. Chi non vuole installare nulla apre direttamente nel browser `http://<IP-di-questo-PC>:8181/`.

## Per gli sviluppatori
Questa cartella contiene solo i sorgenti (pubblicabili su GitHub). Il runtime Windows con le DLL di Visual C++ e
`vc_redist.x64.exe` sono in `dipendenze\windows`, i modelli in `modelli`; l'installer si costruisce con
`build\costruisci_installer_windows.py` (nella stessa cartella `costruisci_deb.py` e `costruisci_pkg.py` costruiscono
i pacchetti per Linux e macOS, dopo il controllo `coerenza_sorgenti.py`, e `crea_version_json.py` scrive l'indice
per download.germano.ai). Esecuzione dai sorgenti: `pip install -r requirements.txt`, poi `python germano_desktop.py`.

## Novità della 2.00
- Tutti i modelli girano in ONNX Runtime: PyTorch, transformers ed EasyOCR non ci sono più (programma più leggero, stesso richiamo sui documenti di collaudo, meno memoria).
- Firme: due rilevatori nuovi in unione. Il modello della 1.10 non trovava le firme dei documenti reali: **ricontrolla i documenti con firme elaborati con la versione precedente.**
- Targhe: due rilevatori YOLOv9 (licenza MIT), più precisi e 20 volte più veloci.
- OCR: due lettori di generazioni diverse più la rilettura dei codici; pagine ruotate raddrizzate.
- Vault cifrato a riposo (i Vault esistenti si convertono da soli al primo avvio).
- Sistema 2 (i casi dubbi): modello Qwen3.5-0.8B Q6_K con llama.cpp b12780, una domanda alla volta. Decisioni
  ripetibili, più rapide, memoria sotto 1 GB; nessun dato vero rilasciato sui 357 casi di calibrazione.
- Aggiornamenti: accettati solo se firmati; l'aggiornamento automatico è spento finché non lo accendi in Impostazioni › Aggiornamenti.
- Ogni modello ha un manifesto `germano.json` con licenza e impronta SHA-256; un modello rovinato ferma l'avvio del motore con un messaggio chiaro.
- Impostazioni avanzate in `config.json`: `local_session` (`on` sui computer con più utenti), `max_connections`, `ensemble_strict`, `proxy_log_days`, `mcp_restore_unscoped`.
- Opzionale: copiando la cartella `whisper-large-v3-turbo` in `models/` la trascrizione audio diventa più accurata (e circa 2,4 volte più lenta).
- **Estensione Google Chrome (Google Docs, Sheets, Slides, Gmail e Web) e plugin Microsoft Word, Excel e PowerPoint:** pulsante **«Anonimizza tutto»**, rotellina `⚙️` configurabile per le 19 categorie + categorie personalizzate, ripristino 1-clic; installabili con flag CLI (`--install-chrome`, `--install-word`, `--install-excel`, `--install-powerpoint`, `--install-office`, `--install-all-addons`), nel primo riquadro di configurazione o in *Impostazioni › Estensioni e plugin*.
- **Guida riorganizzata e integrata nell'app:** 14 capitoli in 5 aree (dall'avvio rapido alle API, FAQ in fondo), «In sintesi» in testa a ogni capitolo, ricerca istantanea con filtri per area, esempi lunghi e FAQ in riquadri apribili, pulsanti «Copia»; nella Dashboard e nel Remote Control ha la stessa grafica dell'app, aperta da sola (`GUIDA_OFFLINE.html`) ha un'intestazione compatta. Funziona senza Internet.
