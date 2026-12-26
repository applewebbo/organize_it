# Guida Rapida

Inizia ad usare Organize It in 5 minuti!

## Cos'è Organize It?

Organize It è un'applicazione web progettata per aiutarti a pianificare e organizzare i tuoi viaggi. Che tu stia pianificando un weekend fuori porta o un'avventura di un mese, Organize It ti aiuta a tenere traccia di:

- **Alloggi** (Stays)
- **Attività** (Experiences)
- **Ristoranti** (Meals)
- **Trasporti** (Transfers)
- **Link e note importanti**

## Concetti Fondamentali

### Viaggi

Un **Viaggio** è il contenitore principale per i tuoi piani di viaggio. Ogni viaggio ha:

- Date di inizio e fine
- Un'immagine di copertina
- Una collezione di giorni (generati automaticamente dalle date)
- Eventi organizzati per giorno

### Giorni

I **Giorni** vengono creati automaticamente in base alle date del viaggio. Ogni giorno può contenere:

- Più eventi (esperienze, pasti, trasferimenti)
- Un alloggio (stay)

### Eventi

Gli **Eventi** sono le attività nel tuo itinerario. Ci sono quattro tipi:

1. **Stays** - Hotel, appartamenti, ostelli
2. **Experiences** - Musei, tour, passeggiate, attrazioni
3. **Meals** - Ristoranti, caffè, esperienze culinarie
4. **Transfers** - Voli, treni, noleggi auto, spostamenti tra luoghi

## Il Tuo Primo Viaggio in 5 Minuti

### Passo 1: Crea un Account

