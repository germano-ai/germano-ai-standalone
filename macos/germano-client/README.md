# Germano AI Client

 *Read this in other languages: [English](README.en.md)*

**Versione 2.00** (29 novembre 2026): aggiornamenti accettati solo se l'indice è firmato (Ed25519), con l'aggiornamento automatico spento finché non lo accendi; il server scelto resta fissato (un altro server che risponde alla ricerca automatica non riceve il token finché non lo confermi); pannello allineato al Germano Server 2.00. Novità nel [CHANGELOG](https://github.com/germano-ai/germano-ai-standalone/blob/main/windows/germano/CHANGELOG.md) della suite.

**Germano AI Client** è l'applicazione client leggera (circa 22 MB su Windows) progettata per connettere qualsiasi postazione di lavoro (notebook, PC standard) a un **Germano Server** attivo sulla rete locale (LAN).

Non richiede modelli di intelligenza artificiale pesanti né GPU dedicate in locale: tutto il carico computazionale, l'OCR e l'inferenza IA vengono delegati al Server centrale, mentre i documenti originali e le corrispondenze per il ripristino dei dati rimangono sulla postazione client.

---

## Caratteristiche Principali

1. **Rilevamento Automatico del Server (Broadcast UDP 8182)**:
   All'avvio il Client cerca sulla rete locale i Germano Server attivi e si collega: accesso libero di base, oppure con **utente e password** (`client login`) se sul server è attiva la gestione utenti. Il Client conserva solo la sessione, mai la password. Prima di inviare qualsiasi dato verifica, **senza inviare dati personali**, che risponda un vero Germano Server, che l'accesso sia consentito e che il motore sia pronto.
2. **Esposizione delle AI e dei Modelli del Server**:
   Il Client interroga il Server ed elenca le AI rilevate sul server (Claude Code, Codex, Gemini CLI, Meta Muse Code, Kimi Code, Qwen Code, DeepSeek, Mistral Vibe, Grok Build, Perplexity, GitHub Copilot CLI, Cursor, Kiro, OpenCode, Aider, Ollama, LM Studio...) e i **servizi di AI via API** filtrati da Germano (Meta Muse Wonder e Muse Spark, Kimi, DeepSeek, Qwen anche con Qwen 4 Max, GLM 5.3 di Z.ai, Mistral, Grok, Perplexity, Gemini, OpenAI, Anthropic e i modelli locali del server). Con la chat protetta li usa direttamente dalla propria postazione, anche se non sono installati localmente.
3. **Stessa interfaccia del Remote Control**:
   Il pannello del Client è lo stesso Remote Control che il Server offre a qualsiasi browser della rete, con le schede **Chatbot e Agenti AI**, **Sanitizzazione manuale**, **Impostazioni** e **Guida**: chi usa il Client e chi usa il browser ha le stesse capacità. In Chatbot e Agenti AI si sceglie il modello **in basso a destra** tra le AI rilevate sul server (le altre restano in grigio, non selezionabili, e l'elenco si aggiorna da solo), le risposte arrivano in streaming con Markdown e codice evidenziato, e la **Glass Window** mostra in tempo reale tutto ciò che il server comunica al modello, comprese le decisioni del Sistema 2, con **Interrompi operazione** per fermarlo. Nella Sanitizzazione manuale si trascinano file da anonimizzare (anche registrazioni audio e archivi compressi) e si ripristinano i file restituiti dalle AI. In più il Client cerca il server in rete e avvia protette le CLI di questo PC.
4. **Opzioni di elaborazione di questo PC**:
   Soglia di confidenza, modelli attivi, 18 categorie di dati personali e mascheramento (`client options`), valide solo per le richieste di questo PC. **Con il profilo PA del server sono bloccate e in grigio** (il server respinge ogni modifica: Compliance Lock).
5. **Instradamento Trasparente per Agenti AI Locali**:
   Per gli agenti installati localmente, configura automaticamente le variabili d'ambiente (`ANTHROPIC_BASE_URL`, `OPENAI_BASE_URL`) reindirizzando il traffico verso il Proxy di Privacy del Server con de-anonimizzazione trasparente al ritorno; per gli strumenti che si configurano a mano (Kimi, Mistral Vibe, Muse Code, OpenCode...) indica l'indirizzo esatto, anche per servizio (`/p/<servizio>/v1`).
6. **Protezione dei Documenti e dei File**:
   Tratta file e testi al volo prima della trasmissione: verso l'AI escono unicamente dati con etichette anonimizzate (`[PERSONA_1]`, `[COD.FISCALE_1]`, ecc.), garantendo la piena conformità GDPR e CAD. Dalla 0.90 il Proxy del server anonimizza anche gli argomenti degli strumenti degli agenti e blocca la richiesta se un dato rilevato resta in chiaro.
7. **Interfaccia Applicativa Dedicata**:
   Disponibile sia in finestra grafica dedicata (senza barre di navigazione generiche né console nera) sia tramite interfaccia a riga di comando (`client.py`) per automazioni e script.
8. **Aggiornamenti silenziosi, come Google Chrome**:
   Attivi di default: solo quando il sistema segnala una connessione a Internet, il Client controlla `download.germano.ai`, scarica in background a bassa priorità la nuova versione e su Windows la applica al successivo avvio in pochi secondi, senza finestre (al massimo un discreto «Riavvia per aggiornare»); su macOS e Linux il pacchetto si apre quando lo decidi tu. Stato e opzioni in Impostazioni › Aggiornamenti.
9. **Più veloce con un Germano Server 0.90 o successivo**:
   Le richieste dei client passano nella corsia preferenziale del server, davanti ai documenti in coda nella sua cartella `input`; il server lavora in parallelo (Privacy Filter e Italian NER insieme, un lock per modello) e serve dalla cache la cronologia e gli allegati già protetti.
10. **Nuovi servizi con un Germano Server 0.91**:
   Qwen Token Plan (Qwen4-Max), Qwen Coding Plan, GLM (Z.ai) e GLM Coding Plan (Z.ai) compaiono tra i servizi del server. L'Assistente di configurazione e Antigravity CLI restano sul computer del server (Antigravity CLI usa l'account Google di chi è davanti al server): il client non li mostra né li esegue. Sul PC client Antigravity CLI non si può proteggere con il Proxy: `client launch agy` lo spiega e indica le alternative.
11. **Server MCP e UTCP del server (0.95)**:
   `client mcp` è un Server MCP stdio su questo PC che inoltra al Server MCP del Germano Server (Claude Desktop, Claude Code, Cursor, Antigravity installati qui lo usano come qualsiasi server MCP); `client utcp` mostra gli indirizzi MCP, UTCP e OpenAPI del server e i suoi strumenti. Dalla rete serve il token delle integrazioni del server (`client config --api-token <token>`).

---

## Architettura del Flusso

```
  [ Postazione Client: Notebook / PC Ufficio ]
     │  Interfaccia Grafica (Chatbot e Agenti AI + Glass Window) o CLI (Claude Code / Codex / Aider / Qwen Code)
     │  Accesso libero, o sessione dell'utente se la gestione utenti è attiva
     ▼
  [ GERMANO SERVER sulla LAN :8181 ]  (Workstation con gli 8 modelli IA locali)
     1. Riceve le richieste e applica i modelli di privacy locali offline (corsia preferenziale per i client)
     2. Anonimizza prompt, documenti e argomenti degli strumenti (sostituzione dei dati personali con etichette)
     3. Conserva le corrispondenze nel Vault del server
     4. Inoltra all'LLM di destinazione solo il testo anonimizzato (controllo finale: nessun dato rilevato in chiaro)
     5. Ripristina nella risposta i dati reali di QUELLA richiesta e la restituisce in chiaro al Client
```

---

## Installazione Multipiattaforma

Gli installer ufficiali del Client sono singoli file su **[download.germano.ai](https://download.germano.ai/)** e includono il proprio Python con tutte le librerie: l'installazione non scarica nulla da Internet. Il client non crea cartelle di lavoro in Documenti: le sue impostazioni (indirizzo del server, sessione, opzioni) restano nella cartella tecnica dell'utente.

### Windows (10 / 11 e Windows Server 2019 o successivo, a 64 bit, anche in macchina virtuale)
1. **Download:** scarica `germano-client-2.00.exe` (circa 22 MB).
2. **Installazione:** doppio clic sull'installer. Si installa per l'utente corrente in `%LOCALAPPDATA%\Programs\Germano AI Client` **senza diritti di amministratore (nessuna richiesta UAC)**, con i collegamenti sul Desktop e nel menu Start e la voce in Impostazioni > App. Le impostazioni del client sono in `%LOCALAPPDATA%\Germano AI Client`.
3. **Avvio:** al termine dell'installazione il client si apre da solo; poi dal collegamento **Germano AI Client** sul Desktop o nel menu Start (finestra dedicata, senza terminale; nome diverso da quello della suite, così le due edizioni possono stare sullo stesso computer).
4. **Disinstallazione:** Impostazioni > App > App installate > Germano AI Client.

### macOS (Apple Silicon e Intel, macOS 11 o successivo)
1. **Download:** scarica `germano-client-2.00.pkg`.
2. **Installazione:** doppio clic sul pacchetto e, alla scelta della destinazione, **Installa solo per me**: l'app va in `~/Applications/Germano AI Client/Germano.app` **senza password di amministratore** (con «Installa per tutti gli utenti» va in `/Applications/Germano AI Client` e macOS chiede la password). Le impostazioni sono in `~/Library/Application Support/Germano AI Client`.
3. **Avvio:** apri **Germano** da Launchpad o dalla cartella Applicazioni > Germano AI Client.
4. **Disinstallazione:** trascina la cartella `Germano AI Client` nel Cestino.

Il pacchetto non è ancora firmato da Apple: se macOS ne blocca l'apertura, vai in **Impostazioni di Sistema > Privacy e sicurezza** e scegli **Apri comunque**.

### Linux (Ubuntu / Debian a 64 bit)
1. **Download:** scarica `germano-client-2.00.deb`, pensato per **Ubuntu 26.04 LTS** e adatto alle distribuzioni basate su Debian con glibc 2.34 o successiva.
2. **Installazione:** doppio clic sul file (Centro app) oppure da terminale `sudo apt install ./germano-client-2.00.deb` (password di amministratore, come per ogni pacchetto di sistema). Il programma va in `/opt/germano-client`, con la voce **Germano AI Client** nel menu delle applicazioni e il comando `germano-ai-client`; le impostazioni sono in `~/.local/state/germano-client`.
3. **Avvio:** dal menu delle applicazioni.
4. **Disinstallazione:** `sudo apt remove germano-ai-client`.

**Requisiti:** un Germano Server in modalità Server sulla stessa rete locale, versione 0.70 o successiva (consigliata la 2.00: con un server 0.60 resta utilizzabile solo la riga di comando).

---

## Utilizzo da Riga di Comando (Opzionale)

Per script, pipeline CI/CD o utenti avanzati, il Client offre una completa interfaccia CLI:

```bash
# Mostra la lista dei server attivi sulla LAN
python client.py discover

# Accede con utente e password (solo se sul server è attiva la gestione utenti)
python client.py login --user mario

# Mostra le AI e i servizi del server
python client.py models

# Chiede a un'AI del server: una CLI condivisa o un servizio via API (testo anonimizzato dal server)
python client.py ask claude-code "Spiega il principio di privacy by design"
python client.py ask meta "Riassumi questo contratto: ..." --model muse-wonder-1.0 --key <chiave Meta>
python client.py ask deepseek "..." --model deepseek-chat --key <chiave DeepSeek>

# Opzioni di elaborazione di questo PC (bloccate con il profilo PA del server)
python client.py options
python client.py options --set censor_date=no --set masking=blackout

# Avvia un agente locale reindirizzandolo verso il server
python client.py launch claude-code

# Indirizzi MCP/UTCP/OpenAPI e strumenti del server; Server MCP stdio verso il server (0.95)
python client.py config --api-token <token delle integrazioni del server>
python client.py utcp
python client.py mcp

# Anonimizza un documento locale tramite il server
python client.py send documento.pdf
```

---

## Documentazione Completa
Per tutti i dettagli tecnici su API, Remote Control, gestione utenti e configurazione avanzata, consulta il manuale integrato:
- **[GUIDA_OFFLINE.html](GUIDA_OFFLINE.html)** (100% offline, inclusa in ogni pacchetto)
- **[Guida Online Ufficiale](https://germano.ai/guide.html)**

---

<p align="center">
  <b>Germano AI Client</b> — Un progetto Open Source distribuito con licenza <b>GNU GPL v3</b>.<br>
  Sviluppato con orgoglio da <a href="https://www.yesc.it/">Yes Consulting</a>.
</p>


---

## Guida per Sviluppatori: Esecuzione dai Sorgenti GitHub

Questo repository GitHub contiene **esclusivamente il codice sorgente pulito** dell'applicazione e gli asset grafici. Per mantenere il repository leggero (< 30 MB) e veloce da clonare, i modelli neurali e i runtime binari **non sono inclusi nei commit di GitHub**. Il client **non usa modelli IA**: basta Python.

1. **Dipendenze e Runtime di Sistema:**
   - **Windows:** Python 3.11+ a 64 bit.
   - **Linux:** Python 3.11+ (`sudo apt install python3 python3-pip python3-venv`).
   - **macOS:** Python 3.11+ (Apple Silicon o Intel).

2. **Avvio dai sorgenti:**

```bash
# 1. Clona il repository ed entra nella cartella del client della piattaforma desiderata
git clone https://github.com/germano-ai/germano-ai-standalone.git
cd germano-ai-standalone/windows/germano-client  # oppure linux/germano-client o macos/germano-client

# 2. Crea e attiva un ambiente virtuale (consigliato)
python -m venv venv
# Su Windows:
venv\Scripts\activate
# Su Linux/macOS:
source venv/bin/activate

# 3. Installa le dipendenze Python e avvia il client (riga di comando)
pip install -r requirements.txt
python client.py status
```

Gli installer del client si costruiscono con gli script della suite: `windows/germano/build/costruisci_installer_windows.py client`, `costruisci_deb.py germano-client` e `costruisci_pkg.py germano-client` (vedi il README della suite).
