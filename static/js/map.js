/**
 * Map management con Leaflet e marcatori colorati dinamici
 */

// Stato globale
let map = null;
let markers = [];
let stationsData = [];
let currentParameter = 'temperatura';
let autoRefreshInterval = null;

// Stato per vista grafico
let currentView = 'map';  // 'map' o 'chart'
let currentPeriod = 3;  // ore (default 3h)
let selectedStationIds = new Set();  // stazioni selezionate per grafico
let multiStationData = null;  // dati caricati da endpoint multi
let modalPeriodHours = 3;  // periodo per grafico nel modale

function measureTypeName(mt) {
    if (!mt) return '';
    return mt.name || `Tipo ${mt.id ?? ''}`;
}

function measureTypeKey(mt) {
    return (mt?.name || '').toString().toLowerCase();
}

function inferUnitFromLabel(label) {
    const lower = (label || '').toLowerCase();
    if (lower.includes('temp')) return '°C';
    if (lower.includes('umid')) return '%';
    if (lower.includes('press')) return 'hPa';
    if (lower.includes('pioggia') || lower.includes('rain')) return 'mm';
    if (lower.includes('vento') || lower.includes('wind')) return 'km/h';
    return '';
}

// Configurazione parametri meteo (globale per charts.js)
window.PARAM_CONFIG = {
    temperatura: {
        label: 'Temperatura (°C)',
        unit: '°C',
        min: -15,
        max: 40,
        colorStart: [0, 0, 139],      // blu scuro
        colorEnd: [255, 0, 255],      // magenta
        measureTypeMatch: ['temperatura', 'temp'],
        aggregationType: 'standard'
    },
    umidita: {
        label: 'Umidità (%)',
        unit: '%',
        min: 0,
        max: 100,
        colorStart: [200, 200, 200],  // grigio chiaro
        colorEnd: [0, 100, 200],      // blu
        measureTypeMatch: ['umidita', 'humidity', 'umidità'],
        aggregationType: 'standard'
    },
    pressione: {
        label: 'Pressione (hPa)',
        unit: 'hPa',
        min: 950,
        max: 1050,
        colorStart: [100, 100, 255],  // blu chiaro
        colorEnd: [255, 100, 100],    // rosso chiaro
        measureTypeMatch: ['pressione', 'pressure'],
        aggregationType: 'standard'
    },
    pioggia: {
        label: 'Pioggia (mm)',
        unit: 'mm',
        min: 0,
        max: 60,
        colorStart: [128, 128, 128],  // grigio
        colorEnd: [0, 0, 139],        // blu scuro
        measureTypeMatch: ['pioggia', 'rain', 'precipitazione', 'rainfall'],
        aggregationType: 'counter'  // Valori cumulativi - grafico a barre con incrementi
    },
    vento: {
        label: 'Vento (km/h)',
        unit: 'km/h',
        min: 0,
        max: 60,
        colorStart: [128, 128, 128],  // grigio
        colorEnd: [255, 0, 0],        // rosso
        measureTypeMatch: ['vento', 'wind', 'velocita_vento'],
        aggregationType: 'standard'
    }
};

// Finestra di attività per considerare una stazione online (minuti)
const STATION_ONLINE_WINDOW_MINUTES = 30;

/**
 * Inizializza la mappa
 */
function initializeMap() {
    // Centro Italia (default)
    const defaultCenter = [41.9, 15.7];
    const defaultZoom = 8;

    // Crea mappa Leaflet
    map = L.map('map', {
        center: defaultCenter,
        zoom: defaultZoom,
        zoomControl: true
    });

    // Tile layer (OpenStreetMap)
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
        maxZoom: 18
    }).addTo(map);

    // Carica dati iniziali
    loadAllStationsData();

    // Auto-refresh ogni 60 secondi
    startAutoRefresh();
}

/**
 * Carica tutte le stazioni con i loro dati più recenti
 */
