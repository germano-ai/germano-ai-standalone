/* Germano AI 2.00 - Assistente interattivo «Occhialoni» (turno 42), in stile Clippy ma con degli occhialoni.
   Stesso file nella Dashboard (templates/index.html), nel Remote Control (templates/remote.html) e in Germano Client
   (germano-client/remote/assistant.js, copia identica controllata da build/coerenza_sorgenti.py).

   - Si attiva da solo (preferenza enable_assistant, attiva di default) con una domanda adatta alla scheda in uso.
   - «Mostrami come farlo»: tour guidato, gli occhialoni saltano a destra e a sinistra accanto ai pulsanti veri.
   - × sempre presente (fumetto e occhialoni) ed Esc: chiude subito; si richiama dall'icona nella barra in alto.
   - Ogni fumetto termina con il link alla Knowledge Base interna (scheda Guida, sezione dell'argomento).
   Modulo autonomo: legge lo stato dalla pagina (body[data-tab], html[lang], #statusDot) e usa i pulsanti veri per
   cambiare scheda. Tutto il testo entra come testo (textContent), mai come HTML. Nessuna risorsa esterna. */
'use strict';
(function () {
    if (window.GermanoAssistant) return;
    const doc = document;
    const IS_REMOTE = Boolean(doc.getElementById('rcTabs'));
    const CLIENT = Boolean(window.GERMANO_CLIENT);
    const HOST = IS_REMOTE ? (CLIENT ? 'client' : 'browser') : 'suite';
    const LS_KEY = 'germano_assistant';
    const TABS = ['harness', 'sanitize', 'settings', 'guide'];
    const SVGNS = 'http://www.w3.org/2000/svg';
    const mq = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
    const reduced = () => Boolean(mq && mq.matches);
    const lang = () => ((doc.documentElement.getAttribute('lang') || 'it').toLowerCase().startsWith('en') ? 'en' : 'it');
    const tr = o => (o && typeof o === 'object') ? (o[lang()] || o.it || '') : String(o || '');
    const sleep = ms => new Promise(r => setTimeout(r, ms));
    const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

    // ------------------------------------------------------------------ testi dell'interfaccia
    const UI = {
        name: { it: 'Occhialoni · aiuto', en: 'Glasses · help' },
        show: { it: 'Mostrami come farlo', en: 'Show me how' },
        next: { it: 'Avanti', en: 'Next' },
        back: { it: 'Indietro', en: 'Back' },
        done: { it: 'Fine', en: 'Done' },
        another: { it: 'Altro suggerimento ↻', en: 'Another tip ↻' },
        related: { it: 'Altri argomenti:', en: 'Other topics:' },
        kb: { it: 'Approfondisci nella Knowledge Base →', en: 'Learn more in the Knowledge Base →' },
        close: { it: 'Chiudi assistente', en: 'Close assistant' },
        launch: { it: 'Assistente Occhialoni: aiuto contestuale e tour guidati', en: 'Glasses assistant: contextual help and guided tours' },
        step: { it: 'Passo %i/%n', en: 'Step %i/%n' },
        bravo: { it: 'Fatto! 🎉', en: 'Done! 🎉' },
        bravoText: { it: 'Hai visto tutti i passi. Quando vuoi, ripeti il tour o scegli un altro argomento: sono qui.',
            en: 'You have seen all the steps. Repeat the tour or pick another topic whenever you like: I am here.' },
        again: { it: 'Ripeti il tour', en: 'Repeat the tour' },
        notHere: { it: 'In questa vista i pulsanti di questo percorso non ci sono (ad esempio sono solo nella Suite o in Germano Client). Trovi tutti i dettagli nella Knowledge Base.',
            en: 'The buttons of this path are not in this view (for example they are only in the Suite or in Germano Client). You find all the details in the Knowledge Base.' },
        dialog: { it: 'Assistente Occhialoni', en: 'Glasses assistant' }
    };

    // ------------------------------------------------------------------ percorsi guidati
    // Ogni passo: sel = selettori in ordine di preferenza (vince il primo visibile), up = contenitore da evidenziare,
    // tab/pane = scheda (e sezione delle Impostazioni della Suite) da aprire prima, host = suite | remote | client |
    // browser (remote = client + browser), kb = ancora della Knowledge Base (templates/guide.html).
    const H = '#harnessRoot ';
    const TOPICS = [
        { id: 'engine', kb: 'kb-chatbot', hosts: ['suite'],
            title: { it: 'Avvia il motore e fai la prima chat protetta', en: 'Start the engine and have your first protected chat' },
            q: { it: 'Il motore è in pausa: vuoi vedere come avviarlo e fare la tua prima chat protetta?',
                en: 'The engine is paused: do you want to see how to start it and have your first protected chat?' },
            steps: [
                { host: 'suite', tab: 'harness', sel: ['#mainToggleBtn'], kb: 'kb-motore-non-parte',
                    text: { it: 'Premi «Avvia motore»: Germano carica i modelli di protezione su questo computer. Bastano pochi secondi e non serve Internet.',
                        en: 'Press «Start engine»: Germano loads the protection models on this computer. It takes a few seconds and needs no Internet.' } },
                { host: 'suite', tab: 'harness', sel: ['#engineStatusPill'],
                    text: { it: 'Qui vedi lo stato: quando il pallino diventa verde e compare «Motore attivo», la protezione è pronta.',
                        en: 'Here you see the state: when the dot turns green and «Engine active» appears, protection is ready.' } },
                { tab: 'harness', sel: [H + '.hx-picker-btn'], kb: 'kb-selettore-modello',
                    text: { it: 'In basso a destra scegli l\'AI: CLI e app installate, modelli locali (Ollama, LM Studio…) o servizi cloud con la tua chiave.',
                        en: 'At the bottom right pick the AI: installed CLIs and apps, local models (Ollama, LM Studio…) or cloud services with your key.' } },
                { tab: 'harness', sel: [H + '.hx-input'],
                    text: { it: 'Scrivi qui la domanda, anche con nomi, codici fiscali o IBAN: prima di partire diventano etichette come [PERSONA_1].',
                        en: 'Type your question here, even with names, tax codes or IBANs: before leaving they become tags such as [PERSONA_1].' } },
                { tab: 'harness', sel: [H + '.hx-send'],
                    text: { it: 'Premi Invia (o Invio). La risposta torna con i tuoi dati veri al loro posto: l\'AI non li ha mai visti.',
                        en: 'Press Send (or Enter). The answer comes back with your real data in place: the AI never saw them.' } }
            ] },
        { id: 'chat', kb: 'kb-chatbot',
            title: { it: 'Chatta con un\'AI proteggendo i tuoi dati', en: 'Chat with an AI while protecting your data' },
            q: { it: 'Vuoi sapere come chattare con un\'AI proteggendo i tuoi dati e verificare cosa esce?',
                en: 'Do you want to know how to chat with an AI while protecting your data, and check what leaves?' },
            steps: [
                { tab: 'harness', sel: [H + '.hx-picker-btn'], kb: 'kb-selettore-modello',
                    text: { it: 'Prima scegli l\'AI da questo selettore: sono elencate solo quelle davvero utilizzabili.',
                        en: 'First pick the AI from this selector: only the ones you can really use are listed.' } },
                { tab: 'harness', sel: [H + '.hx-input'],
                    text: { it: 'Scrivi normalmente, anche con dati personali: Germano li sostituisce con etichette prima dell\'invio.',
                        en: 'Write normally, personal data included: Germano replaces them with tags before sending.' } },
                { tab: 'harness', sel: [H + '.hx-toggle'],
                    text: { it: 'Attiva «Rivedi prima dell\'invio» per controllare il testo già protetto e decidere tu se mandarlo.',
                        en: 'Turn on «Review before sending» to check the already protected text and decide yourself whether to send it.' } },
                { tab: 'harness', sel: [H + '.hx-send'],
                    text: { it: 'Invia: la risposta dell\'AI torna con i dati originali ripristinati solo qui.',
                        en: 'Send: the AI\'s answer comes back with the original data restored only here.' } },
                { tab: 'harness', sel: [H + '.hx-glass-btn'], kb: 'kb-glass-window',
                    text: { it: 'Per verificare cosa esce apri la Glass Window: mostra esattamente ciò che arriva all\'AI, già protetto.',
                        en: 'To check what leaves, open the Glass Window: it shows exactly what reaches the AI, already protected.' } }
            ] },
        { id: 'glass', kb: 'kb-glass-window',
            title: { it: 'Glass Window e allegati', en: 'Glass Window and attachments' },
            q: { it: 'Vuoi vedere cosa viene inviato davvero all\'AI e come allegare file in sicurezza?',
                en: 'Do you want to see what is really sent to the AI and how to attach files safely?' },
            steps: [
                { tab: 'harness', sel: [H + '[data-act="attach"]'],
                    text: { it: 'Con la graffetta (o trascinando i file nella chat) alleghi PDF, Word, immagini, audio e archivi: vengono anonimizzati prima dell\'invio.',
                        en: 'With the paperclip (or by dragging files into the chat) you attach PDFs, Word, images, audio and archives: they are anonymized before sending.' } },
                { tab: 'harness', sel: [H + '.hx-shield'],
                    text: { it: 'Lo scudo indica la protezione attiva e il profilo in uso (PA o personalizzato).',
                        en: 'The shield shows the active protection and the profile in use (PA or custom).' } },
                { tab: 'harness', sel: [H + '.hx-glass-btn'],
                    text: { it: 'Apri la Glass Window: vedi in tempo reale testo, file e parametri che arrivano al modello, già protetti, e puoi fermare la richiesta.',
                        en: 'Open the Glass Window: you see in real time the text, files and parameters reaching the model, already protected, and you can stop the request.' } },
                { tab: 'harness', sel: [H + '[data-act="system"]'],
                    text: { it: 'Da qui imposti le istruzioni di sistema della conversazione: anche loro passano dal filtro di Germano.',
                        en: 'Here you set the conversation\'s system instructions: they also go through Germano\'s filter.' } }
            ] },
        { id: 'sanitize', kb: 'kb-sanitizzazione-testo',
            title: { it: 'Anonimizza e ripristina dal Vault', en: 'Anonymize and restore from the Vault' },
            q: { it: 'Vuoi anonimizzare un file o un testo e poi ripristinare i dati originali dal Vault?',
                en: 'Do you want to anonymize a file or a text and then restore the original data from the Vault?' },
            steps: [
                { host: 'suite', tab: 'sanitize', sel: ['#fmBox-input'], kb: 'kb-sanitizzazione-file',
                    text: { it: 'Trascina qui i documenti (PDF, Office, immagini, audio, archivi): Germano li anonimizza e li mette in output con lo stesso formato.',
                        en: 'Drag documents here (PDF, Office, images, audio, archives): Germano anonymizes them and puts them in output with the same format.' } },
                { host: 'suite', tab: 'sanitize', sel: ['#manualInputText'],
                    text: { it: 'Oppure incolla un testo in questo riquadro.', en: 'Or paste a text into this box.' } },
                { host: 'suite', tab: 'sanitize', sel: ['#anonymizeTextBtn'],
                    text: { it: 'Premi «Anonimizza testo»: i dati diventano etichette come [PERSONA_1]. Se incolli la risposta di un\'AI con le etichette, lo stesso pulsante rimette i dati originali.',
                        en: 'Press «Anonymize text»: the data become tags such as [PERSONA_1]. If you paste an AI answer with tags, the same button puts the original data back.' } },
                { host: 'suite', tab: 'sanitize', sel: ['#copyTextBtn'],
                    text: { it: 'Copia il risultato e usalo con qualsiasi AI.', en: 'Copy the result and use it with any AI.' } },
                { host: 'suite', tab: 'sanitize', sel: ['#btnShowVault'], kb: 'kb-vault',
                    text: { it: 'Il Vault conserva le corrispondenze etichetta → dato originale, solo su questo computer. «Mostra» per consultarle e cercarle.',
                        en: 'The Vault keeps the tag → original data mappings, only on this computer. «Show» to browse and search them.' } },
                { host: 'remote', tab: 'sanitize', sel: ['#rcFileDrop'], kb: 'kb-sanitizzazione-file',
                    text: { it: 'Trascina qui i file da anonimizzare: tornano nello stesso formato, pronti per qualsiasi AI.',
                        en: 'Drag here the files to anonymize: they come back in the same format, ready for any AI.' } },
                { host: 'remote', tab: 'sanitize', sel: ['#rcProtText'],
                    text: { it: 'Oppure incolla un testo da proteggere.', en: 'Or paste a text to protect.' } },
                { host: 'remote', tab: 'sanitize', sel: ['#rcProtBtn'],
                    text: { it: 'Premi «Proteggi»: ricevi il testo con le etichette al posto dei dati personali.',
                        en: 'Press «Protect»: you get the text with tags instead of the personal data.' } },
                { host: 'remote', tab: 'sanitize', sel: ['#rcRestoreIn'],
                    text: { it: 'Quando l\'AI risponde, incolla qui la risposta con le etichette.', en: 'When the AI answers, paste the answer with the tags here.' } },
                { host: 'remote', tab: 'sanitize', sel: ['#rcRestoreBtn'],
                    text: { it: '«Ripristina i miei dati» rimette i dati originali: le corrispondenze restano solo su questo dispositivo.',
                        en: '«Restore my data» puts the original data back: the mappings stay only on this device.' } }
            ] },
        { id: 'protection', kb: 'categorie',
            title: { it: 'Profilo di protezione e categorie di dati', en: 'Protection profile and data categories' },
            q: { it: 'Vuoi personalizzare categorie di dati, profilo di protezione o estensioni Chrome e Office?',
                en: 'Do you want to customize data categories, protection profile or the Chrome and Office extensions?' },
            steps: [
                { host: 'suite', tab: 'settings', pane: 'protection', sel: ['#btnPresetPA'], up: '.btn-group', kb: 'kb-profilo-pa',
                    text: { it: 'Scegli il profilo: «Tutto attivo (profilo PA)» per la massima protezione, oppure «Solo dati essenziali». Ogni scelta personalizzata passa al profilo PD.',
                        en: 'Pick the profile: «All on (PA profile)» for maximum protection, or «Essential data only». Any custom choice switches to the PD profile.' } },
                { host: 'suite', tab: 'settings', pane: 'protection', sel: ['#ai_threshold'], up: '.field', kb: 'kb-soglia',
                    text: { it: 'La sensibilità: a 0% si oscura tutto ciò che i modelli segnalano; valori più alti riducono i falsi positivi.',
                        en: 'The sensitivity: at 0% everything the models flag is masked; higher values reduce false positives.' } },
                { host: 'suite', tab: 'settings', pane: 'protection', sel: ['#censor_person'], up: '.option-grid',
                    text: { it: 'Qui accendi o spegni ognuna delle 19 categorie (nomi, codici fiscali, IBAN, salute…). Le modifiche valgono subito.',
                        en: 'Here you turn each of the 19 categories on or off (names, tax codes, IBANs, health…). Changes apply immediately.' } },
                { host: 'suite', tab: 'settings', pane: 'protection', sel: ['#custom_pii_labels'],
                    text: { it: 'Puoi aggiungere fino a 20 tipi di dato tuoi, scritti in parole semplici (categorie zero-shot).',
                        en: 'You can add up to 20 data types of your own, written in plain words (zero-shot categories).' } },
                { host: 'remote', tab: 'settings', sel: ['#optThreshold'], up: '.rc-opt-block', kb: 'kb-soglia',
                    text: { it: 'La soglia di confidenza: 0 = protezione massima. Vale solo per le tue richieste da questo dispositivo.',
                        en: 'The confidence threshold: 0 = maximum protection. It applies only to your requests from this device.' } },
                { host: 'remote', tab: 'settings', sel: ['#optCategories'],
                    text: { it: 'Scegli quali categorie di dati personali oscurare.', en: 'Choose which personal data categories to mask.' } },
                { host: 'remote', tab: 'settings', sel: ['#optMasking'],
                    text: { it: 'Scegli come mascherare: etichette numerate ripristinabili o oscuramento definitivo.',
                        en: 'Choose how to mask: numbered restorable tags or permanent redaction.' } },
                { host: 'remote', tab: 'settings', sel: ['#optSave'],
                    text: { it: 'Salva le opzioni. Con il profilo PA del server alcune scelte sono bloccate per sicurezza.',
                        en: 'Save the options. With the server\'s PA profile some choices are locked for safety.' } }
            ] },
        { id: 'addons', kb: 'kb-estensioni-installare', hosts: ['suite', 'client'],
            title: { it: 'Estensione Chrome e plugin Word, Excel, PowerPoint', en: 'Chrome extension and Word, Excel, PowerPoint plugins' },
            q: { it: 'Vuoi proteggere Google Docs, Gmail, Word, Excel e PowerPoint con l\'estensione Chrome e i plugin Office?',
                en: 'Do you want to protect Google Docs, Gmail, Word, Excel and PowerPoint with the Chrome extension and the Office plugins?' },
            steps: [
                { host: 'suite', tab: 'settings', pane: 'addons', sel: ['#addonsSettingsList'],
                    text: { it: 'Scegli cosa installare: estensione Google Chrome (Docs, Sheets, Slides, Gmail e Web) e plugin Word, Excel, PowerPoint.',
                        en: 'Choose what to install: Google Chrome extension (Docs, Sheets, Slides, Gmail and Web) and Word, Excel, PowerPoint plugins.' } },
                { host: 'suite', tab: 'settings', pane: 'addons', sel: ['#btnAddonsApply'],
                    text: { it: 'Premi «Applica» per installarli o toglierli.', en: 'Press «Apply» to install or remove them.' } },
                { host: 'suite', tab: 'settings', pane: 'addons', sel: ['#btnAddonOpenChrome'],
                    text: { it: 'In Chrome apri chrome://extensions, attiva la Modalità sviluppatore e «Carica estensione non pacchettizzata» con questa cartella.',
                        en: 'In Chrome open chrome://extensions, enable Developer mode and «Load unpacked» with this folder.' } },
                { host: 'suite', tab: 'settings', pane: 'addons', sel: ['#btnAddonTrustCert'],
                    text: { it: 'Per Word, Excel e PowerPoint installa il certificato locale: il collegamento resta su 127.0.0.1.',
                        en: 'For Word, Excel and PowerPoint install the local certificate: the connection stays on 127.0.0.1.' } },
                { host: 'client', tab: 'settings', sel: ['#rcSecAddons .rc-addons-grid'],
                    text: { it: 'Scegli l\'estensione Chrome e i plugin Office collegati a questo Germano Client.',
                        en: 'Choose the Chrome extension and the Office plugins connected to this Germano Client.' } },
                { host: 'client', tab: 'settings', sel: ['#rcAddonsApply'],
                    text: { it: 'Premi «Applica» per installarli.', en: 'Press «Apply» to install them.' } },
                { host: 'client', tab: 'settings', sel: ['#rcAddonOpenChrome'],
                    text: { it: 'Apri la cartella e caricala da chrome://extensions («Carica estensione non pacchettizzata»).',
                        en: 'Open the folder and load it from chrome://extensions («Load unpacked»).' } },
                { host: 'client', tab: 'settings', sel: ['#rcAddonTrustCert'],
                    text: { it: 'Per i plugin Office installa il certificato locale.', en: 'For the Office plugins install the local certificate.' } }
            ] },
        { id: 'network', kb: 'kb-modalita-operativa',
            title: { it: 'Rete locale: Server, Client e Remote Control', en: 'Local network: Server, Client and Remote Control' },
            q: { it: 'Vuoi collegare Germano in rete locale come Server, Client o Remote Control?',
                en: 'Do you want to connect Germano on the local network as Server, Client or Remote Control?' },
            steps: [
                { host: 'suite', tab: 'settings', pane: 'general', sel: ['#netPanel'],
                    text: { it: 'Lo stato attuale: indirizzi locali e di rete, Proxy e firewall.', en: 'The current state: local and network addresses, Proxy and firewall.' } },
                { host: 'suite', tab: 'settings', pane: 'general', sel: ['#modeOptions'],
                    text: { it: 'Scegli la modalità: Standalone (tutto qui), Server (offre motore e Remote Control alla rete) o Client (usa un Germano Server). Server e Client si possono unire.',
                        en: 'Choose the mode: Standalone (everything here), Server (offers engine and Remote Control to the network) or Client (uses a Germano Server). Server and Client can be combined.' } },
                { host: 'suite', tab: 'settings', pane: 'general', sel: ['#btnSaveSettings'],
                    text: { it: 'Premi «Applica»: l\'ascolto in rete si accende o si spegne senza riavviare.', en: 'Press «Apply»: network listening turns on or off without restarting.' } },
                { host: 'suite', sel: ['#modeChip'], kb: 'kb-remote-client',
                    text: { it: 'Qui in alto vedi sempre la modalità in uso; un clic riapre queste impostazioni.',
                        en: 'Up here you always see the mode in use; one click reopens these settings.' } },
                { host: 'remote', sel: ['#rcServer'], kb: 'kb-remote-client',
                    text: { it: 'Qui vedi il Germano Server a cui sei collegato: il motore gira lì, tu usi la stessa interfaccia da qualsiasi dispositivo.',
                        en: 'Here you see the Germano Server you are connected to: the engine runs there, you use the same interface from any device.' } },
                { host: 'client', tab: 'settings', sel: ['#rcServerAddr'],
                    text: { it: 'Scrivi l\'indirizzo del Germano Server (es. 192.168.1.10:8181) oppure lascialo vuoto per la ricerca automatica.',
                        en: 'Type the Germano Server address (e.g. 192.168.1.10:8181) or leave it empty for the automatic search.' } },
                { host: 'client', tab: 'settings', sel: ['#rcServerFind'],
                    text: { it: '«Cerca in rete» trova i Germano Server della rete locale.', en: '«Search the network» finds the Germano Servers on the local network.' } },
                { host: 'client', tab: 'settings', sel: ['#rcServerSave'],
                    text: { it: 'Premi «Salva» per collegarti.', en: 'Press «Save» to connect.' } }
            ] },
        { id: 'tools', kb: 'proxy-agenti',
            title: { it: 'Proxy locale, CLI e integrazioni MCP', en: 'Local Proxy, CLIs and MCP integrations' },
            q: { it: 'Vuoi collegare le tue CLI, IDE e agenti AI a Germano tramite il Proxy locale o MCP?',
                en: 'Do you want to connect your CLIs, IDEs and AI agents to Germano through the local Proxy or MCP?' },
            steps: [
                { host: 'suite', tab: 'settings', pane: 'ai', sel: ['#aiDetectedList'], kb: 'kb-selettore-modello',
                    text: { it: 'Le AI rilevate su questo computer (CLI, app, modelli locali): Germano le trova da solo, senza Internet.',
                        en: 'The AIs detected on this computer (CLIs, apps, local models): Germano finds them by itself, without Internet.' } },
                { host: 'suite', tab: 'settings', pane: 'ai', sel: ['#keyList'],
                    text: { it: 'Le chiavi API dei servizi cloud: restano su questo computer.', en: 'The API keys of cloud services: they stay on this computer.' } },
                { host: 'suite', tab: 'settings', pane: 'proxy', sel: ['#openaiBase'], up: '.endpoint-grid',
                    text: { it: 'Imposta questi indirizzi come Base URL di CLI, IDE e agenti: Germano anonimizza le richieste e ripristina le risposte.',
                        en: 'Set these addresses as Base URL of CLIs, IDEs and agents: Germano anonymizes the requests and restores the answers.' } },
                { host: 'suite', tab: 'settings', pane: 'integrations', sel: ['#intStatus', '#intPanel'], kb: 'kb-mcp-client',
                    text: { it: 'Server MCP e UTCP: gli indirizzi pronti per collegare Claude, Antigravity, Cursor e gli altri client.',
                        en: 'MCP and UTCP server: the addresses ready to connect Claude, Antigravity, Cursor and the other clients.' } },
                { host: 'remote', tab: 'settings', sel: ['#rcTools'],
                    text: { it: 'Le AI che il server esegue per te.', en: 'The AIs the server runs for you.' } },
                { host: 'remote', tab: 'settings', sel: ['#rcServices'],
                    text: { it: 'I servizi di AI attraverso Germano: si usano con la chiave del server (se condivisa) o con la tua, che resta qui.',
                        en: 'AI services through Germano: used with the server\'s key (if shared) or with yours, which stays here.' } },
                { host: 'remote', tab: 'settings', sel: ['#rcUrls', '#rcSecConnect'],
                    text: { it: 'Gli indirizzi da impostare come Base URL nelle CLI e negli SDK di questo dispositivo.',
                        en: 'The addresses to set as Base URL in the CLIs and SDKs of this device.' } }
            ] },
        { id: 'assistant', kb: 'kb-assistente',
            title: { it: 'Richiamare o spegnere l\'assistente', en: 'Call back or turn off the assistant' },
            q: { it: 'Vuoi sapere come richiamarmi o spegnermi quando non ti servo?',
                en: 'Do you want to know how to call me back or turn me off when you do not need me?' },
            steps: [
                { sel: ['#gaLaunch'],
                    text: { it: 'Se mi chiudi con la × (o con Esc), mi richiami da questa piccola icona.',
                        en: 'If you close me with the × (or Esc), call me back from this small icon.' } },
                { host: 'suite', tab: 'settings', pane: 'general', sel: ['#enable_assistant'], up: '.toggle-row',
                    text: { it: 'Da questo interruttore mi spegni del tutto: la scelta si salva subito e vale anche ai riavvii.',
                        en: 'This switch turns me off completely: the choice is saved immediately and stays after restarts.' } },
                { host: 'remote', tab: 'settings', sel: ['#rcAssistantToggle'], up: '.rc-check',
                    text: { it: 'Da qui mi spegni su questo dispositivo: la scelta resta anche ai riavvii.',
                        en: 'From here you turn me off on this device: the choice stays after restarts.' } }
            ] },
        { id: 'kb', kb: 'kb-ricerca',
            title: { it: 'Cerca nella Knowledge Base', en: 'Search the Knowledge Base' },
            q: { it: 'Cerchi qualcosa? Vuoi vedere come usare la ricerca nella Knowledge Base?',
                en: 'Looking for something? Do you want to see how to use the Knowledge Base search?' },
            steps: [
                { sel: ['.main-tab[data-tab="guide"]', '.rc-tabs [data-tab="guide"]'],
                    text: { it: 'La scheda Guida contiene la Knowledge Base interna: tutta la documentazione, anche offline.',
                        en: 'The Guide tab holds the internal Knowledge Base: all the documentation, offline too.' } },
                { tab: 'guide', sel: ['#guideFrame', '#rcGuideFrame'], kbq: { it: 'vault', en: 'vault' },
                    text: { it: 'In alto c\'è la barra di ricerca (tasto / o Ctrl+K): più parole, senza accenti. Ho cercato «vault» per te: clicca un risultato per andare al paragrafo.',
                        en: 'At the top there is the search bar (/ or Ctrl+K): several words, no accents needed. I searched «vault» for you: click a result to jump to the paragraph.' } }
            ] }
    ];
    const BY_ID = {};
    TOPICS.forEach(t => { BY_ID[t.id] = t; });
    const CONTEXT_TOPICS = {
        harness: ['chat', 'glass', 'engine', 'kb'],
        sanitize: ['sanitize', 'chat', 'kb'],
        settings: ['protection', 'addons', 'network', 'tools', 'assistant'],
        guide: ['kb', 'assistant', 'chat']
    };

    // ------------------------------------------------------------------ stato
    let enabled = true;          // preferenza (enable_assistant)
    let closed = false;          // chiuso con la ×: non ricompare da solo fino al prossimo caricamento della pagina
    let open = false;            // visibile ora
    let suspended = false;       // nascosto da una finestra o da un accesso che copre la pagina
    let mode = 'ask';            // ask | tour
    let topicId = '';
    let autoTopic = true;        // argomento scelto dal contesto (non dall'utente)
    let cycle = 0;
    let tour = null;             // { topic, steps, i, el, token }
    let tourSeq = 0;             // ogni passo/tour ha il suo numero: un passo superato da un altro si ferma
    let pos = { x: -200, y: -200 };
    let lastSide = 'left';
    let navigating = 0;          // l'assistente sta cambiando scheda (non e' un cambio dell'utente)
    let serverPrefKnown = HOST !== 'suite';
    let autoShown = false;
    let blinkTimer = 0;
    let rafPending = false;
    let lastCtxKey = '';

    // ------------------------------------------------------------------ costruzione del DOM
    function el(tag, attrs, ...kids) {
        const n = doc.createElement(tag);
        Object.entries(attrs || {}).forEach(([k, v]) => {
            if (v === undefined || v === null || v === false) return;
            if (k === 'class') n.className = v;
            else if (k === 'text') n.textContent = v;
            else if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
            else n.setAttribute(k, v === true ? '' : v);
        });
        kids.forEach(c => { if (c) n.append(c); });
        return n;
    }
    function svg(tag, attrs) {
        const n = doc.createElementNS(SVGNS, tag);
        Object.entries(attrs || {}).forEach(([k, v]) => n.setAttribute(k, v));
        return n;
    }

    // Occhialoni: montatura indigo/ciano, lenti lucide con riflesso, occhi con palpebre, sopracciglia e sorriso
    function buildGlasses(small) {
        const s = svg('svg', { viewBox: '0 0 168 100', class: small ? 'ga-mini' : 'ga-glasses', 'aria-hidden': 'true', focusable: 'false' });
        const p = small ? 'gaM' : 'gaG';
        const defs = svg('defs');
        const frame = svg('linearGradient', { id: p + 'Frame', x1: '0', y1: '0', x2: '1', y2: '1' });
        frame.append(svg('stop', { offset: '0', 'stop-color': '#a5b4fc' }), svg('stop', { offset: '.5', 'stop-color': '#6366f1' }),
            svg('stop', { offset: '1', 'stop-color': '#22d3ee' }));
        const lens = svg('radialGradient', { id: p + 'Lens', cx: '.35', cy: '.3', r: '.85' });
        lens.append(svg('stop', { offset: '0', 'stop-color': '#1e3a5f', 'stop-opacity': '.92' }),
            svg('stop', { offset: '1', 'stop-color': '#0b1024', 'stop-opacity': '.96' }));
        const iris = svg('radialGradient', { id: p + 'Iris', cx: '.4', cy: '.35', r: '.7' });
        iris.append(svg('stop', { offset: '0', 'stop-color': '#67e8f9' }), svg('stop', { offset: '1', 'stop-color': '#4f46e5' }));
        defs.append(frame, lens, iris);
        [['L', 43], ['R', 125]].forEach(([side, cx]) => {
            const cp = svg('clipPath', { id: p + 'Eye' + side });
            cp.append(svg('ellipse', { cx: String(cx), cy: '52', rx: '18', ry: '20' }));
            defs.append(cp);
        });
        s.append(defs);
        const stroke = `url(#${p}Frame)`;
        // stanghette e ponte
        s.append(svg('path', { d: 'M12 40 L2 30', stroke, 'stroke-width': '6', 'stroke-linecap': 'round', fill: 'none' }),
            svg('path', { d: 'M156 40 L166 30', stroke, 'stroke-width': '6', 'stroke-linecap': 'round', fill: 'none' }),
            svg('path', { d: 'M76 44 Q84 33 92 44', stroke, 'stroke-width': '6', 'stroke-linecap': 'round', fill: 'none' }));
        if (!small) {
            s.append(svg('path', { class: 'ga-brow-l', d: 'M22 16 Q43 5 64 13', stroke: '#c7d2fe', 'stroke-width': '5', 'stroke-linecap': 'round', fill: 'none' }),
                svg('path', { class: 'ga-brow-r', d: 'M104 13 Q125 5 146 16', stroke: '#c7d2fe', 'stroke-width': '5', 'stroke-linecap': 'round', fill: 'none' }));
        }
        [['L', 10, 43], ['R', 92, 125]].forEach(([side, x, cx]) => {
            s.append(svg('rect', { x: String(x), y: '24', width: '66', height: '56', rx: '24', fill: `url(#${p}Lens)`, stroke, 'stroke-width': '7' }));
            const eye = svg('g', { 'clip-path': `url(#${p}Eye${side})` });
            eye.append(svg('ellipse', { cx: String(cx), cy: '52', rx: '18', ry: '20', fill: '#f8fafc' }));
            const pupil = svg('g', { class: 'ga-pupil' });
            pupil.append(svg('circle', { cx: String(cx), cy: '54', r: '10', fill: `url(#${p}Iris)` }),
                svg('circle', { cx: String(cx), cy: '54', r: '5', fill: '#020617' }),
                svg('circle', { cx: String(cx - 3.5), cy: '50.5', r: '2.4', fill: '#ffffff' }));
            eye.append(pupil);
            if (!small) eye.append(svg('rect', { class: 'ga-lid', x: String(cx - 20), y: '31', width: '40', height: '43', fill: '#312e81' }));
            s.append(eye);
            s.append(svg('path', { class: 'ga-shine', d: `M${x + 9} 44 L${x + 22} 31`, stroke: '#ffffff', 'stroke-opacity': '.55',
                'stroke-width': '4', 'stroke-linecap': 'round', fill: 'none' }),
                svg('path', { class: 'ga-shine', d: `M${x + 10} 56 L${x + 15} 51`, stroke: '#ffffff', 'stroke-opacity': '.35',
                    'stroke-width': '3', 'stroke-linecap': 'round', fill: 'none' }));
        });
        if (!small) s.append(svg('path', { class: 'ga-mouth', d: 'M72 88 Q84 97 96 88', stroke: '#a5b4fc', 'stroke-width': '4', 'stroke-linecap': 'round', fill: 'none' }));
        return s;
    }

    const root = el('div', { class: 'ga-root', id: 'gaRoot', hidden: true });
    const ring = el('div', { class: 'ga-ring', id: 'gaRing', hidden: true, 'aria-hidden': 'true' });
    const charX = el('button', { type: 'button', class: 'ga-char-x', id: 'gaCharX', text: '×' });
    const arrowSvg = svg('svg', { viewBox: '0 0 30 18', 'aria-hidden': 'true' });
    arrowSvg.append(svg('path', { d: 'M2 9 H20', stroke: '#22d3ee', 'stroke-width': '3.5', 'stroke-linecap': 'round', fill: 'none' }),
        svg('path', { d: 'M17 2 L28 9 L17 16 Z', fill: '#22d3ee' }));
    const arrow = el('div', { class: 'ga-arrow', 'aria-hidden': 'true' }, arrowSvg);
    const body = el('div', { class: 'ga-body', id: 'gaBody' }, buildGlasses(false));
    const bob = el('div', { class: 'ga-bob' }, body);
    const char = el('div', { class: 'ga-char', id: 'gaChar', 'aria-hidden': 'false' }, arrow, bob, charX);
    const kicker = el('span', { class: 'ga-kicker', id: 'gaKicker' });
    const count = el('span', { class: 'ga-count', id: 'gaCount', hidden: true });
    const xBtn = el('button', { type: 'button', class: 'ga-x', id: 'gaClose', text: '×' });
    const title = el('h2', { class: 'ga-title', id: 'gaTitle' });
    const textBody = el('span', { id: 'gaTextBody' });
    const kbLink = el('a', { class: 'ga-kb', id: 'gaKb', href: '/guide' });
    const text = el('p', { class: 'ga-text', id: 'gaText' }, textBody, doc.createTextNode(' '), kbLink);
    const related = el('div', { class: 'ga-related', id: 'gaRelated' });
    const actions = el('div', { class: 'ga-actions', id: 'gaActions' });
    const bubble = el('div', { class: 'ga-bubble', id: 'gaBubble', role: 'dialog', 'aria-modal': 'false', 'aria-labelledby': 'gaTitle',
        'aria-describedby': 'gaTextBody', hidden: true }, el('div', { class: 'ga-head' }, kicker, count, xBtn), title, text, related, actions);
    const live = el('div', { class: 'ga-sr', 'aria-live': 'polite', id: 'gaLive' });
    root.append(ring, char, bubble, live);
    const launch = el('button', { type: 'button', class: 'ga-launch', id: 'gaLaunch', 'aria-pressed': 'false', hidden: true }, buildGlasses(true));

    // ------------------------------------------------------------------ utilita' della pagina
    function vw() { return doc.documentElement.clientWidth || window.innerWidth; }
    function vh() { return doc.documentElement.clientHeight || window.innerHeight; }
    function currentTab() { const t = doc.body.dataset.tab; return TABS.includes(t) ? t : 'harness'; }
    function engineState() {
        const dot = doc.getElementById('statusDot');
        if (!dot) return 'remote';
        if (dot.classList.contains('running')) return 'running';
        if (dot.classList.contains('loading')) return 'loading';
        return 'stopped';
    }
    function hostOk(h) {
        if (!h) return true;
        const list = Array.isArray(h) ? h : [h];
        return list.some(x => x === HOST || (x === 'remote' && IS_REMOTE));
    }
    function topicOk(t) { return t && hostOk(t.hosts); }
    function blocked() {
        const modal = doc.getElementById('settingsModal');
        if (modal && !modal.hidden) return true;
        if (IS_REMOTE) {
            const app = doc.getElementById('rcApp');
            if (!app || app.hidden) return true;
        }
        return false;
    }
    function isVisible(n) {
        if (!n || !n.isConnected) return false;
        const r = n.getBoundingClientRect();
        if (r.width < 2 || r.height < 2) return false;
        const cs = getComputedStyle(n);
        return cs.visibility !== 'hidden' && cs.display !== 'none' && Number(cs.opacity) > 0.05;
    }
    // elementi che restano nascosti in questa configurazione (es. sezioni solo del client), a prescindere dalla scheda
    function permanentlyHidden(n) {
        for (let a = n; a && a !== doc.body; a = a.parentElement) {
            if (a.matches('.view, .rc-view, .settings-pane, [data-view]')) return false;
            if (a.hidden && !a.matches('#harnessRoot *')) return true;
            if (getComputedStyle(a).display === 'none' && !a.matches('#harnessRoot *')) return true;
        }
        return false;
    }
    function queryStep(st) {
        for (const s of st.sel) {
            let n = null;
            try { n = doc.querySelector(s); } catch (e) { n = null; }
            if (n && st.up) n = n.closest(st.up) || n;
            if (n) return n;
        }
        return null;
    }
    function stepPossible(st) {
        if (!hostOk(st.host)) return false;
        const n = queryStep(st);
        return Boolean(n) && !permanentlyHidden(n);
    }
    function typingIn(t) {
        return Boolean(t && t.closest && t.closest('input, textarea, select, [contenteditable="true"], [contenteditable=""]'));
    }

    // ------------------------------------------------------------------ preferenza enable_assistant
    function readLocal() {
        try { const v = localStorage.getItem(LS_KEY); return v === null ? null : v !== '0'; } catch (e) { return null; }
    }
    function writeLocal(v) { try { localStorage.setItem(LS_KEY, v ? '1' : '0'); } catch (e) { /* archivio non disponibile */ } }
    function toggles() { return ['enable_assistant', 'rcAssistantToggle'].map(id => doc.getElementById(id)).filter(Boolean); }
    async function persist(v) {
        writeLocal(v);
        try {
            if (HOST === 'suite') {
                if (window.GermanoAssistantHost && typeof window.GermanoAssistantHost.persist === 'function') {
                    return await window.GermanoAssistantHost.persist(v);
                }
                const r = await fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ enable_assistant: v }) });
                return r.ok;
            }
            if (HOST === 'client') {
                const r = await fetch('/client/prefs', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ enable_assistant: v }) });
                return r.ok;
            }
        } catch (e) { /* resta la scelta del browser */ }
        return true;    // Remote Control dal browser: preferenza di questo dispositivo (localStorage)
    }
    function applyPref(v, source) {
        const on = v !== false;
        const was = enabled;
        enabled = on;
        writeLocal(on);
        if (source === 'server') serverPrefKnown = true;
        toggles().forEach(t => { t.checked = on; });
        launch.hidden = !on;
        if (!on) { hide(true); return; }
        if (source === 'user' && !was) { closed = false; show({ reason: 'user' }); return; }
        if (source === 'server' && !was && !closed && autoShown) show({ reason: 'auto' });
        scheduleAuto();
    }

    // ------------------------------------------------------------------ contesto e domanda
    function contextTopics() {
        const tab = currentTab();
        let ids = (CONTEXT_TOPICS[tab] || CONTEXT_TOPICS.harness).slice();
        if (HOST === 'suite' && tab === 'harness' && engineState() === 'stopped') ids = ['engine'].concat(ids.filter(i => i !== 'engine'));
        else ids = ids.filter(i => i !== 'engine');
        return ids.filter(i => topicOk(BY_ID[i]));
    }
    function ctxKey() { return currentTab() + '|' + engineState(); }
    function pickAuto() {
        const ids = contextTopics();
        topicId = ids[0] || 'chat';
        autoTopic = true;
        cycle = 0;
    }
    function allTopicIds() { return TOPICS.filter(topicOk).map(t => t.id); }

    // ------------------------------------------------------------------ disegno del fumetto
    function button(label, cls, onclick, id) {
        return el('button', { type: 'button', class: 'ga-btn ' + (cls || ''), id, text: label, onclick });
    }
    function setKb(anchor, q) {
        kbLink.textContent = tr(UI.kb);
        kbLink.dataset.anchor = anchor || '';
        kbLink.dataset.q = q || '';
        kbLink.href = `/guide?lang=${lang()}` + (anchor ? `#${anchor}` : '');
    }
    function announce(s) { live.textContent = ''; setTimeout(() => { live.textContent = s; }, 30); }
    function renderAsk() {
        const t = BY_ID[topicId] || BY_ID.chat;
        mode = 'ask';
        kicker.textContent = '👓 ' + tr(UI.name);
        count.hidden = true;
        title.textContent = tr(t.title);
        textBody.textContent = tr(t.q);
        setKb(t.kb);
        related.replaceChildren();
        const ctx = contextTopics();
        const others = ctx.concat(allTopicIds().filter(i => !ctx.includes(i))).filter(i => i !== t.id).slice(0, 3);
        if (others.length) {
            related.append(el('span', { class: 'ga-related-label', text: tr(UI.related) }));
            others.forEach(id => related.append(el('button', { type: 'button', class: 'ga-chip', 'data-topic': id, text: tr(BY_ID[id].title),
                onclick: () => { topicId = id; autoTopic = false; renderAsk(); placeHome(false); } })));
        }
        related.hidden = !others.length;
        actions.replaceChildren(
            button(tr(UI.show), 'ga-btn-primary', () => startTour(topicId), 'gaShow'),
            button(tr(UI.another), '', nextSuggestion, 'gaAnother'));
        char.classList.add('is-asking');
        char.classList.remove('is-touring', 'has-target');
        announce(tr(t.title) + '. ' + tr(t.q));
    }
    function nextSuggestion() {
        const ctx = contextTopics();
        const order = ctx.concat(allTopicIds().filter(i => !ctx.includes(i)));
        const i = order.indexOf(topicId);
        topicId = order[(i + 1) % order.length];
        autoTopic = false;
        renderAsk();
        placeHome(false);
    }
    function renderStep() {
        const st = tour.steps[tour.i];
        const n = tour.steps.length;
        const shownIdx = tour.i + 1;
        kicker.textContent = '👓 ' + tr(tour.topic.title);
        count.hidden = false;
        count.textContent = tr(UI.step).replace('%i', String(shownIdx)).replace('%n', String(n));
        title.textContent = tr(tour.topic.title);
        textBody.textContent = tr(st.text);
        setKb(st.kb || tour.topic.kb);
        related.hidden = true;
        related.replaceChildren();
        const last = tour.i >= n - 1;
        actions.replaceChildren(
            button(tr(UI.back), '', () => goStep(-1), 'gaBack'),
            el('span', { class: 'ga-spacer' }),
            button(last ? tr(UI.done) : tr(UI.next), 'ga-btn-primary', () => (last ? finishTour() : goStep(1)), 'gaNext'));
        actions.querySelector('#gaBack').disabled = tour.i === 0;
        announce(count.textContent + '. ' + tr(st.text));
    }
    function renderNotHere(t) {
        mode = 'ask';
        kicker.textContent = '👓 ' + tr(UI.name);
        count.hidden = true;
        title.textContent = tr(t.title);
        textBody.textContent = tr(UI.notHere);
        setKb(t.kb);
        related.hidden = true;
        actions.replaceChildren(button(tr(UI.another), 'ga-btn-primary', () => { nextSuggestion(); }, 'gaAnother'));
        announce(tr(UI.notHere));
    }
    function renderLang() {
        const l = tr(UI.close);
        xBtn.setAttribute('aria-label', l); xBtn.title = l;
        charX.setAttribute('aria-label', l); charX.title = l;
        launch.setAttribute('aria-label', tr(UI.launch)); launch.title = tr(UI.launch);
        bubble.setAttribute('aria-label', tr(UI.dialog));
        if (!open) return;
        if (mode === 'tour' && tour) renderStep(); else if (mode === 'done') renderDone(); else renderAsk();
        requestReposition();
    }

    // ------------------------------------------------------------------ posizione, salti, sguardo
    function cw() { return char.offsetWidth || 112; }
    function ch() { return char.offsetHeight || 68; }
    function setCharPos(x, y) { pos = { x, y }; char.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px)`; }
    function homeXY() {
        let x = vw() - cw() - 22;
        let y = vh() - ch() - 24;
        const comp = doc.querySelector('#harnessRoot .hx-composer');
        if (comp && isVisible(comp) && currentTab() === 'harness') {
            const r = comp.getBoundingClientRect();
            if (x < r.right && x + cw() > r.left && y + ch() > r.top) y = Math.max(8, r.top - ch() - 14);
        }
        return { x: clamp(x, 8, vw() - cw() - 8), y: clamp(y, 8, vh() - ch() - 8) };
    }
    function placeFor(r) {
        const W = vw(), Hh = vh(), w = cw(), h = ch(), gap = 16;
        const roomR = W - r.right - gap - 8 >= w;
        const roomL = r.left - gap - 8 >= w;
        let side = null, x, y;
        if (roomR && roomL) side = lastSide === 'right' ? 'left' : 'right';      // si alterna: un salto a destra, uno a sinistra
        else if (roomR) side = 'right';
        else if (roomL) side = 'left';
        if (side) {
            x = side === 'right' ? r.right + gap : r.left - gap - w;
            y = r.top + Math.min(r.height, 160) / 2 - h / 2;      // bersagli alti: accanto alla parte alta
        } else {
            const cx = r.left + r.width / 2;
            side = lastSide === 'right' ? 'left' : 'right';
            x = side === 'right' ? Math.min(r.right - w * 0.4, cx + w * 0.2) : Math.max(r.left - w * 0.6, cx - w * 1.2);
            if (r.top - gap - h >= 8) y = r.top - gap - h;
            else if (r.bottom + gap + h <= Hh - 8) y = r.bottom + gap;
            else { // bersaglio grande (es. la Guida): dentro, nell'angolo in alto
                y = Math.max(r.top, 0) + 18;
                x = side === 'right' ? Math.min(r.right, W) - w - 22 : Math.max(r.left, 0) + 22;
            }
        }
        return { x: clamp(x, 8, W - w - 8), y: clamp(y, 8, Hh - h - 8), side };
    }
    function lookAt(r) {
        if (!r) { char.style.setProperty('--ga-lx', '0px'); char.style.setProperty('--ga-ly', '0px'); return; }
        const cx = pos.x + cw() / 2, cy = pos.y + ch() / 2;
        const tx = clamp(cx, r.left, r.right), ty = clamp(cy, r.top, r.bottom);
        const tx2 = (tx === cx && ty === cy) ? r.left + r.width / 2 : tx;
        const ty2 = (tx === cx && ty === cy) ? r.top + r.height / 2 : ty;
        const dx = tx2 - cx, dy = ty2 - cy;
        const d = Math.hypot(dx, dy) || 1;
        char.style.setProperty('--ga-lx', (dx / d * 6).toFixed(1) + 'px');
        char.style.setProperty('--ga-ly', (dy / d * 5).toFixed(1) + 'px');
        char.style.setProperty('--ga-angle', (Math.atan2(dy, dx) * 180 / Math.PI).toFixed(1) + 'deg');
        char.classList.toggle('face-left', dx < 0);
        char.classList.toggle('face-right', dx >= 0);
    }
    function jumpTo(x, y) {
        const from = { x: pos.x, y: pos.y };
        const dist = Math.hypot(x - from.x, y - from.y);
        const dir = x >= from.x ? 1 : -1;
        char.classList.toggle('face-left', dir < 0);
        char.classList.toggle('face-right', dir > 0);
        setCharPos(x, y);
        if (reduced() || dist < 4 || !char.animate || from.x < -100) return Promise.resolve();
        const hgt = Math.min(170, 46 + dist * 0.28);
        const frames = [];
        const N = 14;
        for (let i = 0; i <= N; i++) {
            const t = i / N;
            const px = from.x + (x - from.x) * t;
            const py = from.y + (y - from.y) * t - 4 * hgt * t * (1 - t);
            const rot = dir * Math.sin(Math.PI * t) * 18;     // si inclina verso la direzione del salto
            frames.push({ transform: `translate(${px.toFixed(1)}px, ${py.toFixed(1)}px) rotate(${rot.toFixed(1)}deg)` });
        }
        const duration = Math.round(clamp(420 + dist * 0.55, 480, 950));
        body.animate([{ transform: 'scale(1.14, .82)' }, { transform: 'scale(.9, 1.12)', offset: .2 }, { transform: 'scale(1, 1)', offset: .75 },
            { transform: 'scale(1.12, .86)', offset: .9 }, { transform: 'scale(1, 1)' }], { duration, easing: 'ease-out' });
        const anim = char.animate(frames, { duration, easing: 'cubic-bezier(.35, .05, .45, 1)' });
        return anim.finished.then(() => undefined, () => undefined);
    }
    function overlap(a, b) {
        const w = Math.min(a.r, b.r) - Math.max(a.l, b.l), h = Math.min(a.b, b.b) - Math.max(a.t, b.t);
        return w > 0 && h > 0 ? w * h : 0;
    }
    function placeBubble(target) {
        const bw = bubble.offsetWidth || 340, bh = bubble.offsetHeight || 180, W = vw(), Hh = vh(), m = 8, g = 12;
        const c = { l: pos.x, t: pos.y, r: pos.x + cw(), b: pos.y + ch() };
        const tr0 = target ? { l: target.left - 6, t: target.top - 6, r: target.right + 6, b: target.bottom + 6 } : null;
        const cands = [
            [c.r - bw, c.t - bh - g], [c.l, c.t - bh - g], [c.r - bw, c.b + g], [c.l, c.b + g],
            [c.r + g, c.t + ch() / 2 - bh / 2], [c.l - bw - g, c.t + ch() / 2 - bh / 2],
            [c.l + cw() / 2 - bw / 2, c.t - bh - g], [c.l + cw() / 2 - bw / 2, c.b + g]
        ];
        let best = null;
        cands.forEach(([x0, y0], idx) => {
            const x = clamp(x0, m, W - bw - m), y = clamp(y0, m, Hh - bh - m);
            const box = { l: x, t: y, r: x + bw, b: y + bh };
            const cost = Math.abs(x - x0) + Math.abs(y - y0) + (tr0 ? overlap(box, tr0) / 40 : 0) + overlap(box, c) / 25 + idx;
            if (!best || cost < best.cost) best = { x, y, cost };
        });
        bubble.style.left = Math.round(best.x) + 'px';
        bubble.style.top = Math.round(best.y) + 'px';
    }
    function placeRing(r) {
        if (!r) { ring.hidden = true; return; }
        const pad = 6;
        ring.hidden = false;
        ring.style.left = Math.round(r.left - pad) + 'px';
        ring.style.top = Math.round(r.top - pad) + 'px';
        ring.style.width = Math.round(r.width + pad * 2) + 'px';
        ring.style.height = Math.round(r.height + pad * 2) + 'px';
    }
    function placeHome(animate) {
        const p = homeXY();
        if (animate) jumpTo(p.x, p.y); else setCharPos(p.x, p.y);
        lookAt(null);
        placeRing(null);
        placeBubble(null);
    }
    function requestReposition() {
        if (rafPending || !open) return;
        rafPending = true;
        requestAnimationFrame(() => {
            rafPending = false;
            if (!open) return;
            if (mode === 'tour' && tour && tour.el && !tour.moving) {
                if (!tour.el.isConnected) { placeRing(null); return; }
                const r = tour.el.getBoundingClientRect();
                const p = placeFor(Object.assign({}, { left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height }));
                setCharPos(p.x, p.y);
                placeRing(r);
                lookAt(r);
                placeBubble(r);
            } else if (mode !== 'tour') {
                placeHome(false);
            }
        });
    }

    // ------------------------------------------------------------------ mostra / nascondi
    function startBlinking() {
        clearTimeout(blinkTimer);
        const loop = () => {
            blinkTimer = setTimeout(() => {
                if (open && !reduced()) {
                    char.classList.add('is-blink');
                    setTimeout(() => char.classList.remove('is-blink'), 230);
                }
                loop();
            }, 2600 + Math.random() * 3400);
        };
        loop();
    }
    function show(opts = {}) {
        if (!enabled) return;
        if (blocked()) { suspended = true; return; }
        mount();
        const wasOpen = open;
        open = true;
        suspended = false;
        root.hidden = false;
        bubble.hidden = false;
        launch.setAttribute('aria-pressed', 'true');
        if (!wasOpen) {
            if (!opts.keepTopic) pickAuto();
            lastCtxKey = ctxKey();
            renderAsk();
            const p = homeXY();
            setCharPos(p.x, p.y);
            lookAt(null);
            placeBubble(null);
            if (!reduced()) {
                char.classList.add('is-entering');
                setTimeout(() => char.classList.remove('is-entering'), 800);
            }
            startBlinking();
        }
        requestReposition();
        if (opts.reason === 'user') setTimeout(() => { const b = doc.getElementById('gaShow'); if (b) b.focus({ preventScroll: true }); }, 60);
    }
    function hide(fromPref) {
        endTour();
        open = false;
        root.hidden = true;
        bubble.hidden = true;
        placeRing(null);
        launch.setAttribute('aria-pressed', 'false');
        clearTimeout(blinkTimer);
        if (!fromPref) closed = true;
    }
    function closeByUser() {
        const hadFocus = root.contains(doc.activeElement);
        hide(false);
        if (hadFocus && !launch.hidden) launch.focus({ preventScroll: true });
    }

    // ------------------------------------------------------------------ cambio di scheda e Guida
    async function clickTab(tab) {
        if (currentTab() === tab) return;
        const b = doc.querySelector(`.main-tab[data-tab="${tab}"]`) || doc.querySelector(`.rc-tabs [data-tab="${tab}"]`);
        if (!b) return;
        navigating++;
        try { b.click(); } finally { setTimeout(() => { navigating = Math.max(0, navigating - 1); }, 400); }
        await sleep(260);
    }
    async function clickPane(pane) {
        if (HOST !== 'suite' || !pane) return;
        const link = doc.querySelector(`.settings-link[data-pane="${pane}"]`);
        if (link && !link.classList.contains('active')) { link.click(); await sleep(220); }
    }
    function guideFrame() { return doc.getElementById('guideFrame') || doc.getElementById('rcGuideFrame'); }
    function sendToGuide(msg) {
        const frame = guideFrame();
        if (!frame) return;
        const deadline = Date.now() + 9000;
        const tick = () => {
            let ready = false;
            try {
                const w = frame.contentWindow;
                const want = (frame.getAttribute('src') || '').split('#')[0];
                ready = Boolean(w && w.GermanoKB && w.GermanoKB.ready && w.document.readyState === 'complete' && want &&
                    w.location.href.indexOf(want) >= 0);
            } catch (e) { ready = false; }
            if (ready) { frame.contentWindow.postMessage(msg, window.location.origin); return; }
            if (Date.now() < deadline) setTimeout(tick, 120);
        };
        setTimeout(tick, 80);
    }
    async function openKB(anchor, q) {
        if (mode === 'tour') endTour();
        await clickTab('guide');
        const msg = { type: 'germano-kb', lang: lang() };
        if (anchor) msg.anchor = anchor;
        if (q) msg.q = q;
        sendToGuide(msg);
        if (open) { pickAuto(); topicId = 'kb'; renderAsk(); placeHome(true); }
    }

    // ------------------------------------------------------------------ tour guidato
    function startTour(id) {
        const t = BY_ID[id];
        if (!t) return;
        endTour();
        const steps = topicOk(t) ? t.steps.filter(stepPossible) : [];
        if (!steps.length) { topicId = id; renderNotHere(t); placeHome(false); return; }
        topicId = id;
        autoTopic = false;
        tour = { topic: t, steps, i: 0, el: null, token: 0, moving: false };
        mode = 'tour';
        char.classList.remove('is-asking');
        char.classList.add('is-touring');
        showStep(0, 1);
    }
    function endTour() {
        tourSeq++;
        tour = null;
        if (mode === 'tour') mode = 'ask';
        placeRing(null);
        char.classList.remove('is-touring', 'has-target');
    }
    function goStep(delta) { if (tour) showStep(tour.i + delta, delta >= 0 ? 1 : -1); }
    async function waitFor(st, ms) {
        const end = Date.now() + ms;
        for (;;) {
            const n = queryStep(st);
            if (n && isVisible(n)) return n;
            if (Date.now() > end) return null;
            await sleep(100);
        }
    }
    async function settleScroll(n) {
        let last = null;
        const end = Date.now() + 1100;
        while (Date.now() < end) {
            await new Promise(r => requestAnimationFrame(r));
            const r = n.getBoundingClientRect();
            if (last && Math.abs(r.top - last.top) < 0.5 && Math.abs(r.left - last.left) < 0.5) return;
            last = r;
        }
    }
    async function showStep(i, dir) {
        if (!tour) return;
        const token = ++tourSeq;
        tour.token = token;
        let idx = i;
        while (tour && idx >= 0 && idx < tour.steps.length) {
            const st = tour.steps[idx];
            tour.moving = true;
            bubble.classList.add('is-hiding');
            if (st.tab) await clickTab(st.tab);
            if (st.pane) await clickPane(st.pane);
            if (!tour || token !== tour.token) return;
            const n = await waitFor(st, 1600);
            if (!tour || token !== tour.token) return;
            if (!n) { idx += dir; continue; }
            const r0 = n.getBoundingClientRect();
            const tall = r0.height > vh() * 0.7;
            if (r0.left < 0 || r0.right > vw() || (tall ? (r0.top < 0 || r0.top > vh() * 0.35) : (r0.top < 0 || r0.bottom > vh()))) {
                // bersagli alti: si porta in vista la parte alta; gli altri al centro
                n.scrollIntoView({ behavior: reduced() ? 'auto' : 'smooth', block: tall ? 'start' : 'center', inline: 'nearest' });
                await settleScroll(n);
            }
            if (!tour || token !== tour.token) return;
            tour.i = idx;
            tour.el = n;
            const r = n.getBoundingClientRect();
            const p = placeFor(r);
            lastSide = p.side;
            placeRing(r);
            char.classList.add('has-target');
            await jumpTo(p.x, p.y);
            if (!tour || token !== tour.token) return;
            tour.moving = false;
            const r2 = n.getBoundingClientRect();
            placeRing(r2);
            lookAt(r2);
            renderStep();
            placeBubble(r2);
            bubble.classList.remove('is-hiding');
            if (st.kbq) sendToGuide({ type: 'germano-kb', q: tr(st.kbq), lang: lang() });
            if (root.contains(doc.activeElement) || doc.activeElement === doc.body) {
                const nb = doc.getElementById('gaNext');
                if (nb) nb.focus({ preventScroll: true });
            }
            return;
        }
        if (!tour) return;
        tour.moving = false;
        bubble.classList.remove('is-hiding');
        if (idx >= tour.steps.length) finishTour();
        else showStep(0, 1);
    }
    function renderDone() {
        kicker.textContent = '👓 ' + tr(UI.name);
        count.hidden = true;
        title.textContent = tr(UI.bravo);
        textBody.textContent = tr(UI.bravoText);
        const t = BY_ID[topicId];
        setKb(t ? t.kb : 'kb-assistente');
        related.hidden = true;
        actions.replaceChildren(
            button(tr(UI.again), '', () => startTour(topicId), 'gaAgain'),
            button(tr(UI.another), 'ga-btn-primary', nextSuggestion, 'gaAnother'));
        announce(tr(UI.bravo) + ' ' + tr(UI.bravoText));
    }
    function finishTour() {
        const id = tour ? tour.topic.id : topicId;
        endTour();
        topicId = id;
        mode = 'done';
        char.classList.remove('is-touring', 'has-target');
        char.classList.add('is-happy');
        if (!reduced()) {
            char.classList.add('is-celebrating');
            setTimeout(() => char.classList.remove('is-celebrating'), 1150);
        }
        setTimeout(() => char.classList.remove('is-happy'), 2600);
        renderDone();
        const p = homeXY();
        jumpTo(p.x, p.y).then(() => { lookAt(null); placeBubble(null); });
        placeBubble(null);
        bubble.classList.remove('is-hiding');
    }

    // ------------------------------------------------------------------ avvio automatico e osservatori
    let autoTimer = 0;
    function scheduleAuto() {
        if (autoShown || closed || !enabled) return;
        clearTimeout(autoTimer);
        autoTimer = setTimeout(function tryShow() {
            if (autoShown || closed || !enabled) return;
            if (!serverPrefKnown && Date.now() - startedAt < 3500) { autoTimer = setTimeout(tryShow, 250); return; }
            if (blocked()) { autoTimer = setTimeout(tryShow, 500); return; }
            autoShown = true;
            show({ reason: 'auto' });
        }, 1100);
    }
    function onContextChange() {
        if (!enabled) return;
        if (blocked()) {
            if (open) { suspended = true; open = false; root.hidden = true; bubble.hidden = true; endTour(); placeRing(null); }
            return;
        }
        if (suspended && !closed) { suspended = false; show({ reason: 'auto' }); return; }
        if (!open) return;
        const key = ctxKey();
        if (key === lastCtxKey) return;
        const tabChanged = key.split('|')[0] !== lastCtxKey.split('|')[0];
        lastCtxKey = key;
        if (mode === 'tour') {
            if (navigating || (tour && tour.moving)) return;
            if (tabChanged) endTour(); else return;         // l'utente ha cambiato scheda durante il tour
        }
        if (mode === 'done' && !tabChanged) return;
        if (!tabChanged && !autoTopic) return;
        // aggiornamento discreto: nessun focus spostato, il fumetto cambia testo con una breve dissolvenza
        bubble.classList.add('is-hiding');
        setTimeout(() => {
            if (!open || mode === 'tour') return;
            pickAuto();
            renderAsk();
            placeHome(tabChanged);
            bubble.classList.remove('is-hiding');
        }, 180);
    }
    const startedAt = Date.now();
    let mounted = false;
    function mount() {
        if (mounted) return;
        mounted = true;
        doc.body.appendChild(root);
    }
    function mountLauncher() {
        const anchor = doc.querySelector('.topbar-controls .lang-switcher') || doc.querySelector('.rc-actions .rc-lang');
        if (anchor && anchor.parentNode) anchor.parentNode.insertBefore(launch, anchor);
        else doc.body.appendChild(launch);
    }

    function init() {
        mountLauncher();
        mount();
        renderLang();
        const local = readLocal();
        enabled = local === null ? true : local;
        toggles().forEach(t => {
            t.checked = enabled;
            t.addEventListener('change', async () => {
                const v = t.checked;
                applyPref(v, 'user');
                await persist(v);
            });
        });
        launch.hidden = !enabled;
        if (HOST === 'client') {
            fetch('/client/prefs', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).then(d => {
                if (d && typeof d.enable_assistant === 'boolean') applyPref(d.enable_assistant, 'server');
            }).catch(() => {});
        }
        launch.addEventListener('click', () => {
            if (open) { closeByUser(); return; }
            closed = false;
            show({ reason: 'user' });
        });
        xBtn.addEventListener('click', closeByUser);
        charX.addEventListener('click', e => { e.stopPropagation(); closeByUser(); });
        body.addEventListener('click', () => {
            if (reduced() || !body.animate) return;
            body.animate([{ transform: 'translateY(0) rotate(0)' }, { transform: 'translateY(-14px) rotate(-8deg)' },
                { transform: 'translateY(0) rotate(0)' }], { duration: 420, easing: 'ease-out' });
        });
        kbLink.addEventListener('click', e => {
            if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;   // apri in una nuova scheda: si lascia fare
            e.preventDefault();
            openKB(kbLink.dataset.anchor, kbLink.dataset.q);
        });
        doc.addEventListener('keydown', e => {
            if (!open || e.defaultPrevented) return;
            const inside = root.contains(e.target);
            if (e.key === 'Escape') {
                const modal = doc.getElementById('settingsModal');
                if (modal && !modal.hidden) return;
                // Esc chiude se il focus e' nell'assistente, durante un tour o quando nessun altro controllo ha il focus
                // (non ruba l'Esc ai menu dell'Harness o al campo in cui si sta scrivendo)
                const free = e.target === doc.body || e.target === doc.documentElement || !e.target.closest;
                if (inside || (mode === 'tour' && !typingIn(e.target)) || free) { e.preventDefault(); closeByUser(); }
            } else if (mode === 'tour' && tour && (inside || e.target === doc.body)) {
                if (e.key === 'ArrowRight') { e.preventDefault(); if (tour.i >= tour.steps.length - 1) finishTour(); else goStep(1); }
                else if (e.key === 'ArrowLeft' && tour.i > 0) { e.preventDefault(); goStep(-1); }
            }
        });
        window.addEventListener('resize', requestReposition);
        window.addEventListener('scroll', requestReposition, true);
        const mo = new MutationObserver(muts => {
            let langChanged = false;
            muts.forEach(m => { if (m.target === doc.documentElement && m.attributeName === 'lang') langChanged = true; });
            if (langChanged) renderLang();
            onContextChange();
        });
        mo.observe(doc.documentElement, { attributes: true, attributeFilter: ['lang'] });
        mo.observe(doc.body, { attributes: true, attributeFilter: ['data-tab'] });
        ['statusDot', 'settingsModal', 'rcApp'].forEach(id => {
            const n = doc.getElementById(id);
            if (n) mo.observe(n, { attributes: true, attributeFilter: ['class', 'hidden'] });
        });
        if (mq && mq.addEventListener) mq.addEventListener('change', requestReposition);
        scheduleAuto();
    }

    window.GermanoAssistant = {
        applyPref,
        show: () => { closed = false; show({ reason: 'user' }); },
        close: closeByUser,
        startTour: id => { closed = false; if (!open) show({ reason: 'user' }); startTour(id); },
        openKB,
        state: () => ({ enabled, open, closed, mode, topic: topicId, step: tour ? tour.i : -1,
            steps: tour ? tour.steps.length : 0, side: lastSide, x: Math.round(pos.x), y: Math.round(pos.y), host: HOST }),
        topics: () => TOPICS.map(t => ({ id: t.id, kb: t.kb, hosts: t.hosts || null,
            steps: t.steps.map(s => ({ sel: s.sel.slice(), up: s.up || '', host: s.host || '', tab: s.tab || '', pane: s.pane || '', kb: s.kb || '' })) }))
    };
    if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', init); else init();
})();
