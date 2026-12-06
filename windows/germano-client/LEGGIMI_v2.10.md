# Germano AI 2.10 — Client leggero per Windows

Installer leggero (circa 22 MB, **senza modelli IA**) per i PC che si collegano a un **Germano Server** della rete (la
suite completa installata sul PC più potente dell'ufficio, in modalità Server).

## Installazione
Scarica **`germano-client-2.10.exe`** da https://download.germano.ai/ e fai doppio clic: contiene il proprio Python e
non scarica nulla. Si installa per l'utente corrente in `%LOCALAPPDATA%\Programs\Germano AI Client`, **senza diritti di
amministratore**, con i collegamenti **Germano AI Client** sul Desktop e nel menu Start; alla fine il client si apre da
solo. Le impostazioni del client (server, sessione e opzioni) sono in `%LOCALAPPDATA%\Germano AI Client`.
Disinstallazione: Impostazioni › App › App installate › Germano AI Client.

## Come si usa (plug & play)
1. Apri **Germano AI Client** dal Desktop o dal menu Start: si apre il **pannello del client** in una finestra dedicata
   (niente console, niente browser con l'indirizzo). È lo stesso **Remote Control** che il server offre a qualsiasi
   browser della rete (`http://<IP-del-server>:8181/`): chi non installa il client può usare direttamente il browser.
2. **Germano Server**: se il server non risponde compare la pagina di collegamento; lascia vuoto l'indirizzo e premi
   «Cerca in rete», oppure scrivi l'indirizzo del server (es. `192.168.1.10`) e premi «Collega» (si cambia poi in
   Impostazioni › Server). Di base l'accesso è libero; se sul server la **gestione utenti** è attiva, accedi con l'utente
   e la password impostati dall'amministratore (il client conserva solo la sessione, mai la password).
3. Usa le schede:
   - **Chatbot e Agenti AI** — scrivi alla tua AI e scegli il modello **in basso a destra** tra le AI del server
     rilevate automaticamente (CLI condivise, servizi via API filtrati da Germano come Meta Muse, Kimi, DeepSeek, Qwen
     (anche Qwen 4 Max), GLM 5.3, Mistral, Grok, Perplexity, Gemini, OpenAI, Anthropic, e i modelli locali del
     server); le altre restano in grigio e
     l'elenco si aggiorna da solo. Messaggio e fino a 12 allegati (anche audio e archivi compressi) vengono anonimizzati
     dal server prima di uscire; la risposta arriva in streaming con i tuoi dati. Il pulsante **Glass Window** mostra in
     tempo reale tutto ciò che il server comunica al modello, comprese le decisioni del Sistema 2, e **Interrompi
     operazione** lo ferma;
   - **Sanitizzazione manuale** — trascina file da anonimizzare (restano nel loro formato), ripristina i file
     restituiti da un'AI, proteggi un testo e ripristina la risposta;
   - **Impostazioni** — AI e chiavi, opzioni di elaborazione di questo PC (soglia, modelli, le 18 categorie e il
     mascheramento: in grigio e non modificabili se il server usa il profilo PA), indirizzi del Proxy del server per
     le CLI e gli SDK di questo PC, indirizzo del server e aggiornamenti;
   - **Guida** — il manuale completo, anche senza Internet.
4. Per chiudere tutto: la **X rossa**.

Prima di inviare qualsiasi dato il client verifica, **senza inviare dati personali**, che risponda un vero Germano
Server, che l'accesso sia consentito e che il motore sia pronto; altrimenti non invia nulla.

## Novità della 2.10
- **Assistente contestuale «Occhialoni» integrato nel Client:** si avvia da solo, si chiude con la × sempre visibile, si disattiva da *Impostazioni › Assistente* (`enable_assistant` in `client_config.json`) e salta sui pulsanti reali con «Mostrami come farlo» rimandando alla Knowledge Base interna.
- **Guida offline integrata nella grafica del Client (14 capitoli in 5 aree):** ricerca istantanea offline con 8 filtri per area, riquadri «In sintesi» e compatibilità con tutte le ancore.

## Novità della 1.10
- **Motore remoto allineato ai 3 ensemble ONNX del Server 1.10:** propaga le impostazioni del nuovo ensemble testo a 3
  modelli (`GLiNER2-PII` + categorie personalizzate zero-shot `custom_pii_labels`), della modalità OCR (`ensemble` /
  `rapidocr` / `easyocr`) e del motore audio (`ensemble` / `parakeet` / `whisper`), oltre a tutti i miglioramenti della
  1.00 (dock rapido modello ed effort + menu unificato per sistema).

## Novità della 1.00
- **Dock rapido + menu unificato:** cambi modello ed effort direttamente nella barra in basso; aprendo il menu
  vedi insieme tutti i sistemi disponibili del server/dispositivo, ognuno subito configurabile in modo indipendente
  (modello, effort e parametri avanzati inline); pannello allineato al Germano Server 1.00.

## Novità della 0.99
- **Parametri specifici per ogni modello:** il pannello *Parametri* mostra solo i campi e i livelli realmente
  supportati dal modello selezionato (anche per modelli personalizzati via `/api/harness/v2/param_schema`) e
  salva le scelte separatamente per modello; pannello allineato al Germano Server 0.99.

## Novità della 0.98
- **Menu AI pulito all'apertura:** mostra subito solo le destinazioni pronte, con freccina espandibile
  **› Altri modelli e servizi** per tutti gli altri, e tendina `<select>` completa con tutte le opzioni di ogni
  AI (senza filtri sul valore attuale); pannello allineato al Germano Server 0.98.

## Novità della 0.97
- **Sforzo di ragionamento (`reasoning_effort`: `none`…`xhigh`/`max`)** disponibile nel selettore *Parametri*
  per **Qwen** e per **tutti i servizi API cloud e modelli locali** (incluso `output_config.effort` su Anthropic),
  con etichetta chiara `none · disattivo` e pannello allineato al Germano Server 0.97.

## Novità della 0.96
- **Selettore dei parametri** accanto al selettore del modello in Chatbot e Agenti AI (modelli rapidi, `effort`,
  `temperature`, `max_tokens`, `top_p`, `reasoning_effort`, `thinking`, `enable_thinking`, con salvataggio per
  destinazione e riepilogo nella Glass Window; le opzioni locali avanzate del server restano bloccate dalla rete).
- Guida offline riorganizzata nei 15 capitoli e layout mobile/popover migliorato; pannello allineato al server 0.96.

## Novità della 0.95
- **`client mcp`**: un Server MCP stdio su questo PC che inoltra al Server MCP del Germano Server, per usare Germano
  da Claude Desktop, Claude Code, Cursor o Antigravity installati qui. Serve il token delle integrazioni del server
  (Dashboard del server › Impostazioni › Integrazioni MCP e UTCP): `client config --api-token <token>`.
- **`client utcp`**: indirizzi MCP, UTCP e OpenAPI del server e strumenti del manuale UTCP (`--json` per il manuale).
- Pannello allineato a quello del Germano Server 0.95.

## Novità della 0.91
- Pannello allineato a quello del Germano Server 0.91: con un server 0.91 compaiono i nuovi servizi **Qwen Token Plan
  (Qwen4-Max)**, **Qwen Coding Plan**, **GLM (Z.ai)** e **GLM Coding Plan (Z.ai)**, con la tua chiave o, se
  l'amministratore condivide le AI del server, con quella del server.
- L'Assistente di configurazione e Antigravity CLI della suite restano sul computer del server (Antigravity CLI usa
  l'account Google di chi è davanti al server): il client non li mostra e non li esegue. `client launch agy` spiega
  perché la CLI non si può indirizzare al Proxy e indica le alternative (per i modelli Gemini il servizio «Google
  Gemini»).

## Novità della 0.90
- Pannello allineato a quello del Germano Server 0.90 (allegati audio e archivi, Sistema 2 nella Glass Window).
- Con un server 0.90 le richieste del client passano nella **corsia preferenziale**, davanti ai documenti in coda sul
  server, e il server lavora in parallelo; il Proxy del server protegge anche gli argomenti degli strumenti degli
  agenti avviati con `client launch` e blocca la richiesta se un dato rilevato è rimasto in chiaro.

## Aggiornamenti silenziosi (come Google Chrome)
Attivi di default: solo quando Windows segnala la connessione a Internet, il client controlla
https://download.germano.ai/, scarica la nuova versione in background a bassa priorità e la applica al successivo
avvio in pochi secondi, senza finestre. Al massimo compare un discreto **«Riavvia per aggiornare»** in alto. Stato e
opzioni in Impostazioni › Aggiornamenti; l'indirizzo del server e la sessione restano com'erano.

## Riga di comando (facoltativa)
Per automazioni e script si usa il Python incluso, ad esempio:
`"%LOCALAPPDATA%\Programs\Germano AI Client\runtime\python.exe" client.py status` (dalla cartella del programma;
anche `login --user mario`, `models`, `ask claude-code "..."`, `ask deepseek "..." --model deepseek-chat --key ...`,
`options`, `utcp`, `mcp` o il lancio di agenti locali protetti dal server). Dettagli in `README.md`.

## Requisiti
- Windows 10/11 o Windows Server 2019 o successivo a 64 bit (anche in macchina virtuale), Microsoft Edge per la
  finestra dedicata (di serie su Windows 10/11; su Windows Server 2019 va installato, altrimenti il client indica
  l'indirizzo del pannello e si può usare la riga di comando).
- Un Germano Server attivo in modalità Server sulla stessa rete locale, versione 0.70 o successiva (consigliata la
  1.00): Chatbot e Agenti AI e la sanitizzazione dei file del pannello usano API del server introdotte con la 0.70; con
  un server 0.60 resta utilizzabile la riga di comando (`client ask`, `client send`, `client launch`).

## Per gli sviluppatori
Questa cartella contiene solo i sorgenti; il runtime del client è in `dipendenze\windows\runtime-germano-client` e
l'installer si costruisce con `sorgenti\windows\germano\build\costruisci_installer_windows.py client`.

## Novità della 2.00
- Aggiornamenti accettati solo se l'indice è firmato (Ed25519); l'aggiornamento automatico è spento finché non lo accendi.
- Il server scelto resta fissato: un altro server che risponde alla ricerca automatica non riceve il token finché non lo confermi.
- Con un Germano Server 2.00 le firme e le targhe dei documenti inviati vengono trovate da rilevatori nuovi, molto più efficaci.
- **Estensione Google Chrome (Google Docs, Sheets, Slides, Gmail e Web) e plugin Microsoft Word, Excel e PowerPoint:** inclusi anche nel Client con pulsante **«Anonimizza tutto»**, rotellina `⚙️` configurabile per le 19 categorie e ripristino 1-clic; installabili con flag CLI (`--install-chrome`, `--install-word`, `--install-excel`, `--install-powerpoint`, `--install-office`, `--install-all-addons`, oppure `client.py addons install --all`), nel primo riquadro di collegamento al server o in *Impostazioni › Estensioni e plugin*.