async function loadAllStationsData() {
    try {
        stationsData = await getStations();

        // Carica measurements più recenti per ogni stazione
        const currentYear = new Date().getFullYear();
        const now = new Date();
        const threeHoursAgo = new Date(now - 3 * 60 * 60 * 1000);

        // Unica chiamata per tutte le stazioni abilitate
        const allMeasurements = await getMeasurements({
            year: currentYear,
            start_date: threeHoursAgo.toISOString(),
            end_date: now.toISOString(),
            limit: 10000
        });

        // Raggruppa per station_id
        const byStation = {};
        allMeasurements.forEach(m => {
            const sid = m.station_id;
            if (!byStation[sid]) byStation[sid] = [];
            byStation[sid].push(m);
        });

        for (const station of stationsData) {
            const measurements = byStation[station.id] || [];
            station.measurements = measurements;
            station.currentValues = calculateCurrentValues(measurements, station.measure_types);
            station.isOnline = isStationOnline(measurements);
        }

        // Aggiorna UI
        renderStationsList();
        updateMapMarkers();
        fitMapToBounds();

    } catch (error) {
        console.error('Errore loadAllStationsData:', error);
        showMessage('Errore nel caricamento delle stazioni', 'error');
    }
}

/**
 * Calcola i valori attuali (più recenti) per ogni measure type
 */
function calculateCurrentValues(measurements, measureTypes) {
    const values = {};
    const now = Date.now();
    const onlineThresholdMs = STATION_ONLINE_WINDOW_MINUTES * 60 * 1000;

    measureTypes.forEach(mt => {
        // Trova l'ultima misurazione di questo tipo
        const filtered = measurements
            .filter(m => m.measure_type_id === mt.id)
            .sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));

        if (filtered.length > 0) {
            const key = measureTypeKey(mt);
            const numericValue = Number(filtered[0].value);
            const timestamp = new Date(filtered[0].timestamp);
            const isRecent = now - timestamp.getTime() <= onlineThresholdMs;
            if (!isRecent) {
                return;
            }
            if (!key || !Number.isFinite(numericValue)) return;
            values[key] = {
                value: numericValue,
                timestamp: filtered[0].timestamp,
                measureType: mt
            };
        }
    });

    return values;
}

/**
 * Renderizza la lista stazioni nella sidebar
 */
function renderStationsList() {
    // Use shared component version when available to avoid duplication
    if (typeof window !== 'undefined' && typeof window.renderStationsListShared === 'function') {
        window.renderStationsListShared(stationsData, currentView, selectedStationIds);
        return;
    }

    const container = document.getElementById('stations-list');

    if (stationsData.length === 0) {
        container.innerHTML = '<div class="loading-stations">Nessuna stazione trovata</div>';
        return;
    }

    // Modalità mappa: lista normale
    if (currentView === 'map') {
        container.innerHTML = stationsData.map(station => `
            <div class="station-item" onclick="selectStation(${station.id})">
                <div class="station-item-name">${station.name}</div>
                <div class="station-item-status">
                    ${station.isOnline ? '🟢 Attiva' : '🔴 Offline'}
                </div>
            </div>
        `).join('');
    }
    // Modalità grafico: lista con checkbox
    else {
        container.innerHTML = stationsData.map(station => {
            const checked = selectedStationIds.has(station.id) ? 'checked' : '';

            return `
                <div class="station-item-checkbox">
                    <input type="checkbox"
                           id="station-${station.id}"
                           ${checked}
                           onchange="toggleStationSelection(${station.id})">
                    <label for="station-${station.id}">${station.name}</label>
                </div>
            `;
        }).join('');
    }
}

/**
 * Aggiorna i marcatori sulla mappa
 */