1. Vai su [http://localhost:8000](http://localhost:8000)
2. Clicca su **Registrati**
3. Inserisci email e password
4. Verifica la tua email (in sviluppo, controlla la console)
5. Effettua il login

![Pagina di login con pulsante Entra con Google](../assets/screenshots/login.png)

!!! tip "Accedi con Google"
    Puoi anche saltare il form e usare **Entra con Google** nelle pagine di login
    e registrazione. L'email verificata da Google è considerata affidabile, quindi
    non serve una verifica email separata. Se hai già un account email/password con
    lo stesso indirizzo, l'accesso con Google viene collegato automaticamente.

### Passo 2: Crea il Tuo Primo Viaggio

1. Clicca su **Crea un nuovo viaggio**
2. Compila i dettagli:
   - Nome viaggio (es. "Weekend a Roma")
   - Destinazione (es. "Roma, Italia")
   - Data inizio
   - Data fine
   - Opzionale: Aggiungi immagine di copertina o cerca su Unsplash / Wikimedia Commons
3. Clicca su **Salva**

I giorni verranno creati automaticamente per ogni data del viaggio!

!!! tip "Due modi per creare un viaggio"
    Se hai configurato una tua chiave API per l'AI, **Crea un nuovo viaggio** apre un menu con due opzioni:

    - **Procedura standard** — il modulo unico descritto sopra
    - **Procedura guidata** — una procedura in tre passaggi che gestisce i viaggi a più tappe, propone un itinerario giorno per giorno con l'AI e cerca un alloggio per ogni tappa

    Scegli la procedura guidata per un viaggio ancora da organizzare. Vedi la [guida alla Procedura Guidata](../user-guide/wizard.md).

!!! info "Ottenere una chiave AI gratuita"
    Tutte le funzioni AI — procedura guidata compresa — richiedono **una tua chiave API**. Entrambi i provider supportati hanno un piano gratuito:

    - **Google Gemini** — crea una chiave su [aistudio.google.com/apikey](https://aistudio.google.com/apikey)
    - **Mistral AI** — crea una chiave su [console.mistral.ai/api-keys](https://console.mistral.ai/api-keys/)

    Incolla la chiave in **Impostazioni Account → Suggerimenti AI**. Le istruzioni passo passo sono nella [guida ai Suggerimenti AI](../user-guide/suggestions.md#ottenere-una-chiave-api-gratuita).

### Passo 3: Aggiungi un Alloggio

1. Vai al tuo viaggio
2. Nel riquadro **Dove Dormire**, clicca **+ Soggiorno** (puoi anche cercare su Stay22)
3. Inserisci i dettagli dell'alloggio:
   - Nome (es. "Hotel Colosseo")
   - Indirizzo
   - Orario check-in
   - Orario check-out
4. Clicca su **Salva**

!!! tip
    Gli alloggi possono coprire più giorni consecutivi. Basta impostare i giorni di inizio e fine!

### Passo 4: Aggiungi Attività

1. Clicca su **Aggiungi Esperienza**
2. Inserisci i dettagli:
   - Nome (es. "Visita al Colosseo")
   - Orario
   - Durata
   - Luogo
   - Note
3. Clicca su **Salva**

!!! tip "Inserisci i dati di base, poi arricchisci"
    Bastano un nome e un indirizzo per iniziare. Una volta salvato, clicca **Arricchisci** sulla scheda dell'alloggio o dell'evento per compilare automaticamente sito web, numero di telefono e orari di apertura da Google Places (richiede una chiave API Google Places). Vedi la [guida Esperienze](../user-guide/experiences.md#arricchimento-google-places) per i dettagli.

Ripeti per pasti e altre attività!

### Passo 5: Aggiungi Trasporti

1. Nel riquadro **Come Arrivare**, clicca **+ Aggiungi**
2. Scegli il tipo di trasferimento:
   - **Arrivo** - Per raggiungere il primo alloggio
   - **Partenza** - Per lasciare l'ultimo alloggio
3. Compila i dettagli:
   - Mezzo di trasporto (volo, treno, auto, ecc.)
   - Orari di partenza e arrivo
   - Note (numero di conferma, posto, ecc.)
4. Clicca su **Salva**

### Passo 6: Visualizza il Tuo Itinerario

Il tuo viaggio è ora organizzato! Puoi:

- Visualizzare tutti gli eventi nella scheda **Elenco** o **Mappa** (con filtri per giorno e tipo, clustering e selezione bidirezionale dei pin)
- Cliccare **Esplora & AI** nella pagina del viaggio (desktop) per la mappa a schermo intero con ricerca luoghi e suggerimenti AI
- Vedere gli eventi organizzati per giorno e cliccare su qualsiasi evento per i dettagli completi
- Modificare, riordinare o eliminare eventi secondo necessità
- Contrassegnare i viaggi preferiti con una stella

## Cosa Fare Dopo?

Ora che hai configurato il tuo primo viaggio, esplora:

- [Tutorial Il Tuo Primo Viaggio](first-trip.md) - Una guida dettagliata passo-passo
- [Guida Utente](../user-guide/trips.md) - Documentazione approfondita
- [Domande Frequenti](../faq.md) - Domande comuni

## Suggerimenti e Trucchi

!!! tip "Usa Google Places"
    Abilita l'API Google Places per compilare automaticamente i dettagli di ristoranti e attrazioni

!!! tip "Ricerca Immagine di Copertina"
    Cerca su Unsplash (con fallback su Wikimedia Commons) immagini di copertina direttamente dal modulo viaggio

!!! tip "Stati del Viaggio"
    I viaggi aggiornano automaticamente il loro stato in base alle date:
    - **Non Iniziato** - Viaggi futuri
    - **Imminente** - In partenza entro 30 giorni
    - **In Corso** - Attualmente in svolgimento
    - **Completato** - Viaggi passati
    - **Archiviato** - Archiviati manualmente

!!! tip "Eventi Non Associati"
    Puoi creare eventi senza assegnarli a un giorno. Appariranno nella sezione "Eventi Non Associati" e potranno essere assegnati in seguito.

## Serve Aiuto?

- Consulta le [Domande Frequenti](../faq.md) per domande comuni
- Leggi la [Guida Utente](../user-guide/trips.md) dettagliata
- Segnala problemi su [GitHub](https://github.com/applewebbo/organize_it/issues)

Buona pianificazione! ✈️
