# Vuska

Vuska e' un progetto per monitorare ed archivare i dati provenienti stazioni meteorologiche. Nasce con lo specifico intento di gestire delle stazioni di [Meteogargano](https://www.meteogargano.org), ma si presta a gestire reti meteorologiche di piccola e media scala.
Vuska gestisce autonomamente i dati senza appoggiarsi necessariamente a servizi esterni come Wunderground o Accuweather. Ma Vuska è tutt'altro che un sistema chiuso: attraverso una API restful e' possibile attingere o registrare dati con la massima flessibilita'.

Vuska nasce come naturale evoluzione di [meteonet](https://github.com/meteogargano/meteonet), progetto concepito con requisiti e tecnologie molto diverse da quelle attuali, sulla scorta dell'esperienza ormai piu' che ventennale di Meteogargano.

![Vuska Screenshot](screenshot.png)

Queste le caratteristiche principali:

### Backend e API
- **API RESTful completa** per l'inserimento e il recupero dei dati meteorologici con autenticazione multi-livello (API Key per stazioni, JWT per utenti)
- **Sistema di consolidamento dati** con aggregazioni automatiche a più livelli (15min, 1h, 12h, 1 giorno, 1 settimana, 1 mese)
- **Auto-fetch automatico** dei dati da stazioni remote tramite scheduler in background con parser estensibili per diversi formati
- **Architettura database multi-livello** con SQLite: database separati per metadati, misurazioni grezze e dati consolidati annuali
- **Sistema di autenticazione e autorizzazione** con ruoli (ROOT e EDITOR) e gestione permessi granulari
- **Import manuale dati** con supporto per parser personalizzabili (WeatherDisplay, Davis WeatherLink, ecc.)

### Frontend e Visualizzazione
- **Interfaccia web moderna** con mappa interattiva Leaflet per visualizzare le stazioni
- **Dashboard grafici** con D3.js per l'analisi dei trend temporali
- **Pagina misurazioni** con tabella filtrata e esportazione dati
- **Selettori avanzati** per parametri, stazioni e intervalli temporali
- **Design responsive** per desktop e mobile

### Amministrazione
- **Pannello di amministrazione web** (SQLAdmin) per la gestione completa di stazioni, utenti, sensori e configurazioni
- **Gestione stazioni** con metadati geografici, API key, sensori e change log hardware
- **Configurazione misure** con validazione min/max e tipi di aggregazione personalizzabili
- **Monitoraggio auto-fetch** con statistiche di successo/errori e stato scheduler

### Caratteristiche Tecniche
- **Validazione dati** tramite schema Pydantic con range min/max per ogni tipo di misura
- **Ottimizzazione performance** con indici database, query raw SQL e paginazione intelligente
- **Deployment Docker** con Docker Compose per setup rapido e portabile
- **Configurazione flessibile** tramite file .env per personalizzazione completa

## Limitazioni note

- **Frontend in JavaScript Vanilla**: L'attuale frontend è implementato in JavaScript vanilla con moduli ES6. Sebbene funzionale, una migrazione a un framework moderno (React, Vue, Svelte) migliorerebbe la manutenibilità e l'estendibilità del codice.

## Docker Setup

### Quick Start

1. Copia il file di configurazione:
```bash
cp .env.example .env
```

2. Genera una chiave segreta sicura e aggiornala nel file `.env`:
```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

3. Avvia l'applicazione:
```bash
docker-compose up -d
```

4. L'applicazione sarà disponibile su:
   - API: http://localhost:8000
   - Docs: http://localhost:8000/docs
   - Admin: http://localhost:8000/admin

### Gestione

```bash
# Visualizza i logs
docker-compose logs -f

# Ferma l'applicazione
docker-compose down

# Ricostruisci l'immagine dopo aver modificato le dipendenze
docker-compose build

# Riavvia l'applicazione
docker-compose restart
```

### Note Importanti

- I database sono salvati nella cartella `./data` che è montata come volume
- I file sorgenti in `./src` e `./static` sono montati come volumi read-only per il live reload durante lo sviluppo
- Modifica il file `.env` per configurare l'applicazione

## Installazione Manuale (senza Docker)

### Requisiti

- Python 3.10 o superiore
- pip (gestore pacchetti Python)

### Installazione

1. Clona il repository:
```bash
git clone <repository-url>
cd vuska
```

2. Crea e attiva un virtual environment (consigliato):
```bash
python -m venv venv
source venv/bin/activate  # Su Linux/macOS

3. Installa le dipendenze:
```bash
pip install -e .
```

4. Copia il file di configurazione e personalizzalo:
```bash
cp .env.example .env
```

5. Genera una chiave segreta sicura e aggiornala nel file `.env`:
```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

6. Crea le directory per i database:
```bash
mkdir -p data/yearly
```

### Avvio

Dopo l'installazione, puoi avviare l'applicazione in due modi:

**Metodo 1:**
```bash
vuska
```

**Metodo 2 - Usando uvicorn direttamente:**
```bash
uvicorn vuska.main:app --host 0.0.0.0 --port 8000 --reload
```

L'applicazione sarà disponibile su:
- Homepage: http://localhost:8000
- API: http://localhost:8000/apiV1
- Docs: http://localhost:8000/docs
- Admin: http://localhost:8000/admin