function updateMapMarkers() {
    // Rimuovi marcatori esistenti
    markers.forEach(marker => marker.remove());
    markers = [];

    const config = PARAM_CONFIG[currentParameter];

    stationsData.forEach(station => {
        // Salta stazioni senza coordinate
        if (station.latitude == null || station.longitude == null) {
            const stationLabel = station?.name || station?.slug || station?.id || 'sconosciuta';
            console.warn(`Stazione ${stationLabel} senza coordinate GPS`);
            return;
        }

        // Ottieni valore del parametro corrente
        const paramValue = getParameterValue(station, currentParameter);
        const isNumeric = Number.isFinite(paramValue);

        // Calcola colore
        const color = isNumeric
            ? getColorForValue(paramValue, config)
            : 'rgb(128, 128, 128)';  // grigio se manca il dato

        // Crea HTML per marcatore
        const markerHTML = `
            <div class="station-marker" style="background-color: ${color}">
                ${isNumeric ? paramValue.toFixed(1) : 'N/A'}
            </div>
        `;

        // Crea icon personalizzato
        const customIcon = L.divIcon({
            html: markerHTML,
            className: '',  // Rimuovi classe default
            iconSize: null,  // Auto-size
            iconAnchor: [30, 15]  // Centro del marker
        });

        // Crea marcatore
        const marker = L.marker([station.latitude, station.longitude], {
            icon: customIcon
        }).addTo(map);

        // Click handler
        marker.on('click', () => openStationModal(station));

        markers.push(marker);
    });

    // Aggiorna legenda
    updateLegend();
}

/**
 * Ottieni il valore del parametro per una stazione
 */
function getParameterValue(station, parameter) {
    const config = PARAM_CONFIG[parameter];

    // Cerca nei currentValues in base al match
    for (const [key, data] of Object.entries(station.currentValues)) {
        if (config.measureTypeMatch.some(match => key.includes(match.toLowerCase()))) {
            return data.value;
        }
    }

    return null;
}

/**
 * Ritorna true se la stazione ha almeno una misura recente (entro la finestra)
 */
function isStationOnline(measurements) {
    const now = Date.now();
    const onlineThresholdMs = STATION_ONLINE_WINDOW_MINUTES * 60 * 1000;
    return measurements.some(m => {
        const ts = new Date(m.timestamp).getTime();
        return now - ts <= onlineThresholdMs;
    });
}

/**
 * Calcola colore RGB interpolato in base al valore
 */
function getColorForValue(value, config) {
    // Clamp value nei limiti
    const clamped = Math.max(config.min, Math.min(config.max, value));

    // Normalizza 0-1
    const normalized = (clamped - config.min) / (config.max - config.min);

    // Interpola RGB
    const r = Math.round(config.colorStart[0] + normalized * (config.colorEnd[0] - config.colorStart[0]));
    const g = Math.round(config.colorStart[1] + normalized * (config.colorEnd[1] - config.colorStart[1]));
    const b = Math.round(config.colorStart[2] + normalized * (config.colorEnd[2] - config.colorStart[2]));

    return `rgb(${r}, ${g}, ${b})`;
}

/**
 * Aggiorna la legenda
 */
function updateLegend() {
    const config = PARAM_CONFIG[currentParameter];

    document.getElementById('legend-title').textContent = config.label;
    document.getElementById('legend-min').textContent = config.min;
    document.getElementById('legend-max').textContent = config.max;

    // Crea gradiente CSS
    const colorStart = `rgb(${config.colorStart.join(',')})`;
    const colorEnd = `rgb(${config.colorEnd.join(',')})`;
    const gradient = `linear-gradient(to right, ${colorStart}, ${colorEnd})`;

    document.getElementById('legend-gradient').style.background = gradient;
}

/**
 * Cambia parametro visualizzato
 */
function changeParameter(param) {
    currentParameter = param;

    // Aggiorna UI bottoni
    document.querySelectorAll('.param-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.param === param);
    });

    // Update mappa o grafico a seconda della vista
    if (currentView === 'map') {
        updateMapMarkers();
        updateLegend();
    } else {
        loadMultiStationData();  // Ricarica grafico con nuovo parametro
    }
}

