# Germano AI 2.10 — Suite completa per Linux

## Installazione
Scarica **`germano-2.10.deb`** da https://download.germano.ai/ (pensato per **Ubuntu 26.04 LTS**; adatto alle
distribuzioni Debian/Ubuntu a 64 bit con glibc 2.34 o successiva) e fai doppio clic (Centro app), oppure da terminale:

```bash
sudo apt install ./germano-2.10.deb
```

Il pacchetto contiene tutto (programma, Python 3.11 con le librerie, Qt WebEngine per la finestra, gli 11 modelli IA locali (3 ensemble ONNX, visione e Sistema 2),
llama.cpp per il Sistema 2 e 7-Zip per gli archivi) e **non dipende da altri pacchetti**: non scarica nulla. Come ogni
pacchetto di sistema chiede la password di amministratore. Installa il programma in `/opt/germano`, la voce
**Germano AI** nel menu delle applicazioni (con l'azione «Cartelle di lavoro») e il comando `germano-ai`.

## Come si usa
Apri **Germano AI** dal menu delle applicazioni: si apre una **finestra dedicata** (niente terminale né browser). La
**X rossa** chiude tutto: finestra, server e motore IA (nessun processo orfano).

- **Chatbot e Agenti AI** (scheda predefinita): scrivi alla tua AI e scegli il modello **in basso a destra** (solo le AI
  rilevate: Claude Code, Antigravity CLI, i modelli di Ollama, LM Studio e Jan, i servizi via API con una chiave;
  accanto alle altre, il pulsante dell'Assistente di configurazione); Germano oscura i dati personali prima
  dell'invio e li rimette nella risposta. La **Glass Window** mostra in tempo reale tutto ciò che viene
  comunicato al modello e **Interrompi operazione** ferma tutto.
- **Sanitizzazione Manuale & Vault**: quattro riquadri (`input`, `output`, `processed`, `failed`) mostrano in tempo
  reale i file di ogni cartella, con il percorso completo sopra: trascina i documenti sul riquadro **input**; un clic su
  un riquadro apre la cartella nel file manager.
- **Impostazioni** (modalità Standalone, Server LAN, Client e tutte le opzioni) e **Guida**.

In modalità **Server** gli altri PC, tablet e smartphone della rete usano dal browser, senza installare nulla, il
**Remote Control** (`http://<IP-di-questo-PC>:8181/`) con la stessa interfaccia: Chatbot e Agenti AI con le AI di
questo computer filtrate da Germano e la Glass Window, sanitizzazione manuale di file e testi, opzioni (bloccate con il
profilo PA). Di base l'accesso è libero; con la gestione utenti (Impostazioni › Modalità e rete › Accesso dalla rete)
servono utente e password. Se il PC usa un firewall (es. `ufw`), consenti la porta 8181/tcp e, per la ricerca
automatica, 8182/udp solo dalla rete locale.

Il pacchetto `.deb` non apre Germano alla fine dell'installazione: apt e il Centro app installano come amministratore,
fuori dalla sessione grafica dell'utente.

## Novità della 2.10: Assistente interattivo «Occhialoni» e Knowledge Base integrata
- **Assistente «Occhialoni»** attivo automaticamente, chiudibile con ×, disattivabile da Impostazioni, con guide interattive «Mostrami come farlo» e link diretti alla Knowledge Base.
- **Guida riorganizzata in 14 capitoli / 5 aree**, integrata nella grafica dell'app con ricerca istantanea offline e 8 filtri per area.

## Novità della 2.00: tutti i modelli in ONNX Runtime, senza PyTorch
Testo a 3 modelli (Privacy Filter Q4 + Italian NER XXL + GLiNER2-PII), OCR a due lettori con verifica dei codici
(PP-OCRv5 + PP-OCRv6), firme e targhe con rilevatori nuovi in unione, audio (Parakeet TDT v3 + Whisper), Sistema 2
con Qwen3.5-0.8B Q6_K e decisioni ripetibili. Vault cifrato a riposo, aggiornamenti accettati solo se firmati,
manifesti con licenza e impronta di ogni modello. La versione precedente non trovava le firme dei documenti reali:
**ricontrolla i documenti con firme elaborati con la 1.10.** Tutti i dettagli, e le novità della 1.10, sono in
`LEGGIMI_v2.10.md` e in `CHANGELOG.md`, nella cartella del programma.

## Novità della 1.00: dock rapido modello ed effort + menu unificato per ogni sistema
Nella barra del compositore cambi **modello** ed **effort** in un clic senza aprire il menu; aprendo il menu
unificato vedi insieme tutti i sistemi rilevati e pronti (es. Antigravity CLI e Claude Code), ciascuno subito
configurabile in modo indipendente (modello, effort e *Parametri* avanzati inline).

## Novità della 0.99: parametri specifici per ogni modello scelto
Il selettore **Parametri** si adatta in tempo reale al **singolo modello scelto** (con salvataggio separato per
modello): Antigravity CLI raggruppa `agy models` per modello base con i soli livelli `--effort` reali senza
conflitti (e YOLO `always-proceed` corretto); Claude Code e tutti i 19 servizi API/locali mostrano solo i campi,
range e opzioni condizionali effettivamente supportati da quel modello.

## Novità della 0.98: selettore AI pulito e tendina completa dei modelli
Aprendo il menu modelli vedi subito **solo le AI rilevate e pronte all'uso**; tutti gli altri servizi sono
raccolti sotto la freccina espandibile **› Altri modelli e servizi** (chiusa di default, si apre al clic o con la
ricerca). La tendina `<select>` del modello elenca sempre **tutte** le opzioni con nome leggibile e ID (es. tutti i
modelli di Antigravity CLI), più *Predefinito (auto)* e *Altro modello…*.

## Novità della 0.97: sforzo di ragionamento per Qwen e per tutti i modelli
Nel selettore **Parametri** lo **Sforzo di ragionamento** (`reasoning_effort`: `none`, `low`, `medium`, `high`,
`xhigh`, `max`) è ora disponibile su **tutti i 19 servizi API cloud e modelli locali** (Qwen, Qwen Token Plan /
Qwen4-Max, GLM, OpenAI, Anthropic via `output_config.effort`, Gemini, DeepSeek, Grok, Kimi, OpenRouter, Mistral,
Meta, Perplexity, Groq, Ollama, LM Studio, Jan), oltre alle CLI Claude Code e Antigravity, con step-down e fallback
automatico su HTTP 400 se un modello non accetta un livello superiore.

## Novità della 0.96: selettore dei parametri per ogni AI
Accanto al selettore del modello in basso a destra nella chat compare il pulsante **Parametri**, adattato all'AI
scelta: per **Claude Code** modelli rapidi, `--effort` (`low`…`max`), modalità permessi, *Salta i permessi*
(`--dangerously-skip-permissions`, solo locale), strumenti CLI, `--max-turns` e `--fallback-model`; per
**Antigravity CLI** `--effort` (strumenti sempre bloccati); per i servizi API e i modelli locali `temperature`,
`max_tokens`, `top_p`, `reasoning_effort`, `thinking`/budget ed `enable_thinking`. Tutto visibile nella Glass
Window; dalla rete le opzioni locali sono rifiutate con 403. Guida riorganizzata nei 15 capitoli (capitolo 2).

## Novità della 0.95: Server MCP e UTCP
Germano entra nei flussi di lavoro come strumento: **Server MCP** su `http://127.0.0.1:8181/mcp` (anche `/mcp/sse`
e in stdio con `/opt/germano/runtime/bin/python3 -B /opt/germano/server.py --mcp-stdio`), manuale **UTCP** su
`/utcp` e `/.well-known/utcp.json`, **OpenAPI** su `/openapi.json` e API REST `/api/v1/...`: in ingresso
anonimizza, ispeziona e controlla le fughe, in uscita ripristina i dati originali. In Impostazioni › Integrazioni MCP
e UTCP ci sono indirizzi, «Collega con 1 clic» (i file di configurazione dei client sono quelli di Linux, es.
`~/.config/Claude/claude_desktop_config.json`, `~/.cursor/mcp.json`), la prova del flusso e il token per la rete. Su
Linux queste funzioni sono verificate staticamente e con gli stessi sorgenti collaudati su Windows. Dettagli nel
CHANGELOG e nella Guida (capitolo 11).

## Novità della 0.91: assistente di configurazione delle AI
Accanto a ogni AI un pulsante dice che cosa manca e lo fa con un clic: **Antigravity CLI** (`agy`, installata in
`~/.local/bin` dal manifesto ufficiale di Google con verifica SHA-512) si usa in Chatbot e Agenti AI con l'account di
Antigravity, ricevendo solo il testo già protetto e senza strumenti (le sue istruzioni interne vanno a Google senza
passare dal Proxy, come dichiara la Glass Window); **Qwen 4 Max** e **GLM 5.3** sono nuovi servizi e «Recupera
configurazione» collega senza copiarle le chiavi già impostate in altri strumenti; **Ollama, LM Studio e Jan** mostrano
i modelli già scaricati anche a servizio spento (per installare Ollama su Linux si apre la pagina ufficiale). Su Linux
queste funzioni sono verificate solo staticamente. Dettagli nel CHANGELOG e nella Guida (capitolo 2).

## Novità della 0.90: più veloce e in parallelo
Stessi dati protetti della 0.80, tempi più brevi: Privacy Filter e Italian NER lavorano insieme e ogni modello ha il
proprio lock; le richieste interattive passano davanti ai documenti in coda; il Sistema 2 non fa più domande superflue
(un PDF di 12 pagine passa da 234,6 a 132,0 secondi); PDF scansionati a finestre di 8 pagine; Vault su SQLite; audio
lungo trascritto a lotti; il Proxy anonimizza anche gli argomenti degli strumenti degli agenti, con un controllo finale
di non-uscita. Il pacchetto `.deb` 0.90 è costruito da sorgenti identici a quelli Windows in tutti i file comuni.
Dettagli nel CHANGELOG e nella Guida (capitolo 9).

## Server senza desktop (anche in macchina virtuale)
Su un server Ubuntu/Debian senza ambiente grafico, o in una macchina virtuale (VMware, Proxmox, Hyper-V, VirtualBox,
cloud), Germano funziona senza finestra: `germano-ai --no-browser --mode=server` avvia server e motore IA e scrive nel
terminale e nel registro (`~/.local/state/germano/desktop.log`) gli indirizzi locali e di rete; `germano-ai --stop` lo
arresta. Non serve una GPU: i thread si adattano alle vCPU e la precisione al processore. Per l'avvio automatico, un
servizio systemd con `User=<utente>`, `ExecStart=/usr/bin/germano-ai --no-browser --mode=server` e
`ExecStop=/usr/bin/germano-ai --stop`.

## Dati e privacy
- Cartelle di lavoro in `Documenti/Germano AI` (la cartella Documenti nella lingua del sistema): `input`, `output`,
  `processed`, `failed`, `extracted`.
- Il **Vault** è in `extracted`: dalla 0.90 il database `deanonymize_vault.db` (SQLite), con la copia portabile
  `deanonymize_vault.json` nel formato di sempre. È locale e **non cifrato**: proteggilo come i documenti originali.
- File tecnici in `~/.local/state/germano`.
- Aggiornamenti silenziosi (attivi di default): solo quando il sistema segnala la connessione a Internet, Germano
  controlla https://download.germano.ai/ e scarica in background il nuovo `germano-<versione>.deb`; quando vuoi lo apri
  con il pulsante in alto o in Impostazioni › Aggiornamenti (si installa con il Centro app, che chiede la password di
  amministratore). Cartelle di lavoro, Vault e impostazioni restano intatti.

## Disinstallazione

```bash
sudo apt remove germano-ai
```

Le cartelle di lavoro restano dove sono.

## Per gli sviluppatori
Questa cartella contiene solo i sorgenti: `germano.sh` (lanciatore), `germano_window.py` (finestra con pywebview e Qt
WebEngine), `icons/`, `Germano.desktop` (voce di menu per la copia di sviluppo) e il programma (stessi `server.py`,
`germano_desktop.py`, `germano/` di Windows). Il pacchetto si costruisce, anche da Windows, con
`sorgenti/windows/germano/build/costruisci_deb.py`, che prima controlla che i file comuni siano identici a quelli
Windows (`coerenza_sorgenti.py`) e poi aggiunge il Python per Linux e le librerie di `dipendenze/linux` (comprese le
poche librerie X11 per Qt che Ubuntu 26.04 non installa), llama.cpp, 7-Zip e i modelli di `modelli/`.
Esecuzione dai sorgenti:
`pip install -r requirements.txt`, poi `./germano.sh`.