/**
 * Passa alla vista mappa
 */
function switchToMapView() {
    currentView = 'map';

    // UI update
    document.getElementById('map').style.display = 'block';
    document.getElementById('chart-container').style.display = 'none';
    document.getElementById('period-selector').style.display = 'none';
    document.getElementById('station-selection-controls').style.display = 'none';

    // Toggle buttons
    document.getElementById('toggle-map-btn').classList.add('active');
    document.getElementById('toggle-chart-btn').classList.remove('active');

    // Ricarica stazioni senza checkbox
    renderStationsList();
}

/**
 * Passa alla vista grafico
 */
async function switchToChartView() {
    currentView = 'chart';

    // UI update
    document.getElementById('map').style.display = 'none';
    document.getElementById('chart-container').style.display = 'block';
    document.getElementById('period-selector').style.display = 'flex';
    document.getElementById('station-selection-controls').style.display = 'flex';

    // Toggle buttons
    document.getElementById('toggle-map-btn').classList.remove('active');
    document.getElementById('toggle-chart-btn').classList.add('active');

    // Inizializza selezione con tutte le stazioni
    selectedStationIds = new Set(stationsData.map(s => s.id));

    // Ricarica stazioni CON checkbox
    renderStationsList();

    // Carica dati multi-stazione
    await loadMultiStationData();
}

/**
 * Cambia periodo temporale (1h, 3h, 24h)
 */
function changePeriod(hours) {
    currentPeriod = hours;

    // Update UI bottoni
    document.querySelectorAll('.period-btn').forEach(btn => {
        if (parseInt(btn.dataset.period) === hours) {
            btn.classList.add('active');
        } else {
            btn.classList.remove('active');
        }
    });

    // Ricarica dati
    loadMultiStationData();
}

/**
 * Toggle selezione stazione per grafico
 */
function toggleStationSelection(stationId) {
    if (selectedStationIds.has(stationId)) {
        selectedStationIds.delete(stationId);
    } else {
        selectedStationIds.add(stationId);
    }

    // Ricarica grafico
    loadMultiStationData();
}

/**
 * Seleziona tutte le stazioni
 */
function selectAllStations() {
    selectedStationIds = new Set(stationsData.map(s => s.id));
    renderStationsList();
    loadMultiStationData();
}

/**
 * Deseleziona tutte le stazioni
 */
function deselectAllStations() {
    selectedStationIds.clear();
    renderStationsList();
    loadMultiStationData();
}

/**
 * Carica dati da endpoint multi-stazione
 */
async function loadMultiStationData() {
    if (selectedStationIds.size === 0) {
        // Nessuna stazione selezionata
        document.getElementById('multi-station-chart').innerHTML =
            '<div class="no-data-message">Seleziona almeno una stazione</div>';
        return;
    }

    try {
        const currentYear = new Date().getFullYear();
        const now = new Date();
        const startDate = new Date(now - currentPeriod * 60 * 60 * 1000);  // N ore fa

        // Trova measure_type_id per parametro corrente
        let measureTypeId = null;
        if (stationsData.length > 0 && stationsData[0].measure_types) {
            const measureType = stationsData[0].measure_types.find(mt =>
                PARAM_CONFIG[currentParameter].measureTypeMatch.some(match =>
                    measureTypeKey(mt).includes(match.toLowerCase())
                )
            );
            measureTypeId = measureType?.id;
        }

        // Chiama getMeasurements con stations (array of slugs)
        // Limit alto per avere molti punti nel grafico
        const selectedStations = stationsData.filter(s => selectedStationIds.has(s.id));
        const stationSlugs = selectedStations.map(s => s.slug);

        const measurements = await getMeasurements({
            stations: stationSlugs,
            year: currentYear,
            measure_type_id: measureTypeId,
            start_date: startDate.toISOString(),
            end_date: now.toISOString(),
            limit: 10000  // Limite alto per grafico dettagliato
        });

        // Raggruppa dati per stazione e timestamp
        multiStationData = groupMeasurementsByStationAndTimestamp(measurements, stationsData);

        // Renderizza grafico passando il parametro corrente
        renderMultiStationChart(multiStationData, currentParameter);

    } catch (error) {
        console.error('Errore caricamento dati multi-stazione:', error);
        showMessage('Errore nel caricamento dati', 'error');
    }
}

/**
 * Adatta la mappa per mostrare tutte le stazioni
 */
function fitMapToBounds() {
    const validStations = stationsData.filter(s => s.latitude && s.longitude);

    if (validStations.length === 0) return;

    const bounds = L.latLngBounds(
        validStations.map(s => [s.latitude, s.longitude])
    );

    map.fitBounds(bounds, { padding: [50, 50] });
}

/**
 * Seleziona stazione dalla sidebar
 */
function selectStation(stationId) {
    const station = stationsData.find(s => s.id === stationId);
    if (station) {
        // Evidenzia nella sidebar
        document.querySelectorAll('.station-item').forEach(item => {
            item.classList.remove('active');
        });
        event.target.closest('.station-item').classList.add('active');

        // Centra mappa
        if (station.latitude && station.longitude) {
            map.setView([station.latitude, station.longitude], 12);
        }

        // Apri modal
        openStationModal(station);
    }
}

/**
 * Apre modal dettaglio stazione
 */
async function openStationModal(station) {
    const modal = document.getElementById('station-modal');

    // Nome stazione
    document.getElementById('modal-station-name').textContent = station.name;

    // Metadata
    renderStationMetadata(station);

    // Mostra azioni editor se ha permessi
    const canEdit = isAuthenticated() && canEditStation(station.id);
    document.getElementById('editor-actions').style.display = canEdit ? 'block' : 'none';

    // Aggiorna URL hash (per deep linking)
    updateUrlHash(station);

    // Reset vista a grafico (se era in vista tabella)
    const chartViewBtn = document.getElementById('chart-view-btn');
    const tableViewBtn = document.getElementById('table-view-btn');
    const chartContainer = document.getElementById('chart-view-container');
    const tableContainer = document.getElementById('table-view-container');

    chartViewBtn.classList.add('active');
    tableViewBtn.classList.remove('active');
    chartContainer.style.display = 'block';
    tableContainer.style.display = 'none';

    // Aggiorna label periodo
    updateModalPeriodLabel();
    updateModalPeriodButtons();

    // Mostra modal PRIMA di renderizzare i grafici
    modal.style.display = 'flex';

    // Carica dati raggruppati recenti per tabella e grafici
    try {
        const now = new Date();
        const startDate = new Date(now - modalPeriodHours * 60 * 60 * 1000);
        const grouped = await getSamples(station.slug, {
            start_date: startDate.toISOString(),
            end_date: now.toISOString(),
            limit: 500
        });

        station.groupedSamples = grouped || { measure_types: [], samples: {} };
        station.currentValues = computeCurrentValuesFromSamples(station.groupedSamples, station.measure_types);

        // Valori attuali
        renderCurrentValues(station);

        // Grafici D3 (dopo che il modal è visibile, così il container ha dimensioni corrette)
        renderD3Charts(station);

        // Tabella raggruppata
        renderGroupedTable();
    } catch (error) {
        console.error('Errore caricamento dati raggruppati:', error);
        showMessage('Errore nel caricamento dati recenti', 'error');
        // Fallback valori attuali senza dati nuovi
        renderCurrentValues(station);
    }
}

/**
 * Renderizza metadata stazione
 */
function renderStationMetadata(station) {
    const container = document.getElementById('modal-station-metadata');

    const items = [];

    if (station.latitude && station.longitude) {
        items.push({
            label: 'Coordinate',
            value: `${station.latitude.toFixed(6)}, ${station.longitude.toFixed(6)}`
        });
    }

    if (station.altitude !== null && station.altitude !== undefined) {
        items.push({
            label: 'Altitudine',
            value: `${station.altitude} m`
        });
    }

    if (station.description) {
        items.push({
            label: 'Descrizione',
            value: station.description
        });
    }

    container.innerHTML = items.map(item => `
        <div class="metadata-item">
            <div class="metadata-label">${item.label}</div>
            <div class="metadata-value">${item.value}</div>
        </div>
    `).join('');
}

/**
 * Renderizza valori attuali
 */
function renderCurrentValues(station) {
    const container = document.getElementById('current-values-grid');

    const grouped = station.groupedSamples || { measure_types: [], samples: {} };
    const umbrella = hasRecentRain(grouped);

    const values = Object.entries(station.currentValues).map(([key, data]) => {
        const label = measureTypeName(data.measureType);
        const value = Number.isFinite(data.value) ? data.value : null;
        const unit = inferUnitFromLabel(label);
        const trend = computeTrend(grouped, label);
        const trendIcon = trend === 'up' ? '↑' : trend === 'down' ? '↓' : '';
        const rainIcon = (label.toLowerCase().includes('rain') || label.toLowerCase().includes('pioggia')) && umbrella ? ' ☔' : '';
        return { label, value, unit, trendIcon, rainIcon };
    });

    container.innerHTML = values.map(v => `
        <div class="value-card">
            <div class="value-label">${v.label}</div>
            <div>
                <span class="value-number">${v.value !== null ? v.value.toFixed(1) : 'N/A'}</span>
                <span class="value-unit">${v.unit}</span>
                <span class="value-trend">${v.trendIcon}${v.rainIcon}</span>
            </div>
        </div>
    `).join('');
}

function computeCurrentValuesFromSamples(grouped, measureTypes) {
    const values = {};
    if (!grouped || !grouped.measure_types || !grouped.samples) return values;

    Object.entries(grouped.samples).forEach(([ts, arr]) => {
        grouped.measure_types.forEach((name, idx) => {
            const mt = measureTypes?.find(m => m.name === name);
            if (!mt) return;
            const key = measureTypeKey(mt);
            const val = Number(arr[idx]);
            if (!Number.isFinite(val)) return;
            if (!values[key] || new Date(ts) > new Date(values[key].timestamp)) {
                values[key] = { value: val, timestamp: ts, measureType: mt };
            }
        });
    });
    return values;
}

/**
 * Tabella raggruppata per timestamp con colonne principali
 */
function renderGroupedTable() {
    const tbody = document.getElementById('measurements-table-body');
    if (!tbody) return;

    if (!currentChartStation || !currentChartStation.groupedSamples) {
        tbody.innerHTML = '<tr><td colspan="4" class="no-data">Nessun dato disponibile</td></tr>';
        return;
    }

    // Colonne da mostrare
    const columns = [
        { label: 'Temperatura', match: PARAM_CONFIG.temperatura.measureTypeMatch },
        { label: 'Umidità', match: PARAM_CONFIG.umidita.measureTypeMatch },
        { label: 'Vento', match: PARAM_CONFIG.vento.measureTypeMatch }
    ];

    const grouped = currentChartStation.groupedSamples;

    // Mappa index per colonna
    columns.forEach(col => {
        const idx = grouped.measure_types.findIndex(name =>
            col.match.some(term => name.toLowerCase().includes(term.toLowerCase()))
        );
        col.index = idx >= 0 ? idx : null;
    });

    const rows = Object.entries(grouped.samples || {})
        .map(([ts, values]) => {
            const date = new Date(ts);
            const cells = columns.map(col => {
                if (col.index === null || !values) return '—';
                const raw = values[col.index];
                const num = Number(raw);
                return Number.isFinite(num) ? num.toFixed(2) : '—';
            });
            return { date, cells };
        })
        .sort((a, b) => b.date - a.date)
        .slice(0, 100);

    if (rows.length === 0) {
        tbody.innerHTML = '<tr><td colspan="4" class="no-data">Nessun dato disponibile</td></tr>';
        return;
    }

    tbody.innerHTML = rows.map(row => `
        <tr>
            <td>${row.date.toLocaleString('it-IT')}</td>
            ${row.cells.map(v => `<td>${v}</td>`).join('')}
        </tr>
    `).join('');
}

function updateModalPeriodLabel() {
    const label = document.getElementById('chart-period-label');
    if (label) {
        label.textContent = `Andamento ultime ${modalPeriodHours} ore`;
    }
}

function updateModalPeriodButtons() {
    document.querySelectorAll('.period-btn').forEach(btn => {
        const hours = parseInt(btn.textContent);
        if (hours === modalPeriodHours) {
            btn.classList.add('active');
        } else {
            btn.classList.remove('active');
        }
    });
}

async function changeModalPeriod(hours) {
    modalPeriodHours = hours;
    updateModalPeriodLabel();
    updateModalPeriodButtons();

    if (!currentChartStation) return;

    try {
        const now = new Date();
        const startDate = new Date(now - modalPeriodHours * 60 * 60 * 1000);
        const grouped = await getSamples(currentChartStation.slug, {
            start_date: startDate.toISOString(),
            end_date: now.toISOString(),
            limit: 1000
        });
        currentChartStation.groupedSamples = grouped || { measure_types: [], samples: {} };
        currentChartStation.currentValues = computeCurrentValuesFromSamples(currentChartStation.groupedSamples, currentChartStation.measure_types);

        renderCurrentValues(currentChartStation);
        renderD3Charts(currentChartStation);
        renderGroupedTable();
    } catch (error) {
        console.error('Errore cambio periodo modale:', error);
        showMessage('Errore nel cambio periodo', 'error');
    }
}

function computeTrend(grouped, measureName) {
    if (!grouped || !grouped.measure_types || !grouped.samples) return 'flat';
    const idx = grouped.measure_types.findIndex(name => name.toLowerCase().includes(measureName.toLowerCase().slice(0, 4)));
    if (idx === -1) return 'flat';

    const now = new Date();
    const entries = Object.entries(grouped.samples)
        .map(([ts, values]) => ({ ts: new Date(ts), val: Number(values[idx]) }))
        .filter(e => Number.isFinite(e.val));

    const recent = entries.filter(e => now - e.ts <= 30 * 60 * 1000);
    const previous = entries.filter(e => now - e.ts > 30 * 60 * 1000 && now - e.ts <= 60 * 60 * 1000);

    const avg = arr => arr.reduce((sum, v) => sum + v.val, 0) / arr.length;

    if (recent.length === 0 || previous.length === 0) return 'flat';
    const delta = avg(recent) - avg(previous);
    if (delta > 0.1) return 'up';
    if (delta < -0.1) return 'down';
    return 'flat';
}

function hasRecentRain(grouped) {
    if (!grouped || !grouped.measure_types || !grouped.samples) return false;
    const idx = grouped.measure_types.findIndex(name => name.toLowerCase().includes('rain'));
    if (idx === -1) return false;
    const now = new Date();
    let sum = 0;
    Object.entries(grouped.samples).forEach(([ts, values]) => {
        const dt = new Date(ts);
        if (now - dt <= 30 * 60 * 1000) {
            const val = Number(values[idx]);
            if (Number.isFinite(val)) {
                sum += val;
            }
        }
    });
    return sum >= 0.5;
}

/**
 * Chiude modal stazione
 */
function closeStationModal() {
    document.getElementById('station-modal').style.display = 'none';

    // Pulisci hash dall'URL
    if (window.location.hash) {
        history.pushState(null, null, window.location.pathname);
    }
}

/**
 * Refresh dati
 */
async function refreshData() {
    const btn = document.getElementById('refresh-btn');
    btn.disabled = true;
    btn.style.opacity = '0.5';

    await loadAllStationsData();

    btn.disabled = false;
    btn.style.opacity = '1';
    showMessage('Dati aggiornati', 'success');
}

/**
 * Auto-refresh ogni 60 secondi
 */
function startAutoRefresh() {
    if (autoRefreshInterval) {
        clearInterval(autoRefreshInterval);
    }

    autoRefreshInterval = setInterval(() => {
        refreshData();
    }, 60000);  // 60 secondi
}

/**
 * Aggiorna URL hash per deep linking
 */
function updateUrlHash(station) {
    // Usa lo slug dal backend
    const slug = station.slug || station.id;  // Fallback a ID se slug manca
    const newHash = `#stazione/${slug}`;

    // Aggiorna URL senza ricaricare la pagina
    if (window.location.hash !== newHash) {
        history.pushState(null, null, newHash);
    }
}

/**
 * Gestisce deep linking con hash (#stazione/nome-stazione o #stazione/123)
 */
function handleDeepLink() {
    const hash = window.location.hash;

    if (!hash) return;

    // Match #stazione/{identifier}
    const stationMatch = hash.match(/^#stazione\/(.+)$/);

    if (stationMatch) {
        const identifier = decodeURIComponent(stationMatch[1]);

        // Aspetta che le stazioni siano caricate
        const checkInterval = setInterval(() => {
            if (stationsData.length > 0) {
                clearInterval(checkInterval);
                openStationByIdentifier(identifier);
            }
        }, 100);

        // Timeout dopo 5 secondi
        setTimeout(() => {
            clearInterval(checkInterval);
            if (stationsData.length === 0) {
                showMessage('Errore nel caricamento delle stazioni', 'error');
            }
        }, 5000);
    }
}

/**
 * Apre stazione tramite ID numerico o slug
 */
function openStationByIdentifier(identifier) {
    let station = null;

    // Prova prima come ID numerico
    const numId = parseInt(identifier);
    if (!isNaN(numId)) {
        station = stationsData.find(s => s.id === numId);
    }

    // Se non trovato, prova come slug (dal backend)
    if (!station) {
        const normalizedIdentifier = identifier.toLowerCase();
        station = stationsData.find(s => s.slug === normalizedIdentifier);
    }

    if (station) {
        // Evidenzia in sidebar
        highlightStationInSidebar(station.id);

        // Centra mappa se ha coordinate
        if (station.latitude && station.longitude) {
            map.setView([station.latitude, station.longitude], 12);
        }

        // Apri modal (updateUrlHash viene chiamato automaticamente)
        openStationModal(station);
    } else {
        console.warn(`Stazione non trovata: ${identifier}`);
        showMessage(`Stazione "${identifier}" non trovata`, 'error');

        // Pulisci hash invalido
        history.replaceState(null, null, window.location.pathname);
    }
}

/**
 * Evidenzia stazione nella sidebar
 */
function highlightStationInSidebar(stationId) {
    const stationItems = document.querySelectorAll('.station-item');
    stationItems.forEach((item, index) => {
        item.classList.remove('active');
        if (stationsData[index] && stationsData[index].id === stationId) {
            item.classList.add('active');
        }
    });
}

/**
 * Gestisce cambio hash (back/forward browser)
 */
function handleHashChange() {
    const hash = window.location.hash;

    if (!hash) {
        // Hash vuoto = chiudi modal
        const modal = document.getElementById('station-modal');
        if (modal.style.display === 'flex') {
            modal.style.display = 'none';
        }
    } else {
        // Hash presente = apri stazione
        handleDeepLink();
    }
}

// Inizializza quando DOM è pronto
document.addEventListener('DOMContentLoaded', () => {
    initializeMap();

    // Gestisci deep linking all'avvio
    setTimeout(() => handleDeepLink(), 500);  // Aspetta che le stazioni siano caricate
});

// Listener per back/forward browser
window.addEventListener('hashchange', handleHashChange);
